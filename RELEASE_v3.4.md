# Local Shorts Studio v3.4 — Conservative Auto Living Motion + Smart Editorial Graphics

## What changed (December 2026)

This version builds directly on the v3.3 staged workflow. It **does not** replace the existing history niche, Gemini/Groq scripts, Gemini/Edge narration, Cloudflare images, Living Motion, Cinematic Polish, manual painting, review/approve, one-video-per-click behavior, or Windows auto-port launcher.

### New normal flow

1. `1 · Prepare story & images`: prepare **one new history topic** and images. The generation remains paused BEFORE narration and final video output.
2. `2 · Living scenes / Render`: choose **🤖 Automate masks & render one video**, **🤖 Auto-mark, then review**, the manual painter, or **Skip painting & render**. No additional script or image API calls are made when masking.
3. The automatic mode uses a locally executed **pretrained SkyWater-Seg ONNX model** to separate sky, water and people (licensed MIT); then filters cloud candidates by color/geometry. Bright flames and small foliage candidates are conservatively screened with local color/geometry/texture rules. **Smoke, flags, eye blinks and crowds are deliberately not automatically animated**; these can be manually reviewed/painted where suitable.
4. The trained ONNX model (~95 MB) downloads **once** upon first use of the automatic button, into `assets/models/`. If the download fails, it reports the limitation, skips model-dependent effects and can still render via the existing pipeline. It does NOT falsely claim to have AI-segmented objects when no model was available.
5. The assistant does not animate arbitrary objects. It abstains on small, uncertain or overlapping regions, avoids detected faces/people, caps the number of auto-masked scenes (default five), and never overwrites user-painted masks. All automatic masks are rendered at 55% of the usual displacement strength. Original stills remain unchanged. In fully automatic mode, existing whole-image camera depth movement remains available but the old color-guessed fire/water/smoke extras are disabled on scenes without approved masks.
6. The local `auto_motion_report.json` records model availability, decision method, selected effects, confidence and skip reasons. The `auto_motion_preview.jpg` storyboard makes selections visible. Click Auto-mark, then review if you want to inspect/correct masks BEFORE rendering.
7. Newly generated videos use **Smart Editorial Graphics**: the big opaque black hook and fact slabs are replaced with smaller outlined text, fade/scale animation, and local face-aware placement. Facts/dates are never invented by the overlay module. Optional info cards are withheld if the script fact-check was skipped or contains unresolved claims.

### Requirements

- Your existing Python, FFmpeg, OpenCV, `onnxruntime` and Streamlit stack. No new pip dependencies or paid model API.
- A one-time internet connection to retrieve the optional MIT ONNX model when Auto mode is first used. Model license and card: https://huggingface.co/Realcat/skywater_seg. Code: https://github.com/Vincentqyw/skywater. Model/weights are **not distributed in the ZIP**.
- Model inference runs on the CPU and does not require more than the original 4 GB GPU. Full 55s/1080×1920 rendering within 20 minutes remains a **target**, not a confirmed benchmark on your Windows PC.
- Initial downloadable weights may change; failure to download or run them is a safe degraded mode, not an excuse for incorrect masks. To enforce trained-only automation, review `auto_motion_report.json` and ensure `trained_model_used: true`.

### Accuracy and limitations

The trained model recognizes **sky/water/person**, not specific flames, branches, flags or smoke. Heuristic fire and foliage proposals are conservative, **not perfect**. A painter-mask also cannot produce authentic physical motion in arbitrary scenes. Review before upload, especially scenes with orange clothing/skin, architecture, or complex tree branches. A QA-passed MP4 is **not** a guarantee of factual truth, copyright clearance, or YouTube monetization approval.

### Update your working v3.3

The separate v3.4 **patch ZIP** includes only new/changed source files and docs. Close the running studio, extract the patch and copy its contents into the existing `LocalShortsStudio` folder, replacing matching files. It intentionally does not overwrite `.env`, `config.toml`, `.venv`, `output`, `data`, or `logs`. Then double-click your existing `START_STUDIO.bat`.

A full one-click ZIP is also supplied with *blank* `.env` credentials; the Windows bootstrap automatically reuses previous local credentials/settings where available. Your previously exposed keys should be rotated. Keep all local credentials off GitHub.

### Test coverage

- Automated regression tests for old single-click, staged video completion, safe rendering, custom painter, and videos with mismatched video/audio tracks.
- Automatic model-output simulation verifies water mask placement and explicit protection of people; model-less fallback refuses to invent water/sky masks.
- Automatic masks have provenance and reduced movement strength; manual overwrite takes precedence.
- Fire false-positive regression against the attached Nalanda courtyard sample.
- Full local three-scene render with masked water, Hindi narration captions, smart typography, and FFmpeg video-track duration check.
- Test-generated previews of the user's supplied opening portrait and courtyard, confirming the removal of black hook/fact slabs.

**Environment limitation:** live model download/inference, Windows UI rendering, live third-party API calls and 20-minute end-to-end timing were not testable in the container. Do not treat this as a 100% error-free certification.
