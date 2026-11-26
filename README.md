# የጀጎል ገበታ — The Basket of Jugol

A reproducible, multi-stage AI short film pipeline that turns a single validated contract (`storyboard.json`) into a 60–90 second Amharic heritage short film with English subtitles, an original ducked score, and an AI disclosure end card—exported in both **16:9** (horizontal) and **9:16** (vertical).

## Quick Start (One-Command Run)

```powershell
# 1. Clone and enter the repository
cd heritage-short

# 2. Create a virtual environment and install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt imageio-ffmpeg

# 3. Configure API keys (never commit .env)
Copy-Item .env.example .env
# Edit .env and add GEMINI_API_KEY, CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN

# 4. Run the full pipeline end-to-end
python -m pipeline.run_all
```

Or with `make`:
- `make validate` — validate `storyboard.json` against `schema/storyboard.schema.json`
- `make radio` — build Phase 1 radio cut (`outputs/final/radio_cut.mp4`)
- `make film` — run all stages and export `outputs/final/heritage_short_16x9.mp4` and `outputs/final/heritage_short_9x16.mp4`

### Regenerating a Single Shot

Change a prompt, seed, or narration line in `storyboard.json`, then re-run:

```powershell
python -m pipeline.run_all
```

Because every stage hashes its inputs into a `.meta.json` sidecar, **only the modified shot** regenerates; all unchanged shots are served from cache and logged as `cache_hit: true` in `runs.jsonl`.

## Repository Layout

```text
README.md              One-command run, pipeline overview, cost summary
storyboard.json        Single contract between all stages (9 shots, 1990s Ethiopian cinema vibe)
schema/                JSON Schema (Draft 2020-12) validated before every run
pipeline/              Modular stage scripts (script, narration, keyframes, shots, music, assemble, run_all)
runs.jsonl             Append-only structured log of every model/tool call
outputs/               Generated narration, keyframes, shots, score, and final 16:9 & 9:16 MP4s
DESIGN.md              Audience, intent, shot reasons, and user-test notes
ARCHITECTURE.md        Stage contracts, SHA-256 caching, retries, and fallbacks
EXPERIMENTS.md         Hypothesis -> change -> result experiment log
FAILURES.md            Real blockers encountered and how they were resolved
COSTS.md               Measured latency, GPU minutes, and list-price equivalents
ETHICS.md              Consent record, model/output licences, and AI labelling plan
```

## Measured Cost Summary

Running the pipeline on free-tier APIs (Gemini API free tier, Cloudflare Workers AI daily allowance) and local FFmpeg assembly costs **\$0.00 out-of-pocket** (see [COSTS.md](COSTS.md) for measured latencies and list-price equivalents).
