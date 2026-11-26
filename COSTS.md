# Costs, Latency & Quota Measurement

Measured from `runs.jsonl` on local Windows workstation (Python 3.12 + FFmpeg via `imageio-ffmpeg`).

## Stage Breakdown (Measured)

| Stage | Model / Tool | Free Tier / Local | Avg Latency | Full-Run Total | List-Price Equivalent |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Script & Validation | `jsonschema-validator` | Local (`\$0.00`) | `4 ms` | `4 ms` | `\$0.00` |
| Narration (9 shots) | `edge-tts-am-ET-MekdesNeural` | Free neural TTS (`\$0.00`) | `3,983 ms` / shot | `35,847 ms` (`35.8 s`) | ~`\$0.01` (commercial TTS equiv.) |
| Keyframes (10 images) | `@cf/black-forest-labs/flux-1-schnell` | Cloudflare free daily tier (`\$0.00`) | `3,930 ms` / image | `39,304 ms` (`39.3 s`) | ~`\$0.03` (`\$0.003` / image) |
| Moving Shots (9 clips) | `ffmpeg-ken-burns` (local) | Local CPU (`\$0.00`) | `3,316 ms` / shot | `~29,844 ms` (`29.8 s`) | ~`\$1.80–\$4.50` (9× Wan 2.2 GPU equiv.) |
| Music (1 track, 75s) | `local-pentatonic-synth` | Local CPU (`\$0.00`) | `1,278 ms` | `1,278 ms` (`1.3 s`) | ~`\$0.02` (music gen equiv.) |
| Radio Cut Assembly | `ffmpeg-radio-cut` | Local CPU (`\$0.00`) | `37,124 ms` | `37,124 ms` (`37.1 s`) | `\$0.00` |
| Dual Final Export (16:9 + 9:16) | `ffmpeg-assemble-dual` | Local CPU (`\$0.00`) | `162,241 ms` | `162,241 ms` (`162.2 s`) | `\$0.00` |

**Total End-to-End Fresh Run Time:** ~`5.1 minutes` (`~304 s`)  
**Total Out-of-Pocket Cost:** **\$0.00**  
**Cached Single-Shot Regeneration:** Unchanged stages report `0 ms` (`cache_hit: true` in `runs.jsonl`).
