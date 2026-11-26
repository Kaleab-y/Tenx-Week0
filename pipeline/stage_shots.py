"""Stage 4: Animate keyframes into moving shots (Wan 2.2 clip if provided, else FFmpeg Ken Burns)."""

from __future__ import annotations

import hashlib
import subprocess
import time
from pathlib import Path
from typing import Any

from pipeline.common import (
    OUTPUTS_DIR,
    compute_input_hash,
    get_ffmpeg_exe,
    is_cache_valid,
    log_run,
    write_cache_meta,
)


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _zoompan_filter(kb: dict[str, Any], frames: int, width: int = 1280, height: int = 720, fps: int = 24) -> str:
    z0 = kb["zoom_start"]
    z1 = kb["zoom_end"]
    direction = kb["direction"]
    dz = (z1 - z0) / max(frames - 1, 1)

    if direction == "center_in":
        z_expr = f"min({z1}, {z0}+{dz:.6f}*on)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "center_out":
        z_expr = f"max({z1}, {z0}-{abs(dz):.6f}*on)"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "pan_left":
        z_expr = f"{max(z0, 1.12)}"
        x_expr = f"(iw-iw/zoom)*(1-on/{max(frames - 1, 1)})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "pan_right":
        z_expr = f"{max(z0, 1.12)}"
        x_expr = f"(iw-iw/zoom)*(on/{max(frames - 1, 1)})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif direction == "pan_up":
        z_expr = f"{max(z0, 1.12)}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = f"(ih-ih/zoom)*(1-on/{max(frames - 1, 1)})"
    else:  # pan_down
        z_expr = f"{max(z0, 1.12)}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = f"(ih-ih/zoom)*(on/{max(frames - 1, 1)})"

    return (
        f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={width}x{height}:fps={fps},"
        f"format=yuv420p"
    )


def run(
    storyboard: dict[str, Any],
    narration_durations: dict[str, float] | None = None,
    only_shot: str | None = None,
    force: bool = False,
) -> None:
    keyframes_dir = OUTPUTS_DIR / "keyframes"
    shots_dir = OUTPUTS_DIR / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()
    fps = 24

    for shot in storyboard["shots"]:
        shot_id = shot["id"]
        if only_shot and shot_id != only_shot:
            continue

        keyframe_path = keyframes_dir / f"{shot_id}.png"
        if not keyframe_path.exists():
            raise FileNotFoundError(f"Missing keyframe for {shot_id}: {keyframe_path}")

        nar_dur = (narration_durations or {}).get(shot_id, 0.0)
        target_dur = max(float(shot["duration_sec"]), nar_dur + 0.6)
        frames = int(round(target_dur * fps))

        wan_override = shots_dir / f"wan_{shot_id}.mp4"
        out_path = shots_dir / f"{shot_id}.mp4"
        kb = shot["ken_burns"]

        in_hash = compute_input_hash(
            {
                "shot_id": shot_id,
                "keyframe_sha256": _file_sha256(keyframe_path),
                "wan_override": _file_sha256(wan_override) if wan_override.exists() else None,
                "motion_prompt": shot["motion_prompt"],
                "ken_burns": kb,
                "target_dur": round(target_dur, 2),
                "seed": shot["seed"],
            }
        )

        model_name = "wan-2.2-ti2v-5b" if wan_override.exists() else "ffmpeg-ken-burns"
        if is_cache_valid(out_path, in_hash, force=force):
            log_run(
                stage="shots",
                shot_id=shot_id,
                model=model_name,
                params={"duration_sec": round(target_dur, 2), "direction": kb["direction"]},
                seed=shot["seed"],
                latency_ms=0.0,
                cost_usd=0.0,
                cache_hit=True,
                status="cached",
            )
            print(f"[shots] {shot_id}: cache hit")
            continue

        t0 = time.perf_counter()
        if wan_override.exists():
            cmd = [
                ffmpeg, "-y", "-i", str(wan_override),
                "-vf", f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps={fps},format=yuv420p",
                "-t", f"{target_dur:.2f}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-an",
                str(out_path),
            ]
        else:
            vf = _zoompan_filter(kb, frames=frames, width=1280, height=720, fps=fps)
            cmd = [
                ffmpeg, "-y", "-loop", "1", "-i", str(keyframe_path),
                "-vf", vf,
                "-t", f"{target_dur:.2f}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-an",
                str(out_path),
            ]

        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        latency_ms = (time.perf_counter() - t0) * 1000
        write_cache_meta(out_path, in_hash, {"model": model_name, "duration_sec": round(target_dur, 2)})
        log_run(
            stage="shots",
            shot_id=shot_id,
            model=model_name,
            params={"duration_sec": round(target_dur, 2), "direction": kb["direction"], "fps": fps},
            seed=shot["seed"],
            latency_ms=latency_ms,
            cost_usd=0.0,
            cache_hit=False,
            status="ok" if wan_override.exists() else "fallback",
        )
        print(f"[shots] {shot_id}: rendered via {model_name} ({target_dur:.2f}s, {latency_ms:.0f}ms)")
