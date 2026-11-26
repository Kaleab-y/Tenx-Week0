# Heritage Short Report — የጀጎል ገበታ (The Basket of Jugol)

## 1. What We Set Out to Make & For Whom
We built **የጀጎል ገበታ (*The Basket of Jugol*)**, a 60–90 second Amharic short film with English subtitles, an original Ethiopian pentatonic underscore, and a 1990s Ethiopian cinema aesthetic. It is designed for young Ethiopians in Addis Ababa and the diaspora watching on mobile (`9:16`) and YouTube (`16:9`), evoking the quiet pride and patience of Harari elders passing down the craft of weaving *geys* (baskets) inside Harar Jugol.

## 2. What We Learned From Our Audience
*(Fill in after your two 3-person user tests from `DESIGN.md`:)*
- **Radio Cut Test (3 viewers):** [Summarize what your 3 viewers said about the Amharic narration pacing, pronunciation, and music ducking, and which line/timing you changed in `storyboard.json`.]
- **Near-Final Cut Test (3 viewers):** [Summarize what your 3 viewers said about the 90s visual vibe, 9:16 framing, subtitle readability, and emotional ending.]

## 3. Hardest Problem & How We Solved It
Our hardest technical problem was **model API schema & availability drift under a tight deadline** (documented in `FAILURES.md` and `runs.jsonl`):
1. `gemini-2.5-flash-preview-tts` rejected `speechConfig` with `400 INVALID_ARGUMENT` and `gemini-3.8-flash` returned `503 UNAVAILABLE` under high demand. Rather than stalling, we added a graceful fallback chain in `pipeline/stage_narration.py` to `edge-tts` (`am-ET-MekdesNeural`), delivering natural Amharic narration in ~4.0s per shot.
2. Cloudflare Workers AI `@cf/black-forest-labs/flux-1-schnell` rejected `num_steps` and `seed` with `400` (`code: 5006`). Probing the endpoint directly revealed it expects `{"prompt": ..., "steps": 4}`, which immediately succeeded in ~3.9s per image.
3. `ffmpeg` was not on the system `PATH`, so we bundled `imageio-ffmpeg` in `.venv` and resolved it automatically in `pipeline/common.py`.

## 4. Suggested Practices: What Beat Instinct vs. What Did Not
- **What beat our instinct:** **SHA-256 input-hash caching + `storyboard.json` schema validation.** Initially it felt faster to hardcode scripts, but putting every prompt, duration, and ducking parameter in `storyboard.json` with `.meta.json` sidecars meant that fixing Cloudflare FLUX or tweaking a single shot did not waste time re-generating narration or music.
- **What did not work as expected:** **Relying on a single cloud TTS/video endpoint without local fallbacks.** Free-tier endpoints experience `503` spikes and schema changes; building deterministic local fallbacks (`edge-tts`, `ffmpeg-ken-burns`, `local-pentatonic-synth`) kept the pipeline 100% runnable end-to-end.

## 5. Going Beyond the Floor
- **Dual-aspect-ratio safe-area rendering:** One `storyboard.json` and one `run_all.py` command produces both `1920×1080` (`16:9`) and `1080×1920` (`9:16`) exports with `sidechaincompress` ducking (`threshold=0.02, ratio=6.0`), two-pass `-14 LUFS` loudness normalization, and safe-area subtitle margins.
- **Full observability:** Every model call, fallback, error, latency, and cache hit is recorded in `runs.jsonl`.

## 6. What We Would Build Next
1. Run **Wan 2.2 TI2V-5B** on Kaggle 2× T4 GPUs for key hero shots (`shot_03`, `shot_05`, `shot_06`) and **ACE-Step 1.5** for a richer acoustic *krar* score, dropping them into the existing `wan_shot_XX.mp4` / `acestep_score.wav` override hooks.
2. Add a small web UI where a family member can record a story in Amharic, Afaan Oromo, or Harari and auto-generate a validated `storyboard.json`.
