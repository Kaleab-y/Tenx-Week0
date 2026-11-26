"""Stage 2: Generate per-shot Amharic narration WAVs using Gemini TTS with caching & fallback."""

from __future__ import annotations

import base64
import math
import struct
import time
import wave
from pathlib import Path
from typing import Any

from pipeline.common import (
    OUTPUTS_DIR,
    compute_input_hash,
    get_env,
    is_cache_valid,
    log_run,
    retry_call,
    write_cache_meta,
)


def _write_pcm_wav(path: Path, pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


def _write_silent_wav(path: Path, duration_sec: float, sample_rate: int = 24000) -> None:
    """Fallback silent/gentle-tone placeholder if TTS API key is unavailable."""
    n_samples = int(duration_sec * sample_rate)
    # Very soft room tone (-50 dB) so ffmpeg sidechain/loudnorm never sees pure digital zero
    frames = bytearray()
    for i in range(n_samples):
        val = int(12 * math.sin(2 * math.pi * 110 * i / sample_rate))
        frames.extend(struct.pack("<h", val))
    _write_pcm_wav(path, bytes(frames), sample_rate=sample_rate)


def get_wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _synthesize_gemini_tts(text: str, style: str, voice: str, model: str, api_key: str) -> bytes:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    prompt = f"{style}: {text}" if style else text
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                    )
                ),
            ),
        )
    except Exception as exc:
        if "speechConfig" in str(exc) or "speech_config" in str(exc):
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(response_modalities=["AUDIO"]),
            )
        else:
            raise
    for part in response.candidates[0].content.parts:
        if getattr(part, "inline_data", None) and part.inline_data.data:
            raw = part.inline_data.data
            if isinstance(raw, str):
                return base64.b64decode(raw)
            return bytes(raw)
    raise RuntimeError("Gemini TTS returned no audio inline_data.")


