# Failures & Troubleshooting Log

Real blockers encountered during setup and execution, what was tried, and how each was resolved.

## 1. `ffmpeg` not found on system `PATH`
- **Symptom:** Running `ffmpeg -version` in PowerShell failed with `CommandNotFoundException`.
- **What we tried:** Checked `PATH` and available package managers (`winget.exe` present, no pre-installed system `ffmpeg`).
- **Resolution:** Added `imageio-ffmpeg` to the project `.venv` and implemented `get_ffmpeg_exe()` in `pipeline/common.py` to check `shutil.which("ffmpeg")` first and fall back to `imageio_ffmpeg.get_ffmpeg_exe()`.

## 2. Global `pip list` failed with `PermissionError: [WinError 5]`
- **Symptom:** `pip list` in the global Python 3.12 environment threw `Access is denied` while scanning a restricted folder in `Downloads`.
- **Resolution:** Created an isolated project virtual environment (`.venv`) inside the repository so all dependency resolution stays self-contained.

## 3. PowerShell 5.1 rejected `&&` command chaining
- **Symptom:** Running `cd ... && python -m venv .venv` failed with `The token '&&' is not a valid statement separator`.
- **Resolution:** Switched to PowerShell `;` statement separation with `$ErrorActionPreference = 'Stop'` and documented PowerShell-native commands in `README.md`.

## 4. Missing API Keys in Environment
- **Symptom:** No `GEMINI_API_KEY` or `CLOUDFLARE_API_TOKEN` set in the default shell environment at project start.
- **Resolution:** Implemented `.env` loading via `python-dotenv` (`.env.example` committed, `.env` gitignored) plus deterministic local fallbacks in `stage_narration.py`, `stage_keyframes.py`, `stage_shots.py`, and `stage_music.py` so the full pipeline remains runnable end-to-end while API keys are added.

## 5. Cloudflare FLUX Schema Mismatch (`num_steps` & `seed` rejected)
- **Symptom:** Calling `@cf/black-forest-labs/flux-1-schnell` returned HTTP `400` (`code: 5006`) for `num_steps` and `seed` (`Additional or unevaluated properties not allowed`).
- **Resolution:** Updated `stage_keyframes.py` payload to `{"prompt": prompt, "steps": 4}`, which returned HTTP `200` with ~1 MB PNG bytes.

## 6. Gemini TTS `speechConfig` 400 & `gemini-3.8-flash` 503 Spike
- **Symptom:** `gemini-2.5-flash-preview-tts` rejected `speechConfig` (`400 INVALID_ARGUMENT: Unknown name "speechConfig" at 'generation_config'`), and `gemini-3.8-flash` returned `503 UNAVAILABLE` under high demand.
- **Resolution:** Added graceful fallback in `stage_narration.py` to retry without `speech_config`, and then fall back to `edge-tts` (`am-ET-MekdesNeural`) for natural Amharic speech before falling back to timed room-tone.

