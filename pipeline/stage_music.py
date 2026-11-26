"""Stage 5: Score generation (uses ACE-Step 1.5 output if present, else deterministic pentatonic underscore)."""

from __future__ import annotations

import shutil
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np

from pipeline.common import (
    OUTPUTS_DIR,
    compute_input_hash,
    is_cache_valid,
    log_run,
    write_cache_meta,
)


def _synthesize_harari_underscore(path: Path, duration_sec: float, bpm: int, seed: int, sample_rate: int = 48000) -> None:
    """Synthesize a warm, gentle Ethiopian pentatonic (Tizita-inspired) acoustic pad & pluck underscore."""
    rng = np.random.default_rng(seed)
    n_samples = int(duration_sec * sample_rate)
    t = np.linspace(0, duration_sec, n_samples, endpoint=False)

    # Warm D-minor pentatonic / Tizita-like intervals (D3, F3, G3, A3, C4, D4, F4)
    scale_hz = [146.83, 174.61, 196.00, 220.00, 261.63, 293.66, 349.23]
    # Gentle drone pad on D3 + A3
    pad = 0.14 * np.sin(2 * np.pi * 146.83 * t) + 0.08 * np.sin(2 * np.pi * 220.00 * t)
    pad *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.12 * t)

    # Soft plucked motif every beat
    beat_sec = 60.0 / bpm
    pluck = np.zeros(n_samples, dtype=np.float64)
    n_beats = int(duration_sec / beat_sec)
    motif = [0, 2, 3, 4, 3, 2, 1, 0]
    for b in range(n_beats):
        if b % 4 == 3 and rng.random() < 0.45:
            continue
        start = int(b * beat_sec * sample_rate)
        note_len = min(int(1.6 * beat_sec * sample_rate), n_samples - start)
        if note_len <= 0:
            continue
        freq = scale_hz[motif[b % len(motif)]]
        nt = np.linspace(0, note_len / sample_rate, note_len, endpoint=False)
        env = np.exp(-3.8 * nt) * (1.0 - np.exp(-80.0 * nt))
        tone = (
            0.20 * np.sin(2 * np.pi * freq * nt)
            + 0.06 * np.sin(2 * np.pi * (freq * 2.0) * nt)
            + 0.02 * np.sin(2 * np.pi * (freq * 3.0) * nt)
        )
        pluck[start : start + note_len] += tone * env

    mix = pad + pluck
    # Fade in 1.5s, fade out 2.5s
    fade_in = min(int(1.5 * sample_rate), n_samples // 4)
    fade_out = min(int(2.5 * sample_rate), n_samples // 4)
    mix[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    mix[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)

    # Normalize safely to -6 dBFS
    peak = np.max(np.abs(mix)) or 1.0
    pcm = np.clip((mix / peak) * 0.5 * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def run(storyboard: dict[str, Any], total_duration_sec: float | None = None, force: bool = False) -> Path:
    music_dir = OUTPUTS_DIR / "music"
    music_dir.mkdir(parents=True, exist_ok=True)

    acestep_file = music_dir / "acestep_score.wav"
    out_path = music_dir / "score.wav"
    music_cfg = storyboard["music"]
    dur = max(float(music_cfg["duration_sec"]), float(total_duration_sec or 0.0) + 2.0)

    model_name = "ace-step-1.5" if acestep_file.exists() else "local-pentatonic-synth"
    in_hash = compute_input_hash(
        {
            "caption": music_cfg["caption"],
            "bpm": music_cfg["bpm"],
            "key": music_cfg["key"],
            "seed": music_cfg["seed"],
            "duration_sec": round(dur, 1),
            "model": model_name,
        }
    )

    if is_cache_valid(out_path, in_hash, force=force):
        log_run(
            stage="music",
            model=model_name,
            params={"bpm": music_cfg["bpm"], "key": music_cfg["key"]},
            seed=music_cfg["seed"],
            latency_ms=0.0,
            cost_usd=0.0,
            cache_hit=True,
            status="cached",
        )
        print("[music] score.wav: cache hit")
        return out_path

    t0 = time.perf_counter()
    if acestep_file.exists():
        shutil.copy2(acestep_file, out_path)
        status = "ok"
    else:
        _synthesize_harari_underscore(out_path, dur, music_cfg["bpm"], music_cfg["seed"])
        status = "fallback"

    latency_ms = (time.perf_counter() - t0) * 1000
    write_cache_meta(out_path, in_hash, {"model": model_name, "duration_sec": round(dur, 1)})
    log_run(
        stage="music",
        model=model_name,
        params={"bpm": music_cfg["bpm"], "key": music_cfg["key"], "duration_sec": round(dur, 1)},
        seed=music_cfg["seed"],
        latency_ms=latency_ms,
        cost_usd=0.0,
        cache_hit=False,
        status=status,
    )
    print(f"[music] score.wav: generated via {model_name} ({dur:.1f}s, {latency_ms:.0f}ms)")
    return out_path