def _synthesize_edge_tts_wav(text: str, wav_path: Path, voice: str = "am-ET-MekdesNeural") -> None:
    """Fallback Amharic neural TTS via edge-tts + ffmpeg conversion to 24kHz mono WAV."""
    import asyncio
    import subprocess
    import edge_tts  # type: ignore
    from pipeline.common import get_ffmpeg_exe

    mp3_path = wav_path.with_suffix(".tmp.mp3")

    async def _run() -> None:
        comm = edge_tts.Communicate(text, voice)
        await comm.save(str(mp3_path))

    asyncio.run(_run())
    ffmpeg = get_ffmpeg_exe()
    subprocess.run(
        [ffmpeg, "-y", "-i", str(mp3_path), "-ar", "24000", "-ac", "1", str(wav_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    mp3_path.unlink(missing_ok=True)


def run(storyboard: dict[str, Any], only_shot: str | None = None, force: bool = False) -> dict[str, float]:
    out_dir = OUTPUTS_DIR / "narration"
    out_dir.mkdir(parents=True, exist_ok=True)

    api_key = get_env("GEMINI_API_KEY") or get_env("GOOGLE_API_KEY")
    model = get_env("GEMINI_TTS_MODEL", "gemini-3.8-flash")
    voice = get_env("GEMINI_TTS_VOICE", "Kore")
    gemini_tts_disabled = False

    durations: dict[str, float] = {}
    for shot in storyboard["shots"]:
        shot_id = shot["id"]
        if only_shot and shot_id != only_shot:
            wav_path = out_dir / f"{shot_id}.wav"
            if wav_path.exists():
                durations[shot_id] = get_wav_duration(wav_path)
            continue

        wav_path = out_dir / f"{shot_id}.wav"
        style = shot.get("tts_style", "Speak warmly, calmly, and unhurriedly like a 1990s Ethiopian storyteller")
        payload = {
            "shot_id": shot_id,
            "narration_am": shot["narration_am"],
            "style": style,
            "voice": voice,
            "model": model if api_key else "silent-fallback",
        }
        in_hash = compute_input_hash(payload)

        if is_cache_valid(wav_path, in_hash, force=force):
            dur = get_wav_duration(wav_path)
            durations[shot_id] = dur
            log_run(
                stage="narration",
                shot_id=shot_id,
                model=payload["model"],
                params={"voice": voice, "duration_sec": round(dur, 2)},
                seed=None,
                latency_ms=0.0,
                cost_usd=0.0,
                cache_hit=True,
                status="cached",
            )
            print(f"[narration] {shot_id}: cache hit ({dur:.2f}s)")
            continue

        t0 = time.perf_counter()
        if api_key and not gemini_tts_disabled:
            try:
                pcm = _synthesize_gemini_tts(shot["narration_am"], style, voice, model, api_key)
                _write_pcm_wav(wav_path, pcm, sample_rate=24000)
                dur = get_wav_duration(wav_path)
                latency_ms = (time.perf_counter() - t0) * 1000
                write_cache_meta(wav_path, in_hash, {"model": model, "duration_sec": dur})
                log_run(
                    stage="narration",
                    shot_id=shot_id,
                    model=model,
                    params={"voice": voice, "chars": len(shot["narration_am"]), "duration_sec": round(dur, 2)},
                    seed=None,
                    latency_ms=latency_ms,
                    cost_usd=0.0,
                    cache_hit=False,
                    status="ok",
                )
                durations[shot_id] = dur
                print(f"[narration] {shot_id}: generated via {model} ({dur:.2f}s, {latency_ms:.0f}ms)")
                continue
            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000
                gemini_tts_disabled = True
                log_run(
                    stage="narration",
                    shot_id=shot_id,
                    model=model,
                    params={"voice": voice},
                    seed=None,
                    latency_ms=latency_ms,
                    cost_usd=0.0,
                    cache_hit=False,
                    status="error",
                    error=str(exc),
                )
                print(f"[narration] {shot_id}: Gemini TTS unavailable ({exc}), switching to edge-tts Amharic.")

        # Secondary Amharic TTS fallback (edge-tts am-ET-MekdesNeural)
        try:
            retry_call(lambda: _synthesize_edge_tts_wav(shot["narration_am"], wav_path), max_attempts=2, base_delay=1.0)
            dur = get_wav_duration(wav_path)
            latency_ms = (time.perf_counter() - t0) * 1000
            write_cache_meta(wav_path, in_hash, {"model": "edge-tts-am-ET-MekdesNeural", "duration_sec": dur})
            log_run(
                stage="narration",
                shot_id=shot_id,
                model="edge-tts-am-ET-MekdesNeural",
                params={"voice": "am-ET-MekdesNeural", "chars": len(shot["narration_am"]), "duration_sec": round(dur, 2)},
                seed=None,
                latency_ms=latency_ms,
                cost_usd=0.0,
                cache_hit=False,
                status="ok",
            )
            durations[shot_id] = dur
            print(f"[narration] {shot_id}: generated via edge-tts Amharic ({dur:.2f}s, {latency_ms:.0f}ms)")
            continue
        except Exception as exc:
            print(f"[narration] {shot_id}: edge-tts failed ({exc}), using timed room-tone fallback.")

        # Final offline fallback timed room-tone so pipeline never stalls
        _write_silent_wav(wav_path, shot["duration_sec"])
        dur = get_wav_duration(wav_path)
        latency_ms = (time.perf_counter() - t0) * 1000
        write_cache_meta(wav_path, in_hash, {"model": "silent-fallback", "duration_sec": dur})
        log_run(
            stage="narration",
            shot_id=shot_id,
            model="silent-fallback",
            params={"duration_sec": round(dur, 2)},
            seed=None,
            latency_ms=latency_ms,
            cost_usd=0.0,
            cache_hit=False,
            status="fallback",
        )
        durations[shot_id] = dur
        print(f"[narration] {shot_id}: fallback audio ({dur:.2f}s)")

    return durations
