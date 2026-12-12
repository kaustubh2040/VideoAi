# Local Shorts Studio v3.0 — History Final Quality Gate

This update preserves the v2.9 Windows launcher, automatic port selection, narration engine,
image provider selection, and history niche. Double-click START_STUDIO.bat.

Fixes implemented:
- Anachronism-aware image prompts (no phone UIs, chat screenshots, modern devices, fantasy castles).
- Image verification failures no longer silently return a clean status.
- Obvious vision defects and near-duplicate final scenes block review approval.
- Cached scenes are rechecked; earlier images no longer silently bypass visual verification.
- Gentle per-scene audio tempo correction when a video would exceed its 55 second limit,
  with word-level caption timing adjusted to match. If >16% speedup is needed,
  the pipeline leaves the voice natural and fails duration QA instead.
- Reuses v2.9 auto-port and persisted Windows configuration.

Important: Vision screening depends on free API quota and cannot prove historical authenticity.
When unavailable, video is flagged for human verification. A person must review every finished
video and verify factual claims, rights and image accuracy before approving or uploading.
The complete end-to-end render and Windows launcher must still be tested on the target PC.
This package contains private configuration. Do not upload it to GitHub or distribute it.

- Generates a free review contact sheet (`review_storyboard.jpg`) for every completed Short.
- Blocks approval of QA-failed videos in both the dashboard and CLI (previously allowed).
