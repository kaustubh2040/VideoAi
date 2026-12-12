"""Human review for lightweight, source-gated v3.6 documentary overlays."""
from __future__ import annotations

import json


def render_visual_director_tab(cfg):
    import streamlit as st
    from . import pipeline, visual_director as vd
    from .config import OUTPUT

    st.subheader("Visual Director · verified explainers")
    st.caption("Adds animated dates, timelines and numeric comparisons directly into the current image sequence. "
               "No script change, no narration change, no additional image or video-generation API calls.")
    st.warning("Visual Director is conservative: without source-grounded, clean fact-check results it creates "
               "no authoritative cards. Every video still needs your final historical-fact and licensing review.")
    ids = [it["id"] for it in reversed(pipeline.queue()) if
           it.get("status") in ("awaiting_motion_review", "ready_for_review", "failed_qa")]
    if not ids:
        st.info("Prepare one history story to see proposed visual explanations.")
        return
    vid = st.selectbox("Story", ids, key="v36_vd_story")
    folder = OUTPUT / vid
    plan_file = folder / "plan.json"
    if not plan_file.is_file():
        st.error("No saved story plan found.")
        return
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    try:
        saved = vd.get_or_create(folder, plan, maximum=int(cfg.get("visual_director", {}).get("max_aids", 3)))
    except Exception as exc:
        st.error(f"Visual Director could not open the plan: {exc}")
        return
    if not saved.get("verified"):
        st.info(saved.get("reason") or "No verified facts available for graphical explanation.")
        return
    st.write("**Automated suggestions based on facts already present in the script:**")
    enabled = st.checkbox("Use selected visual explanations", value=saved.get("enabled", True), key=f"v36_on_{vid}")
    new_aids = []
    for item in saved.get("aids", []):
        scene = int(item["scene"])
        with st.expander(f"Scene {scene} · {item['kind']} · {item['text']}", expanded=False):
            img = folder / "images" / f"scene_{scene:02d}.png"
            c1, c2 = st.columns([1,2])
            if img.is_file():
                c1.image(str(img), width=160)
            checked = c2.checkbox("Show this visual explanation", value=bool(item.get("enabled", True)),
                                  key=f"v36_aid_{vid}_{scene}")
            c2.caption("Fact text is taken from this story's existing verified info card, not invented by the editor.")
            if item["kind"] == "timeline":
                c2.write("Time markers: " + ", ".join(saved.get("timeline_years", [])))
            if item["kind"] == "comparison":
                c2.write("Two-part numerical comparison; both numbers remain exactly as scripted.")
            new_aids.append({**item, "enabled": checked})
    save_choice = st.button("Save visual explanation choices", type="primary", key=f"v36_save_{vid}")
    if save_choice:
        try:
            vd.save(folder, {**saved, "enabled": enabled, "aids": new_aids})
            st.success("Saved. The next Render or Skip & Render uses these choices automatically.")
        except Exception as e:
            st.error(str(e))
    # Optional 100% human-entered, not-to-scale sequence; we NEVER infer routes.
    with st.expander("Optional: schematic route from independently verified locations", expanded=False):
        st.caption("This is a sequence diagram, NOT a geographic map or historical border reconstruction. "
                   "Enter 2–4 actual locations only when you have confirmed them from sources.")
        location_scene = st.number_input("Show in scene", min_value=1, max_value=len(plan["scenes"]), value=min(3, len(plan["scenes"])), key=f"v36_route_scene_{vid}")
        route_text = st.text_input("Stops in verified sequence (use > between them)", placeholder="Jhansi > Kalpi > Gwalior", key=f"v36_route_text_{vid}")
        confirmed = st.checkbox("I verified that these locations and their order match the historical sources", key=f"v36_route_check_{vid}")
        if st.button("Save schematic route", key=f"v36_route_add_{vid}"):
            stops = [vd._safe(x, 30) for x in route_text.split(">") if vd._safe(x, 30)]
            if len(stops) not in (2,3,4) or not confirmed:
                st.error("Enter 2–4 locations and confirm their provenance before saving.")
            else:
                base = vd.get_or_create(folder, plan)
                aids = [a for a in base.get("aids", []) if int(a["scene"]) != location_scene]
                aids.append({"scene": int(location_scene), "kind": "route", "text": "सांकेतिक मार्ग", "stops": stops,
                             "enabled": True, "reason": "User-verified locations; NOT TO SCALE"})
                if len(aids) > 4:
                    aids = aids[:4]
                vd.save(folder, {**base, "aids": aids})
                st.success("Saved schematic route. The map is not implied to be geographically scaled.")
                st.rerun()
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8")) if (folder / "meta.json").is_file() else {}
    if meta.get("status") in {"ready_for_review", "failed_qa"}:
        st.divider()
        st.caption("Already rendered? Reapply from cached images/voice only. The original MP4 is backed up; "
                   "if QA fails, the previous version is restored.")
        if st.button("Apply Visual Director to this existing video (local re-render)", key=f"v36_apply_{vid}"):
            try:
                with st.spinner("Re-rendering from saved images and narration without any model calls..."):
                    result = pipeline.rerender_visual_director(cfg, vid)
                st.success("Video re-rendered with saved explanations. Inspect the result before approving.")
                st.video(result["video"])
            except Exception as exc:
                st.error(f"The edit was not applied: {exc}. Existing video was preserved.")
