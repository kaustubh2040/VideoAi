# Local Shorts Studio v3.2 — Cinematic Polish

## Purpose

Cinematic continuity is a *local editing* improvement to v3.1. This is still a
history-only Hindi documentary Shorts studio. Existing Gemini/Groq/Cloudflare
research, picture generation, expressive narration, licensed music, optional
masked living-motion effects, manual approval and Windows automatic port choice
are retained.

## What is fixed

- **No more random slide/circle/zoom wipes.** Between scenes, the renderer uses
  clean visual cuts. For a small number of compatible reflective scene changes,
  it uses a restrained 0.2-second crossfade. No blurring or AI morphing.
- **No more automatic second-image punch-cut.** Each shot gets one continuous,
  gentle camera move. Masked living-motion shots keep their paint geometry.
- **Film-aware boundary planning** uses scene delivery emotion, thumbnail color
  similarity and exposure. This is a conservative heuristic, not a semantic
  understanding model; therefore clean cuts are the safe default.
- **Cinematic polish tab:** choose an existing **unpublished** video, inspect
  adjacent images and narration, select Cut or Short Dissolve, save, preview
  locally, then optionally apply the saved edits to the same video.
- **Safe local re-render** uses the already-created image and WAV caches. Missing
  scene narration blocks the edit instead of creating another TTS API request.
  Existing sound effects are reused from the original track.
- **Rollback:** the first version before Cinematic Polish is preserved as
  `video_before_cinematic_polish.mp4` with its original metadata. A failing
  render or mandatory QA restores the immediately previous video.
- **One button = one new topic/video.** The v3.1 Generate 1 behavior is unchanged.
- **No new Python packages or API keys required.** Uses existing FFmpeg,
  Pillow, numpy and Streamlit.

## One-click use

1. Extract the private ZIP. Open the `LocalShortsStudio` directory and double-click
   `START_STUDIO.bat`. It selects an available port and opens Streamlit.
2. Click **Generate 1** to make one new history Short.
3. Optionally use **Living scenes** to paint motion in suitable image regions.
4. Open **Cinematic polish**, inspect a transition, save any desired changes,
   preview, then press **Apply saved cinematic edits to SAME video**.
5. Rewatch the entire final result in **Review queue** before approving.

**Do not apply local edits to a video already approved or uploaded.** A video
already on YouTube is not changed by re-rendering a local file.

## Technical caveats

- The transition preview is a low-resolution approximation using simple camera
  movement. The final video retains Living Motion and fully synced captions.
- Local re-rendering still uses CPU/GPU cycles; no paid model requests are
  required. No new images, scripts or narration are generated.
- If factual/visual QA already failed, editing the transition will **not**
  magically clear historical inaccuracies or broken images.
- This installation has not been run on your exact Windows hardware. The
  20-minute total runtime goal requires measurement on your PC.
- Never share the private ZIP or `.env`, and rotate any previously exposed
  Gemini/Groq/Cloudflare credentials.

## Tests run for the release

- Compilation, regression checks, transition logic and local preview.
- Real FFmpeg mixed cut/dissolve joins.
- Offline end-to-end mock creation (one topic and video) plus same-video
  cinematic rerender/restore, with no external AI model use.

The original v3.1 package should be retained as an independent rollback.
