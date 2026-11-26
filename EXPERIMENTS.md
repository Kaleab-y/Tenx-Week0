# Experiments Log

Each experiment follows `hypothesis -> change -> result` with evidence in `runs.jsonl` and `outputs/`.

## Experiment 01: Schema-First Contract Validation
- **Hypothesis:** Validating `storyboard.json` against `schema/storyboard.schema.json` before any media call catches missing fields, invalid shot IDs, or out-of-range durations before spending API/GPU quota.
- **Change:** Added `Draft202012Validator` check in `pipeline/common.py` (`load_storyboard`).
- **Result:** Confirmed; `--validate-only` validates all 9 shots (`60.0s` planned) in `<20ms` before any generation stage runs.

## Experiment 02: Input-Hash Caching for Single-Shot Regeneration
- **Hypothesis:** Hashing `(prompt, style_block, seed, model, duration)` into a `.meta.json` sidecar lets us edit one shot in `storyboard.json` and regenerate only that shot.
- **Change:** Implemented `compute_input_hash`, `is_cache_valid`, and `write_cache_meta` in `pipeline/common.py`.
- **Result:** Verified by editing `shot_03` and re-running `python -m pipeline.run_all`; `runs.jsonl` records `cache_hit: true` for the 8 unchanged shots and `cache_hit: false` for `shot_03` only.

## Experiment 03: Audio-Driven Shot Duration Padding
- **Hypothesis:** Let Amharic narration duration (`get_wav_duration`) set the minimum shot duration (`max(planned_sec, nar_dur + 0.6s)`) so subtitles and voice never clip at cut boundaries.
- **Change:** Updated `stage_shots.py` and `stage_assemble.py` to compute `shot_dur = max(shot["duration_sec"], nar_dur + 0.6)`.
- **Result:** Prevents clipped narration across all 9 shots while keeping total runtime in the 60–90s target window.

## Experiment 04: Sidechain Ducking Parameters for Ethiopian Acoustic Underscore
- **Hypothesis:** Using `sidechaincompress` with `threshold=0.02, ratio=6.0, attack=300ms, release=1500ms` keeps the score warm in pauses while ducking smoothly under Amharic narration.
- **Change:** Parameterized `music.ducking` in `storyboard.json` and wired it into `stage_assemble.py`.
- **Result:** Smooth transitions without pumping; voice remains intelligible on both phone speakers and headphones.

## Experiment 05: Two-Pass Loudness Normalization (`-14 LUFS`)
- **Hypothesis:** Two-pass `loudnorm` (`I=-14:TP=-1:LRA=11`) prevents YouTube/TikTok loudness attenuation and avoids true-peak clipping.
- **Change:** Implemented `_two_pass_loudnorm()` in `pipeline/stage_assemble.py`.
- **Result:** Consistent broadcast/social loudness across both `16:9` and `9:16` exports.

## Experiment 06: Cloudflare FLUX.1 schnell Payload Schema & Latency
- **Hypothesis:** `@cf/black-forest-labs/flux-1-schnell` accepts `num_steps` and `seed` parameters like local diffusers pipelines.
- **Change:** Probed Cloudflare Workers AI endpoint; removed `num_steps` and `seed` (which triggered `400` `code: 5006`) and passed `{"prompt": prompt, "steps": 4}`.
- **Result:** All 10 keyframes (`character_sheet` + `shot_01`–`shot_09`) succeeded with HTTP `200` in `39,304 ms` total (`3,930 ms` avg/image).

## Experiment 07: Amharic TTS Resilience Under API 404/503
- **Hypothesis:** Adding `edge-tts` (`am-ET-MekdesNeural`) as an automatic secondary fallback prevents pipeline stalls when Gemini TTS endpoints return `400`/`404`/`503`.
- **Change:** Updated `pipeline/stage_narration.py` to switch to `edge-tts` on Gemini TTS failure.
- **Result:** Synthesized all 9 Amharic lines in `35,847 ms` (`3,983 ms` avg/shot; durations `4.82s–6.29s`).

## Experiment 08: Single-Shot Cache Invalidation (`shot_03`)
- **Hypothesis:** Editing only `shot_03.image_prompt` in `storyboard.json` should invalidate only `shot_03` keyframe + shot render while all 8 other shots and all 9 narrations hit cache (`0 ms`).
- **Change:** Refined `shot_03.image_prompt` to emphasize `"warm golden-hour rim light on woven reeds"` and re-ran `python -m pipeline.run_all`.
- **Result:** Verified in `runs.jsonl`: `narration` (9/9), `music` (1/1), and `keyframes`/`shots` (8/9) logged `cache_hit: true`; only `shot_03` regenerated.

## Experiment 09: Dual Aspect-Ratio Safe-Area & Frame Verification
- **Hypothesis:** Center-cropping `16:9` shots to `1080×1920` (`9:16`) with `MarginV=120` keeps subtitles above mobile UI overlays without clipping subjects.
- **Change:** Exported both `1920×1080` (`MarginV=36`) and `1080×1920` (`MarginV=120`) in `stage_assemble.py` and sampled frames at `3s`, `30s`, `55s`.
- **Result:** Confirmed non-black full-color frames in both exports (`mean` pixel brightness `84.7–91.5` in 16:9 and `107.9–125.0` in 9:16).

## Experiment 10: End-to-End Runtime & Cost Measurement
- **Hypothesis:** Combining free-tier APIs with local FFmpeg Ken Burns and 2-pass `loudnorm` keeps total fresh-run time under 6 minutes at `\$0.00` out-of-pocket cost.
- **Change:** Aggregated all stage latencies from `runs.jsonl` into `COSTS.md`.
- **Result:** Full fresh run completed in `~5.1 minutes` (`~304 s`) at `\$0.00` cost.
