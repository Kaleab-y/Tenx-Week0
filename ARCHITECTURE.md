# Architecture

## Overview

The pipeline is built around a single declarative contract—`storyboard.json`—validated against `schema/storyboard.schema.json` (JSON Schema Draft 2020-12) before any stage executes.

```text
storyboard.json + schema/storyboard.schema.json
        │
        ▼
  [1. stage_script]      Schema validation
        │
        ▼
  [2. stage_narration]   Per-shot Amharic WAVs (Gemini TTS -> timed fallback)
        │
        ▼
  [3. stage_keyframes]   Character sheet + shot PNGs (Cloudflare FLUX -> Imagen -> local fallback)
        │
        ▼
  [4. stage_shots]       Moving clips (Wan 2.2 override if present -> FFmpeg Ken Burns zoompan)
        │
        ▼
  [5. stage_music]       Original score (ACE-Step 1.5 override if present -> pentatonic synth)
        │
        ▼
  [6. stage_assemble]    Concat + sidechaincompress ducking + SRT burn-in + 2-pass loudnorm + AI end card
        │
        ├──► outputs/final/heritage_short_16x9.mp4 (1920x1080)
        └──► outputs/final/heritage_short_9x16.mp4 (1080x1920)
```

## Stage Contracts & Caching

Every generated artifact (`*.wav`, `*.png`, `*.mp4`) writes a companion `.meta.json` sidecar containing the SHA-256 `input_hash` of its exact inputs (prompt, style block, seed, model name, and upstream file hash). On re-run:
- Unchanged shots are skipped (`cache_hit: true` in `runs.jsonl`).
- Editing one shot's `image_prompt`, `narration_am`, `seed`, or `ken_burns` invalidates **only that shot** and downstream assembly.

## Failure Handling & Retries

- **Transient API errors:** `retry_call` in `pipeline/common.py` retries up to 3 times with exponential backoff (`2s`, `4s`).
- **Graceful degradation:** If an external API key or GPU output is unavailable, each stage logs the failure to `runs.jsonl` and falls back to a deterministic local generator (timed room-tone, stylized 90s film still, FFmpeg Ken Burns motion, or pentatonic underscore) so `python -m pipeline.run_all` always produces a playable deliverable.
- **Secrets:** API keys are loaded from `.env` via `python-dotenv` and excluded via `.gitignore`.
