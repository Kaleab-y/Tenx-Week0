# Ethics, Consent, Licences & Labelling

## 1. Consent for Likeness and Voice

- **Real-person likeness:** None. Both characters (**Emama Halima** and **Selam**) are fictionalised, illustrated composites inspired by Harari family traditions. No real person's photograph, face, or personal biometric likeness is used.
- **Voice:** Narration uses a synthetic prebuilt voice (`Gemini TTS` / fallback) rather than voice cloning of any real individual.

## 2. AI Disclosure & Labelling Plan

- **In-video end card:** Every export (`16:9` and `9:16`) ends with a 3.0-second visible end card stating: *"Made with AI (Gemini TTS, FLUX / Wan pipeline, FFmpeg assembly)"*.
- **Platform disclosure:** When publishing to YouTube, TikTok, or Instagram Reels, the platform's built-in "Altered or synthetic content / AI-generated" disclosure toggle is switched on.
- **Provenance:** No watermarks or metadata are stripped from upstream model outputs.

## 3. Model & Output Licences

| Component | Model / Tool | Licence / Terms | Commercial / Sharing Notes |
| :--- | :--- | :--- | :--- |
| Script & TTS | Gemini 2.5 Flash / TTS | Google Gemini API Terms | Free tier; avoid sending private PII |
| Keyframes | FLUX.1 schnell (Cloudflare) | Apache 2.0 | Permissive; outputs usable |
| Moving Shots (GPU) | Wan 2.2 TI2V-5B | Apache 2.0 | Permissive; outputs usable |
| Moving Shots (Local) | FFmpeg `zoompan` | LGPL / GPL | Deterministic local processing |
| Music (GPU) | ACE-Step 1.5 | MIT | Outputs usable commercially |
| Assembly | FFmpeg + Pillow + NumPy | LGPL / HPND / BSD | Standard open-source stack |
