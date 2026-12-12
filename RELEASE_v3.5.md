# Local Shorts Studio v3.5 — Scene-Grounded Motion Assistant

**What this fixes:** The old v3.4 automation treated water/cloud/people as real neural-network classes but attempted fire and foliage detection largely from colors. That could animate clothing, terrain, buildings, or none of the genuine moving subjects. v3.5 replaces ungrounded auto decisions with a **two-evidence decision gate**: the story's scene-specific visual prompt must mention a relevant subject **and** the local image must contain independently detected pixels that fit that subject. Ambiguous regions stay still.

## What the assistant ACTUALLY knows

- **Sky, water, and people:** the existing MIT-licensed SkyWater-Seg ONNX network (downloaded once, ~95 MB, CPU), subject to the new per-scene prompt and mask quality checks.
- **Flame and foliage candidates:** OpenCV color/texture/geometry detectors, now checked against the scene description. They are NOT trained neural classes. Flame detection now preserves peripheral flames near, but outside, a protected face.
- **User-supervised local learning:** when you've hand-painted and saved at least two examples of fire or foliage, the assistant compares future candidates against those examples and can **reject mismatching regions**. This is a lightweight appearance filter, NOT training a new vision foundation model. It never invents more moving pixels based on sparse examples.
- **Flags, smoke, eye blinks, crowds, weapons, buildings:** still manual-only, since safely segmenting and animating them automatically on arbitrary historical illustrations isn't solved by this model.

## Changes from v3.4

1. Read each prepared story's `plan.json`. Don't auto-animate a type absent from its *specific* shot description (and don't count `no fire` as a positive fire mention). A missing plan means safe abstention.
2. Run trained pixel segmentation where available; protect people/faces, use small masks, reject large confusing regions.
3. Tune flame boundary detection for actual irregular bright flames; reduce overly broad face protection that hid real background flames.
4. Scan **all scenes** before selecting masks. Choose the most defensible candidates first, no more than five scenes total or two per element type. Previously the first five candidates could crowd out better later ones.
5. Reuse human-painted masks as a local, offline appearance filter; load the training examples **once per video**, not once per scene. Manual masks always take priority.
6. Button to remove **auto-selected** masks only, leaving your manual masks intact. You can rerun detection on a prepared story.
7. Keep the 2-stage flow: **Prepare ONE story → optional Auto-mark/Review/Manual/Skip → render the SAME video → review → approve.** No new script, image, or audio API calls for local auto-masking.
8. Same startup and free-tier model choices as v3.4. No additional Python dependencies; existing one-click port-fallback launcher retained.
9. Structured `auto_motion_report.json` for every scene explains which effect was selected or why it abstained; `auto_motion_preview.jpg` displays visible masks.

## Installation

- **Existing v3.4:** Close the app. Extract `LocalShortsStudio_v3.5_Update_Existing_v3.4.zip`, copy its `LocalShortsStudio/*` over your existing `LocalShortsStudio` folder (replace matching files). No `.env`, `config.toml`, `.venv`, `output/`, or `data/` is in the patch. Open `START_STUDIO.bat` normally.
- **New installation:** Extract full ZIP, double-click `START_STUDIO.bat` inside `LocalShortsStudio`. It searches previous installations / Windows settings store for saved keys and configuration. If no previous legitimate credentials exist, you must enter your own valid API keys once. It does not bundle previously exposed secrets.
- **Use:** Tab 1 prepares one topic; tab 2 offers **Auto-mark, then review** (recommended first), **Automate masks & render**, **Paint**, or **Skip & Render**. Approved masks are local to that video's image directory.

## Important limitations

- **Not a universally trained agent.** No one can promise pixel-perfect fire/tree/smoke segmentation or photorealistic movement for any generated image on this hardware with no training set. v3.5 prioritizes avoiding *wrong* movement; sometimes this means the scene remains still.
- The local semantic model's pre-trained weights must download on first use. That download and inference could not be exercised in this offline build environment, so Windows user validation is needed.
- CPU inference on 4GB-GPU PCs is viable, but 55-second full video production under 20 minutes is a target, not a benchmark guarantee. Local test of a 2s, 1080×1920, 30fps masked fire clip took approximately 2.4 seconds on the build host; different hardware may vary.
- Scene context is from an AI-generated prompt and can itself be inaccurate. The system conservatively requires **independent** visual evidence and human review.
- Cinemagraph motion is **selective local motion**, not synthesized human action or fully live historical film. It does not by itself guarantee YouTube monetization or copyright clearance. YouTube reviews originality and authenticity across the channel. Review facts, assets, visuals and disclosures before publication.

## Repositories considered

- [SkyWater-Seg / MIT](https://github.com/Vincentqyw/skywater_seg) — retained as the lightweight verified-class, CPU ONNX baseline.
- [CLIPSeg](https://github.com/timojl/clipseg) — text-guided segmentation; available ONNX checkpoint is much larger and its output on Indian historical illustrations was not tested. Not added to mandatory install.
- [MobileSAM / Apache 2.0](https://github.com/ChaoningZhang/MobileSAM) — good click/box-based refinement, but it does **not** identify object classes on its own. Not used as a fake automatic classifier.
- [Microsoft Florence-2-base / MIT](https://huggingface.co/microsoft/Florence-2-base) — image-to-text grounding candidate with extra model dependencies, download, memory and speed costs. Not enabled without benchmarking the real hardware.
- Three.js adds a 3D browser renderer, not a semantic fire/flag detector or true inpainting. Keeping the OpenCV/FFmpeg renderer avoids extra GPU load and packaging risk.

Source Python + tests are included. The package contains no remote application code and no telemetry beyond the existing configured upstream providers.
