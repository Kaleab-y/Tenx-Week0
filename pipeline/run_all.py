"""Single-command entrypoint for the Heritage Short pipeline."""

from __future__ import annotations

import argparse

from pipeline import (
    stage_assemble,
    stage_keyframes,
    stage_music,
    stage_narration,
    stage_script,
    stage_shots,
)
from pipeline.common import ensure_dirs


def main() -> None:
    parser = argparse.ArgumentParser(description="Heritage Short reproducible film pipeline")
    parser.add_argument("--validate-only", action="store_true", help="Only validate storyboard.json against schema")
    parser.add_argument("--radio-cut", action="store_true", help="Build Phase 1 radio cut (narration + music on black)")
    parser.add_argument("--shot", type=str, default=None, help="Regenerate only a single shot ID (e.g. shot_03)")
    parser.add_argument("--force", action="store_true", help="Ignore cache and force regeneration")
    args = parser.parse_args()

    ensure_dirs()
    storyboard = stage_script.run(validate_only=True)
    if args.validate_only:
        return

    nar_durations = stage_narration.run(storyboard, only_shot=args.shot, force=args.force)
    total_dur = sum(
        max(float(s["duration_sec"]), nar_durations.get(s["id"], 0.0) + 0.6)
        for s in storyboard["shots"]
    )
    stage_music.run(storyboard, total_duration_sec=total_dur, force=args.force)

    if args.radio_cut:
        stage_assemble.run(storyboard, radio_cut=True)
        return

    stage_keyframes.run(storyboard, only_shot=args.shot, force=args.force)
    stage_shots.run(storyboard, narration_durations=nar_durations, only_shot=args.shot, force=args.force)
    stage_assemble.run(storyboard, radio_cut=False)


if __name__ == "__main__":
    main()
