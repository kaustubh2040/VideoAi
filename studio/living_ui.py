"""Optional Streamlit mask painter and short preview for an already finished Short.

This is deliberately *post-generation*: the Generate button still returns one
complete video without waiting for a human to paint masks.
"""
from __future__ import annotations

import base64
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import living, pipeline
from .config import OUTPUT


def color_mask(rgba, color: str) -> np.ndarray:
    """Extract ONLY painted strokes of the currently selected color."""
    a = np.asarray(rgba)
    if a.ndim != 3 or a.shape[-1] not in (3, 4):
        raise ValueError("Painter returned an unexpected image format")
    rgb = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.int16)
    dist = np.max(np.abs(a[:, :, :3].astype(np.int16) - rgb), axis=2)
    selected = dist < 45
    if a.shape[-1] == 4:
        selected &= a[:, :, 3] > 25
    return (selected.astype(np.uint8) * 255)


def _load_uploaded_mask(data: bytes, color: str) -> np.ndarray:
    with Image.open(BytesIO(data)) as im:
        if im.mode == "L":
            a = np.array(im)
            return (a > 40).astype(np.uint8) * 255
        return color_mask(np.array(im.convert("RGBA")), color)


def render_living_tab(cfg):
    import streamlit as st

    st.subheader("Selective Living Motion — optional")
    st.caption("Stage 2 of generation: after script and images are ready, paint optional moving "
               "regions (water/fire/cloud/flag), save the masks and render. Or skip painting. "
               "No new topic or image credits are used by this stage.")
    available = [x for x in reversed(pipeline.queue())
                 if x.get("status") == "awaiting_motion_review" or
                 (x.get("status") in ("ready_for_review", "failed_qa")
                  and not x.get("youtube_id")
                  and (OUTPUT / x["id"] / "final_video.mp4").is_file())]
    available.sort(key=lambda x: x.get("status") != "awaiting_motion_review")
    if not available:
        st.info("First open tab 1 and prepare one history topic. Its images will appear here BEFORE rendering.")
        return
    ids = [x["id"] for x in available]
    title = {x["id"]: x.get("title", "Untitled") for x in available}
    vid = st.selectbox("Video", ids, format_func=lambda x: f"{title.get(x, '')} · {x}", key="live_vid")
    folder = OUTPUT / vid
    selected_meta = next(x for x in available if x["id"] == vid)
    awaiting_render = selected_meta.get("status") == "awaiting_motion_review"
    if awaiting_render:
        st.success("Story and images are prepared. Paint optional areas, or scroll down to Skip & Render.")
    else:
        st.info("This is an existing finished video. Painting will re-render the same video only if you choose Apply.")
    shots = sorted((folder / "images").glob("scene_[0-9][0-9].png"))
    if not shots:
        st.warning("This video has no generated still-image scenes to paint.")
        return
    # Stage 2A: conservative local region assistant. This is part of the
    # regular prepared-story pipeline, BEFORE narration or final rendering.
    if awaiting_render:
        from . import auto_motion
        st.markdown("### 🤖 Automatic Living Motion (local trained detector)")
        st.caption("Scene-grounded local motion assistant: trained sky/water/person pixels must agree with "
                   "the planned scene. Fire/foliage additionally need independent visual tests, and "
                   "your manually corrected masks can veto dissimilar candidates. No new paid API. "
                   "Flags, smoke, eye blinks, bodies and ambiguous regions remain manual-only.")
        from .motion_learning import count_examples
        feedback = count_examples()
        st.caption("Learning from your confirmed manual masks: " +
                   ", ".join(f"{effect}: {count} example(s)" for effect,count in feedback.items()) +
                   ". At least two examples of an effect enable a conservative appearance filter; "
                   "this does NOT retrain a full neural segmentation network.")
        if auto_motion.is_installed():
            st.success("Local ONNX model ready (no daily model API limit).")
        else:
            st.info("First auto run downloads the ~95 MB MIT-licensed sky/water/person detector. "
                    "If unavailable, water/cloud auto-masking is skipped rather than guessed. "
                    "The rest of the pipeline remains usable.")
        ab, ac = st.columns(2)
        do_auto = ab.button("🤖 Automate masks & render one video", type="primary",
                            use_container_width=True, key=f"auto_finish_{vid}")
        do_review = ac.button("🤖 Auto-mark, then review", use_container_width=True,
                              key=f"auto_review_{vid}")
        if do_auto or do_review:
            try:
                with st.spinner("Running local scene segmentation; keeping uncertain regions unchanged..."):
                    report = auto_motion.analyze_story(shots, install=True, save=True,
                                 maximum_scenes=int(cfg.get("motion", {}).get("auto_max_scenes", 5)))
                st.write(f"Automatic motion prepared for {report['saved']} of {len(shots)} scenes. "
                         f"{report['skipped']} scenes safely left untouched.")
                if report.get('model_error'):
                    st.warning(report['model_error'])
                board = folder / "auto_motion_preview.jpg"
                if board.exists():
                    st.image(str(board), caption="Blue: water · Orange: fire · Gray: clouds · Green: foliage. Original images remain unchanged.", use_container_width=True)
                with st.expander("Local agent decision report (each scene)", expanded=True):
                    st.json(report)
                if do_auto:
                    with st.spinner("Producing narration and rendering one completed history Short..."):
                        strict_cfg = {**cfg, "motion": {**cfg.get("motion", {}), "auto_strict": True}}
                        finished = pipeline.finalize_prepared(strict_cfg, vid, skip_motion=False)
                    finished['auto_motion'] = {'regions': report['saved'],
                          'trained_model_used': report['trained_model_used'],
                          'model_error': report.get('model_error', '')}
                    pipeline.save_meta(folder, finished)
                    if finished.get('qa', {}).get('passed'):
                        st.success("Full video passed technical QA. Inspect the moving regions, historical facts, and licensing before YouTube approval.")
                    else:
                        st.error("Final render has QA issues; approval remains blocked.")
                    st.video(finished['video'])
                else:
                    st.success("Masks are saved. Review/edit below, then click Render with saved motion.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Automatic masking/rendering could not finish: {exc}. "
                         "Prepared story and images are preserved for retry.")
        st.divider()
        if st.button("Clear AUTO-selected masks only (keep my paintings)", key=f"clear_auto_{vid}"):
            removed=auto_motion.clear_auto_masks(shots)
            st.info(f"Cleared {removed} automatically generated masks. Your hand-painted masks were preserved.")
            (folder / "auto_motion_preview.jpg").unlink(missing_ok=True)
            st.rerun()
        previous_board = folder / "auto_motion_preview.jpg"
        if previous_board.is_file():
            with st.expander("Review previously selected automatic masks", expanded=False):
                st.image(str(previous_board), caption="Colors are preview overlays only. The final video contains no marking colors.",
                         use_container_width=True)
    chosen = st.selectbox("Image to edit", shots,
                          format_func=lambda x: f"Scene {living.scene_id(x)}", key="live_scene")
    st.write("**Paint only genuine moving objects.** Leave faces, buildings and important details untouched. "
             "Do not force movement into an unsuitable scene.")
    effect = st.selectbox("Motion type", list(living.EFFECTS),
                          format_func=lambda e: living.EFFECTS[e], key="live_effect")
    c1, c2 = st.columns([1, 1])
    with c1:
        stroke = st.slider("Brush width", 5, 75, 24, key="live_brush")
        st.caption("Paint the whole relevant region using the selected color. The color will NOT appear in the video.")
    with c2:
        strength = st.slider("Motion strength", 0.25, 1.0,
                             float(cfg.get("motion", {}).get("masked_strength", 0.7)),
                             step=0.05, key="live_strength")
        st.caption("Use small values for flags, torches and water; avoid excessive distortion.")
    with Image.open(chosen) as source:
        displayed = ImageOps.fit(source.convert("RGB"), (288, 512), method=Image.Resampling.LANCZOS)
    st.image(displayed, caption="Original (unchanged)", width=160)
    st.markdown("**Interactive painter below — move the cursor over the picture; "
                "hold the left mouse button and drag to paint.**")
    saved = living.list_masks(chosen)
    if saved:
        st.caption("Saved regions: " + ", ".join(living.EFFECTS[k] for k in saved))
    # First-party Streamlit component: no extra PyPI dependency or CDN.
    from .painter_component import painter_widget
    picture_io = BytesIO()
    displayed.save(picture_io, format="JPEG", quality=88)
    image_url = "data:image/jpeg;base64," + base64.b64encode(picture_io.getvalue()).decode("ascii")
    saved_url = ""
    if effect in saved:
        saved_url = "data:image/png;base64," + base64.b64encode(saved[effect].read_bytes()).decode("ascii")
    painter_key = f"paint_{vid}_{chosen.stem}_{effect}"
    fixed_side = "left"
    if effect == "flag":
        fixed_side = st.radio("Which side of the flag is attached to the pole?", ["left", "right"],
                              horizontal=True, key="flag_fixed_side")
    result = painter_widget(data={"image": image_url, "saved_mask": saved_url,
                                  "color": living.COLORS[effect], "brush": stroke}, key=painter_key)
    data_url = getattr(result, "mask_png", None)
    if data_url and data_url.startswith("data:image/png;base64,"):
        digest = hashlib.sha256(data_url.encode("ascii")).hexdigest()
        last_key = "saved_" + painter_key
        if st.session_state.get(last_key) != digest:
            try:
                data = base64.b64decode(data_url.partition(",")[2], validate=True)
                if len(data) > 2_000_000:
                    raise ValueError("Mask file too large")
                painted = _load_uploaded_mask(data, living.COLORS[effect])
                living.write_mask(chosen, effect, painted, fixed_side)
                st.session_state[last_key] = digest
                st.success("Painted area saved. Preview or continue to next scene.")
                st.rerun()
            except Exception as error:
                st.error(f"Painted region could not be saved: {error}")
    uploaded = st.file_uploader("Alternative: upload a grayscale/transparent mask PNG",
                                type=["png"], key=f"mask_upload_{vid}_{chosen.stem}_{effect}")
    if uploaded is not None and st.button("Use uploaded mask", key="upload_live_mask"):
        try:
            painted = _load_uploaded_mask(uploaded.getvalue(), living.COLORS[effect])
            living.write_mask(chosen, effect, painted, fixed_side)
            st.success("Uploaded mask saved")
        except Exception as error:
            st.error(f"Invalid mask: {error}")
    if st.button("Remove this region", key="clear_mask"):
        living.delete_mask(chosen, effect)
        # A v2 component can replay its last saved PNG on the next rerun.
        # Remember that digest rather than allowing a removed mask to reappear.
        if data_url:
            st.session_state["saved_" + painter_key] = hashlib.sha256(data_url.encode("ascii")).hexdigest()
        st.success("Mask removed; the source scene and current final video are unchanged.")
        st.rerun()
    suggestion_key = f"suggest_{vid}_{chosen.stem}_{effect}"
    suggest, accept = st.columns(2)
    with suggest:
        if st.button("Suggest region (local)", key="suggest_button"):
            proposal = living.suggest_mask(chosen, effect)
            if proposal is None:
                st.info("No confident color-region suggestion; paint the area yourself.")
                st.session_state.pop(suggestion_key, None)
            else:
                st.session_state[suggestion_key] = proposal
    proposal = st.session_state.get(suggestion_key)
    if proposal is not None:
        st.image(proposal, caption="Unapproved suggestion — check carefully before accepting", width=170)
        with accept:
            if st.button("Accept suggested region", key="accept_suggestion"):
                try:
                    living.write_mask(chosen, effect, proposal, fixed_side)
                    st.success("Suggestion approved and saved. Preview before applying.")
                    st.session_state.pop(suggestion_key, None)
                except Exception as error:
                    st.error(str(error))
    if effect in saved:
        st.image(Image.open(saved[effect]), width=170, caption="Approved region (white = permitted motion)")
    if st.button("Preview this scene — 2.5 sec", key="preview_motion"):
        if not living.has_masks(chosen):
            st.error("Save at least one painted region for this scene first.")
        else:
            preview = folder / "living_masks" / f"{chosen.stem}_preview.mp4"
            try:
                with st.spinner("Rendering local preview..."):
                    living.render_preview(chosen, preview, strength=strength)
                st.video(str(preview))
            except Exception as error:
                st.error(f"Preview failed without modifying the source video: {error}")
    preview = folder / "living_masks" / f"{chosen.stem}_preview.mp4"
    if preview.exists():
        st.caption("Saved preview uses the motion strength from the last Preview click. Preview again after changing it.")
    if preview.exists():
        st.video(str(preview))
    selected_count = sum(bool(living.list_masks(p)) for p in shots)
    st.divider()
    st.write(f"**{selected_count} of {len(shots)} stills have painted regions.** "
             "Unpainted scenes keep the proven v3 video motion.")
    if awaiting_render:
        st.markdown("### Finish this prepared video")
        st.write("Saving a region only changes the motion mask, not your original images. "
                 "You may paint several scenes or skip all manual motion.")
        a, b = st.columns(2)
        pressed_apply = a.button("🎬 Render with saved motion", key=f"finish_masked_{vid}",
                                  disabled=selected_count == 0, use_container_width=True)
        pressed_skip = b.button("⏭️ Skip painting & render", key=f"finish_skip_{vid}",
                                 use_container_width=True)
        if pressed_apply or pressed_skip:
            try:
                with st.spinner("Narrating, rendering the SAME prepared history topic, and checking final video..."):
                    result = pipeline.finalize_prepared(cfg, vid, skip_motion=pressed_skip)
                if result.get("qa", {}).get("passed"):
                    st.success("Video passed mandatory QA. Watch the complete result in Review & upload.")
                else:
                    st.error("Rendering finished, but QA failed. Review flagged issues before approval.")
                st.video(result["video"])
            except Exception as error:
                st.error(f"Video not finalized. Your prepared images and masks are saved: {error}")
    elif st.button("Apply painted motion & re-render SAME video", type="primary",
                   disabled=selected_count == 0, use_container_width=True):
        edited_cfg = {**cfg, "motion": {**cfg.get("motion", {}), "masked_strength": strength}}
        try:
            with st.spinner("Reusing cached audio and images; no new topic or API calls..."):
                result = pipeline.rerender_masked(edited_cfg, vid)
            st.success("Re-render passed mandatory QA. Watch it before approving for YouTube.")
            st.video(result["video"])
        except Exception as error:
            st.error(f"Original video preserved. Motion re-render failed: {error}")
    baseline = folder / "video_before_living_motion.mp4"
    if baseline.is_file():
        st.divider()
        st.caption("A saved original video is available if the applied effect looks worse.")
        if st.button("Restore original video (undo applied motion)", key="restore_unmasked"):
            try:
                pipeline.restore_original_video(vid)
                st.success("Original video restored with its previous QA status. Painted masks remain editable.")
                st.rerun()
            except Exception as error:
                st.error(f"Could not restore: {error}")
    st.info("Eyes/people are deliberately excluded: they need generative animation and can easily distort faces. "
            "A painted mask cannot guarantee realistic motion; preview and reject anything unnatural.")
