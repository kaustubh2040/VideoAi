# Local Shorts Studio v3.3 — Staged Living Motion & Full-Video Repair

## Verified defects in v3.2

1. **Painter crashes**: `mask_png` provided as v2 `default` without `on_mask_png_change`. The v2 custom-component API rejects unregistered states. Fixed by explicitly registering the callback in `painter_widget()`.
2. **No usable brush**: painter never mounted due to the exception. A visible brush-outline cursor, paint/erase/clear/save controls and saved-mask restoration are provided. Tested in Chromium with actual mouse drawing and reading the PNG returned from Save.
3. **Video shorter than sound**: uploaded sample video had 284 frames / 9.467 s of picture and 45.004 s of audio. Old quality checking used container duration only. The renderer now groups cuts before optional dissolves, verifies actual picture duration, and falls back to an integrity-checked clean join if needed. Quality approval now blocks picture/audio duration mismatch.
4. **Wrong stage order**: prior UI only painted finished videos. The dashboard now prepares one script and its images, waits for mask review or a skip action, then narrates and renders that same topic. Retains existing optional post-render editing.

## Use it

Double-click `START_STUDIO.bat` after extraction. Open tab **1 Prepare**; click once to select exactly one new history topic and create script/images. Then go to tab **2 Living scenes / Render**, inspect/paint/save/preview masks or click **Skip painting & render**. Review video, source notes and approval controls under tab 3. The cinematic editor remains available.

A failed preparation can resume the same topic from cached plan/images. Finalization does not select another topic or re-generate source images. A failed finalization leaves prepared images for retry. Masks are saved independently; original images remain untouched. The former complete single-step `daily` workflow remains for automated schedules.

## Testing performed

- Python compile + 34 regression tests, including video-track mismatch and an 11-shot transition join.
- Browser/Chromium painter smoke test: visible cursor, drag painting, Save outputs real RGBA PNG with painted pixels.
- Offline mock integration: prepare one topic/8 scenes, no speech or final video before review; finalize with painted water mask and with Skip. Both outputs covered full audio duration and passed video QA at reduced resolution.
- ZIP integrity and credential scrubbing.

**Not yet verified:** Windows GUI end-to-end, live provider quota, output subjective ratings, or a 55-second render on your 4 GB GPU. No claim of universal error-free operation or guaranteed monetization is made.

## Security & upgrades

The complete archive includes `.env` as an empty template, not your previously shared keys. The Windows bootstrap imports existing local credentials and custom settings from `%LOCALAPPDATA%\LocalShortsStudio\settings` or earlier installations. The small patch deliberately does not overwrite `.env`, `config.toml`, `data/`, `output/`, or `.venv/`. Rotate previously exposed API credentials.
