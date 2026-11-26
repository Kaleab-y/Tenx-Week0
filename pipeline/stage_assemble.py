"""Stage 6: Assemble radio cut or final 16:9 & 9:16 exports with ducking, subtitles, loudnorm, and AI end card."""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from pipeline.common import OUTPUTS_DIR, get_ffmpeg_exe, log_run
from pipeline.stage_narration import get_wav_duration


def _fmt_srt_time(seconds: float) -> str:
    ms_total = int(round(seconds * 1000))
    hrs = ms_total // 3_600_000
    rem = ms_total % 3_600_000
    mins = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _wrap_subtitle(text: str, max_chars: int = 38) -> str:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        if sum(len(x) for x in cur) + len(cur) + len(w) > max_chars and cur:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return "\n".join(lines[:2])


def _render_end_card_image(path: Path, title_text: str, disclosure_text: str, width: int, height: int) -> None:
    img = Image.new("RGB", (width, height), (20, 14, 11))
    draw = ImageDraw.Draw(img)
    try:
        font_title = ImageFont.truetype("arial.ttf", size=int(height * 0.055))
        font_sub = ImageFont.truetype("arial.ttf", size=int(height * 0.032))
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    draw.rectangle(
        [int(width * 0.08), int(height * 0.35), int(width * 0.92), int(height * 0.65)],
        outline=(210, 165, 95),
        width=3,
    )
    draw.text((int(width * 0.12), int(height * 0.42)), title_text, fill=(245, 228, 195), font=font_title)
    draw.text((int(width * 0.12), int(height * 0.53)), disclosure_text, fill=(210, 185, 145), font=font_sub)
    img.save(path, format="PNG")


