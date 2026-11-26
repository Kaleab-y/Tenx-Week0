"""Stage 1: Validate storyboard.json against schema/storyboard.schema.json."""

from __future__ import annotations

import argparse
import time

from pipeline.common import load_storyboard, log_run


def run(validate_only: bool = True) -> dict:
    t0 = time.perf_counter()
    storyboard = load_storyboard()
    latency_ms = (time.perf_counter() - t0) * 1000
    total_dur = sum(s["duration_sec"] for s in storyboard["shots"])
    log_run(
        stage="script",
        model="jsonschema-validator",
        params={"shots": len(storyboard["shots"]), "planned_duration_sec": total_dur},
        seed=None,
        latency_ms=latency_ms,
        cost_usd=0.0,
        status="ok",
    )
    print(f"[script] Validated storyboard.json: {len(storyboard['shots'])} shots, {total_dur:.1f}s planned.")
    return storyboard


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate storyboard.json")
    parser.add_argument("--validate-only", action="store_true", default=True)
    args = parser.parse_args()
    run(validate_only=args.validate_only)
