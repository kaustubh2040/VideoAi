# Local Shorts Studio v3.1 — History / Selective Living Motion

## Purpose

A **conservative, opt-in upgrade** to v3.0 that keeps its Gemini/Groq/Cloudflare
writing, research, visual generation and documentary audio. It adds locally rendered,
paint-controlled living details to chosen shots, without generative image-to-video APIs.

## Exactly one video per button click

- The dashboard now has a **Generate 1** tab and one Generate button.
- It calls `pipeline.make_interactive()` once and makes exactly **one** new topic
  and **one** generation attempt. If QA fails, it leaves the result for inspection.
  It will not silently generate a second topic in the same click.
- Click Generate again to choose a new topic, using the persisted history to
  avoid duplicates. Previous topic history is imported from older local installs
  on the first launch, if available.
- The **separate scheduled daily/CLI batch** remains governed by
  `[schedule].videos_per_day = 2` if you have installed that scheduler. The
  dashboard button never triggers the scheduled batch.

## Optional painted living motion

1. Generate normally and open the **Living scenes** tab.
2. Select the finished video, still image, and effect:
   - water: subtle flowing ripples
   - clouds: slow drift
   - fire: flame shimmer/flicker
   - flag: small, pole-anchored cloth ripple
   - light: subtle lantern illumination fluctuations
   - foliage: gentle wind sway
   - smoke: low-speed drifting texture
3. Paint precisely the moving region, using the in-app **Paint, Erase, Clear,
   Save painted region** tools. A blue/orange/etc. overlay identifies the mask;
   it will **not** appear in the finished video.
4. Optionally click **Suggest region (local)** and visually accept the result;
   a suggestion is never applied automatically. You may also upload a PNG mask.
5. Preview a 2.5-second clip, then **Apply painted motion & re-render SAME video**.
   Rendering reuses the existing scene assets/audio. No extra model API calls.
6. The original video and metadata are preserved. If the applied motion is
   unnatural, click **Restore original video** (reverts just the local file).

Unpainted scenes use the unchanged v3.0 motion renderer. Painted scenes use a
mask-bounded CPU-friendly OpenCV implementation; pixels outside the saved masks
are unchanged *during the effect render*. We deliberately do NOT apply an extra
camera zoom to painted scenes, because that would move the painted geometry or
reveal holes. The final video still has the prior audio, captions and transitions.

The feature does NOT create real eye blinking, human walking, 3D cloth physics,
or other general image-to-video generation. Flag movement is an approximation.
Painted regions are never guaranteed to improve the aesthetics; preview and
revert bad effects. Your final human review remains required.

## Stability / rollback / efficiency

- Renders effects in memory around the selected region, using the existing FFmpeg
  encoder. No extra cloud calls or paid tools. No new third-party painter library:
  the mask editor is a self-contained Streamlit components-v2 canvas.
- The original `final_video.mp4` plus its `meta.json` is preserved as a stable
  pre-motion baseline even after multiple rerenders.
- Every applied rerender makes a temporary rollback copy and **restores the
  previous video** if rendering fails or mandatory QA rejects the result.
- Re-rendering checks for cached scene `.wav` and `.json` first. It refuses to
  regenerate missing TTS, ensuring it cannot surprise you with another model
  call or extra charges.
- The Streamlit start script checks Python/FFmpeg/dependencies, logs failures,
  retries unused ports 8501–8530, and maintains your private configuration.
- Your current history-specific config, narrator, licensing safeguards, and
  manual YouTube approval remain in place.

## Verification completed in the build environment

- All Python modules compiled.
- Automated regression tests cover the original v3 features, exact single click,
  masked pixels, preview video, and error rollback.
- A small native 1080x1920 FFmpeg mask render passed.
- An **offline mock** end-to-end pipeline completed one video, then applied
  a painted mask to the SAME video without regenerating the narration/topic.
- The HTML canvas JS parsed with `node --check`.
- ZIP content integrity verified.

## Honest limitations

Windows UI painting and live APIs were **not** exercised in this container.
A 55-second live production job on your 4 GB GPU has **not** been benchmarked;
the 20-minute total is an engineering target, not a guarantee. Streamlit
components-v2 needs a compatible version (requirements pins Streamlit >=1.53).
Fresh installs require Python 3.11/3.12, FFmpeg, and internet for dependencies.

**YouTube monetization and copyright cannot be guaranteed.** Historical claims,
AI outputs, music licensing and any synthetic-media disclosure remain subject to
separate editorial review. Only install this private ZIP for your own use because
it includes previously supplied API credentials; rotate those exposed keys.