def _two_pass_loudnorm(ffmpeg: str, in_audio: Path, out_audio: Path) -> None:
    """Normalize final mix to -14 LUFS / -1 dBTP using FFmpeg two-pass loudnorm."""
    pass1 = [
        ffmpeg, "-y", "-i", str(in_audio),
        "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
        "-f", "null", "-",
    ]
    proc = subprocess.run(pass1, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    match = re.search(r"\{[\s\S]*?\}", proc.stderr)
    if not match:
        subprocess.run(
            [ffmpeg, "-y", "-i", str(in_audio), "-af", "loudnorm=I=-14:TP=-1:LRA=11", str(out_audio)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        return
    stats = json.loads(match.group(0))
    af = (
        f"loudnorm=I=-14:TP=-1:LRA=11:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true"
    )
    subprocess.run(
        [ffmpeg, "-y", "-i", str(in_audio), "-af", af, "-ar", "48000", str(out_audio)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def _escape_sub_path(path: Path) -> str:
    # FFmpeg subtitles filter on Windows needs forward slashes and escaped colon
    s = str(path.resolve()).replace("\\", "/")
    return s.replace(":", "\\:")


def run(storyboard: dict[str, Any], radio_cut: bool = False) -> None:
    t0 = time.perf_counter()
    ffmpeg = get_ffmpeg_exe()
    tmp_dir = OUTPUTS_DIR / "tmp"
    final_dir = OUTPUTS_DIR / "final"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    final_dir.mkdir(parents=True, exist_ok=True)

    nar_dir = OUTPUTS_DIR / "narration"
    shots_dir = OUTPUTS_DIR / "shots"
    music_wav = OUTPUTS_DIR / "music" / "score.wav"

    # 1. Build timed narration track (concat padded shot WAVs) + SRT subtitles
    padded_wavs: list[Path] = []
    srt_lines: list[str] = []
    cursor = 0.0

    for idx, shot in enumerate(storyboard["shots"], start=1):
        shot_id = shot["id"]
        nar_wav = nar_dir / f"{shot_id}.wav"
        nar_dur = get_wav_duration(nar_wav)
        shot_dur = max(float(shot["duration_sec"]), nar_dur + 0.6)

        padded_wav = tmp_dir / f"nar_pad_{shot_id}.wav"
        subprocess.run(
            [
                ffmpeg, "-y", "-i", str(nar_wav),
                "-af", f"apad=whole_dur={shot_dur:.3f}",
                "-ar", "48000", "-ac", "1",
                str(padded_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        padded_wavs.append(padded_wav)

        srt_lines.append(
            f"{idx}\n"
            f"{_fmt_srt_time(cursor + 0.15)} --> {_fmt_srt_time(cursor + min(shot_dur - 0.1, nar_dur + 0.35))}\n"
            f"{_wrap_subtitle(shot['subtitle_en'])}\n"
        )
        cursor += shot_dur

    total_story_dur = cursor
    end_card_dur = float(storyboard["end_card"]["duration_sec"])
    total_with_end = total_story_dur + end_card_dur

    # Concat narration WAVs + trailing silence for end card
    nar_concat_list = tmp_dir / "nar_concat.txt"
    nar_concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in padded_wavs),
        encoding="utf-8",
    )
    nar_full = tmp_dir / "narration_full.wav"
    subprocess.run(
        [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(nar_concat_list),
            "-af", f"apad=whole_dur={total_with_end:.3f}",
            "-ar", "48000", "-ac", "1",
            str(nar_full),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    srt_path = final_dir / "subtitles.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    # 2. Mix narration + music with sidechaincompress ducking + 2-pass loudnorm
    duck = storyboard["music"]["ducking"]
    attack_s = duck["attack_ms"] / 1000.0
    release_s = duck["release_ms"] / 1000.0
    mixed_raw = tmp_dir / "mixed_raw.wav"
    filter_audio = (
        f"[0:a]aresample=48000,aformat=channel_layouts=stereo[voice];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total_with_end:.3f},volume=0.55[mus];"
        f"[mus][voice]sidechaincompress=threshold={duck['threshold']}:ratio={duck['ratio']}:"
        f"attack={attack_s}:release={release_s}[ducked];"
        f"[voice][ducked]amix=inputs=2:duration=first:normalize=0[outa]"
    )
    subprocess.run(
        [
            ffmpeg, "-y", "-i", str(nar_full), "-i", str(music_wav),
            "-filter_complex", filter_audio, "-map", "[outa]",
            "-ar", "48000", str(mixed_raw),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    mixed_norm = tmp_dir / "mixed_norm.wav"
    _two_pass_loudnorm(ffmpeg, mixed_raw, mixed_norm)

    if radio_cut:
        radio_mp4 = final_dir / "radio_cut.mp4"
        sub_esc = _escape_sub_path(srt_path)
        subprocess.run(
            [
                ffmpeg, "-y",
                "-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=24:d={total_with_end:.3f}",
                "-i", str(mixed_norm),
                "-vf", f"subtitles='{sub_esc}':force_style='Fontsize=22,PrimaryColour=&H00FFFFFF'",
                "-c:v", "libx264", "-preset", "fast", "-c:a", "aac", "-b:a", "192k",
                "-shortest", str(radio_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        latency_ms = (time.perf_counter() - t0) * 1000
        log_run(
            stage="assemble",
            model="ffmpeg-radio-cut",
            params={"duration_sec": round(total_with_end, 2)},
            seed=None,
            latency_ms=latency_ms,
            cost_usd=0.0,
            status="ok",
        )
        print(f"[assemble] Radio cut exported: {radio_mp4} ({total_with_end:.1f}s)")
        return

    # 3. Render end card video & concat all shot MP4s
    end_png = tmp_dir / "end_card_16x9.png"
    _render_end_card_image(
        end_png,
        storyboard["end_card"]["title_text"],
        storyboard["end_card"]["disclosure_text"],
        1280,
        720,
    )
    end_mp4 = tmp_dir / "end_card_16x9.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-loop", "1", "-i", str(end_png),
            "-t", f"{end_card_dur:.2f}",
            "-vf", "fps=24,format=yuv420p",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-an",
            str(end_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    shot_files = [shots_dir / f"{s['id']}.mp4" for s in storyboard["shots"]] + [end_mp4]
    vid_concat_list = tmp_dir / "vid_concat.txt"
    vid_concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in shot_files),
        encoding="utf-8",
    )
    raw_video = tmp_dir / "video_16x9_raw.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(vid_concat_list),
            "-c", "copy", str(raw_video),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    sub_esc = _escape_sub_path(srt_path)

    # 4. Export 16:9 (1920x1080)
    out_16x9 = final_dir / "heritage_short_16x9.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-i", str(raw_video), "-i", str(mixed_norm),
            "-vf", (
                f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
                f"subtitles='{sub_esc}':force_style='Fontsize=24,MarginV=36,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'"
            ),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            "-shortest", str(out_16x9),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    # 5. Export 9:16 (1080x1920) with center crop and safe-area MarginV
    out_9x16 = final_dir / "heritage_short_9x16.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-i", str(raw_video), "-i", str(mixed_norm),
            "-vf", (
                f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"subtitles='{sub_esc}':force_style='Fontsize=18,MarginV=120,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'"
            ),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            "-shortest", str(out_9x16),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    latency_ms = (time.perf_counter() - t0) * 1000
    log_run(
        stage="assemble",
        model="ffmpeg-assemble-dual",
        params={"duration_sec": round(total_with_end, 2), "exports": ["16x9", "9x16"]},
        seed=None,
        latency_ms=latency_ms,
        cost_usd=0.0,
        status="ok",
    )
    print(f"[assemble] Exported 16:9 -> {out_16x9}")
    print(f"[assemble] Exported 9:16 -> {out_9x16}")
