"""Local Shorts Studio dashboard: generate on demand, review the queue, approve and upload."""
import contextlib
import io
import json
from pathlib import Path

import streamlit as st

from studio import pipeline, planner
from studio.config import OUTPUT, ROOT, load_config

st.set_page_config(page_title="Local Shorts Studio", page_icon="🎬", layout="wide")

# v4.5: separate sections, each with its own settings, files and YouTube channel (v4.8: stories for 18-24).
SECTION = st.sidebar.radio("Section", ["📜 History shorts", "🧸 Kids stories", "🎬 Stories 18-24"], key="studio_section")
if SECTION == "🧸 Kids stories":
    from studio.kids import ui as kids_ui
    kids_ui.render(load_config())
    st.stop()
if SECTION == "🎬 Stories 18-24":
    from studio.stories import ui as stories_ui
    stories_ui.render(load_config())
    st.stop()
st.title("🎬 Local Shorts Studio")
st.caption("Shorts v5.2 · calmer picture moves, simple story scripts, faces that look like the real people, history sound kit with rain and battle sounds, name plates, chapter and battle cards, sun-and-moon dial, YouTube stays connected across updates · cleaner screen: no icons on faces, no repeated words, year on the map · full-screen maps, evidence stamps, fact bar, living depth camera, era looks · Stories with phone chats, stamps and twist punch words · 50-60 s history stories told as one continuous film · Stories 18-24 and Kids stories sections (sidebar) with a natural storyteller voice · never runs out of topics · viral story formats with loop endings · self-repair doctor · Wikipedia fact checks · daily AI budget · story-first scripts · 20 word-triggered effects · live editing with more cuts and push-ins · edit score · graphics kept off faces · topic edit styles · transitions with sound · maps, clocks & weather effects · evidence-checked facts · one real photo per video · one-click YouTube upload · YouTube-ready checks · timed explainer graphics")

cfg = load_config()
tab_make, tab_visual, tab_living, tab_queue, tab_youtube, tab_polish, tab_setup = st.tabs([
    "1 · Prepare story & images", "2 · Visual Director", "3 · Living scenes / Render",
    "4 · Review & upload", "5 · YouTube channel", "Cinematic polish", "Setup check"])

def show_repairs(meta: dict):
    """v4.4: what the doctor found, why it happened and what it did."""
    rep = meta.get("repair_report") or {}
    rows = rep.get("repairs") or []
    left = [x for x in rep.get("left") or []]
    if not rows and not left:
        return
    with st.expander(f"Self-repair: {len(rows)} fix(es), {len(left)} item(s) left for you", expanded=bool(left)):
        for r in rows:
            st.write(f"🔧 **{r['problem']}** ({r.get('detail', '')}): {r['why']}. "
                     f"Fix: {r['fix']}. Result: **{r.get('outcome', '')}**")
        for r in left:
            st.write(("❌ " if r.get("blocking") else "⚠️ ") + f"**{r['problem']}** ({r.get('detail', '')}): {r['why']}.")
        if rep.get("ai_calls"):
            st.caption(f"Extra AI calls used by repairs: {rep['ai_calls']}")


with tab_make:
    ch = cfg["channel"]
    st.write(f"**Niche:** {ch['niche']}  ·  **Language:** {ch['language']}  ·  **Voice:** {ch['voice']}")
    st.write("Topics come from `topics.txt` first, then fresh ideas in your niche. Edit `config.toml` to change the channel.")
    try:
        _stock = planner.topic_stock(cfg)
        st.caption(f"Topics left in topics.txt: {_stock['file_left']} of {_stock['file_total']}. After that the AI "
                   f"suggests new ones, with {_stock['reserve_left']} reserve topics as a backup.")
    except Exception:
        pass
    st.caption("One click prepares exactly ONE NEW TOPIC, its script and all images. "
               "You can paint movement before narration and final rendering. No second topic on failure.")
    failed = pipeline.incomplete_preparations()
    if failed:
        st.warning(f"{len(failed)} incomplete preparation(s) can be resumed without selecting another topic.")
        retry_id = st.selectbox("Resume an interrupted topic", failed, key="resume_prepared_id")
        if st.button("↻ Resume this same topic", key="resume_prepare_button"):
            try:
                with st.spinner("Reusing existing plan and images where available..."):
                    retried = pipeline.resume_preparation(cfg, retry_id)
                st.success(f"Recovered prepared topic: {retried.get('title', retry_id)}. Continue to tab 2.")
            except Exception as exc:
                st.error(f"Could not resume this topic: {exc}")
    col_prep, col_auto = st.columns(2)
    pressed_prepare = col_prep.button("🎬 Prepare one new history story", use_container_width=True,
                                      help="Step by step: script and images now; paint motion and render in tab 3.")
    pressed_auto = col_auto.button("⚡ AUTO: make a complete video", type="primary", use_container_width=True,
                                   help="Everything automatic: topic, research, script, fact check, images, AI-marked "
                                        "motion, narration, shots, explainer graphics, captions, sound, QA, "
                                        "length repair and upload package.")
    col_auto.caption("Uses only free tiers (Gemini/Groq/Cloudflare). Without a Gemini key the AI marking and "
                     "overlay director fall back to local detectors and rules; nothing breaks.")
    if pressed_auto:
        from studio.config import secret as _secret
        if not _secret("CLOUDFLARE_API_TOKEN"):
            st.error("Cloudflare image token is missing. Put your NEW key in .env; then restart the app.")
            st.stop()
        if not any(_secret(k) for k in ("GEMINI_API_KEY", "GROQ_API_KEY")):
            st.error("No script provider is configured. Add a Gemini or Groq key in .env.")
            st.stop()
        bar = st.progress(0, text="Starting automatic video")
        status = st.status("⚡ Auto video running (about 4-10 minutes)", expanded=True)

        def _progress(pct, msg):
            bar.progress(min(100, max(0, int(pct))), text=msg)
            status.write(f"**{pct}%** · {msg}")

        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                done = pipeline.auto_make(cfg, progress=_progress)
        except Exception as exc:
            status.update(label="Auto video stopped", state="error")
            from studio.images import ImagesUsedUp
            if isinstance(exc, (planner.NoTopic, ImagesUsedUp)):
                st.error(f"Auto video stopped: {exc}.")
            else:
                st.error(f"Auto video failed: {exc}. The prepared topic is kept; resume it above or in tab 3.")
            st.code(buf.getvalue()[-6000:])
            st.stop()
        ok = done.get("qa", {}).get("passed")
        status.update(label="Auto video finished" + (" and passed QA" if ok else " with QA issues"),
                      state="complete" if ok else "error", expanded=False)
        c1, c2 = st.columns([1, 1.2])
        c1.video(done["video"])
        with c2:
            st.subheader(done.get("title", ""))
            for c in done.get("qa", {}).get("checks", []):
                st.write(("✅ " if c["ok"] else ("❌ " if c["blocking"] else "⚠️ ")) + f"**{c['check']}**: {c['detail']}")
            show_repairs(done)
            a = done.get("auto", {})
            st.caption(f"AI-marked scenes: {a.get('ai_vision_scenes', 0)} · living-motion scenes: "
                       f"{a.get('ai_motion_scenes', 0) + a.get('local_motion_scenes', 0)} · explainer overlays: "
                       f"{done.get('explainer', {}).get('overlays', 0)} · length repaired: {a.get('length_repaired')}")
            thumb = pipeline.OUTPUT / done["id"] / "upload" / "thumbnail.jpg"
            if thumb.exists():
                st.image(str(thumb), caption="Thumbnail frame (upload/thumbnail.jpg)", width=220)
            st.info("Watch it once, then approve in '4 · Review & upload'.")
        with st.expander("Full log"):
            st.code(buf.getvalue()[-12000:])
    if pressed_prepare:
        if not __import__("studio.config", fromlist=["secret"]).secret("CLOUDFLARE_API_TOKEN"):
            st.error("Cloudflare image token is missing. Put your NEW key in .env; then restart the app.")
            st.stop()
        if not any(__import__("studio.config", fromlist=["secret"]).secret(k) for k in ("GEMINI_API_KEY", "GROQ_API_KEY")):
            st.error("No script provider is configured. Add a replacement Gemini or Groq key in .env.")
            st.stop()
        buf = io.StringIO()
        try:
            with st.spinner("Researching, writing and preparing story images (no final render yet)..."):
                with contextlib.redirect_stdout(buf):
                    results = pipeline.prepare_interactive(cfg)
        except Exception as exc:
            st.error(f"Generation failed: {exc}")
            st.code(buf.getvalue()[-6000:])
            st.stop()
        st.code(buf.getvalue()[-6000:])
        for r in results:
            st.success(f"Story prepared: {r.get('title', r['id'])}")
            board = pipeline.OUTPUT / r["id"] / "review_storyboard.jpg"
            if board.exists():
                st.image(str(board), caption="All scenes prepared. Continue to Visual Director or Living scenes / Render.")
            st.info("NEXT: Open '3 · Living scenes / Render'. Paint and save any moving areas, "
                    "or press Skip painting & render. This will finish the SAME topic.")

with tab_visual:
    from studio.visual_director_ui import render_visual_director_tab
    render_visual_director_tab(cfg)

with tab_queue:
    items = list(reversed(pipeline.queue()))
    if not items:
        st.info("No topics prepared yet.")
    for it in items:
        with st.expander(f"{it['status'].upper()} · {it.get('title', '')} · {it['id']}",
                         expanded=it["status"] == "ready_for_review"):
            c1, c2 = st.columns([1, 1.3])
            folder = OUTPUT / it["id"]
            with c1:
                if it.get("status") == "awaiting_motion_review":
                    st.info("Images ready. Open tab 2 to paint or skip, then render this topic.")
                v = folder / "final_video.mp4"
                if v.exists():
                    st.video(str(v))
                    style = (it.get("edit_template") or {}).get("label", "")
                    shown = list(dict.fromkeys(e.get("type", "") for e in (it.get("effects") or {}).get("items", [])))
                    if style or shown:  # v4.1
                        st.caption(" · ".join(x for x in (style, ", ".join(shown)) if x))
                storyboard = folder / "review_storyboard.jpg"
                if storyboard.exists():
                    st.image(str(storyboard), caption="All generated shots — inspect for modern objects, duplicates and fantasy architecture")
            with c2:
                ready = it.get("readiness") or {}
                if ready:
                    score = int(ready.get("score", 0))
                    (st.success if score >= 85 else st.warning if score >= 65 else st.error)(
                        f"YouTube readiness: {score}/100")
                    with st.popover("Readiness checklist"):
                        for c in ready.get("checks", []):
                            st.write(("✅ " if c["ok"] else "⚠️ ") + f"**{c['check']}**: {c['detail']}")
                        for n in ready.get("notes", []):
                            st.caption(n)
                options = [t for t in it.get("title_options", []) if t]
                if options and it.get("status") in ("ready_for_review", "failed_qa"):
                    current = it.get("title", "")
                    choices = list(dict.fromkeys([current] + options)) if current else options
                    picked = st.selectbox("Title (pick the one the video pays off best)", choices,
                                          key=f"tp_{it['id']}")
                    if picked and picked != current:
                        it["title"] = picked[:100]
                        pipeline.save_meta(folder, it)
                        (folder / "upload").mkdir(exist_ok=True)
                        (folder / "upload" / "title.txt").write_text(it["title"], encoding="utf-8")
                        st.rerun()
                else:
                    st.text_input("Title", it.get("title", ""), key=f"t_{it['id']}", disabled=True)
                st.text_area("Description", it.get("description", ""), height=180, key=f"d_{it['id']}", disabled=True)
                for c in it.get("qa", {}).get("checks", []):
                    st.write(("✅ " if c["ok"] else ("❌ " if c["blocking"] else "⚠️ ")) + f"**{c['check']}**: {c['detail']}")
                show_repairs(it)
                plan_file = folder / "plan.json"
                if plan_file.exists():
                    plan = json.loads(plan_file.read_text(encoding="utf-8"))
                    with st.popover("Script, review and sources"):
                        for i, s in enumerate(plan.get("scenes", []), 1):
                            st.write(f"{i}. {s.get('narration')}")
                        st.json(plan.get("_review", {}))
                        for s in plan.get("_research", {}).get("sources", []):
                            st.markdown(f"- [{s.get('title') or s['url']}]({s['url']})")
                if it["status"] in ("ready_for_review", "failed_qa"):
                    from studio import youtube as _yt
                    yc = _yt.settings(cfg)
                    failed_qa = it["status"] == "failed_qa"
                    if failed_qa:
                        bad = [c for c in it.get("qa", {}).get("checks", []) if not c["ok"] and c["blocking"]]
                        st.warning("QA found problems (❌ above). Watch the video and fix what matters. "
                                   "You can still upload it if you are happy with it.")
                        ok_anyway = st.checkbox(f"I checked the {len(bad)} problem(s) and want to upload anyway",
                                                key=f"ov_{it['id']}")
                    else:
                        ok_anyway = True
                        st.caption("Optional before upload: review cuts and dissolves in the Cinematic polish tab. "
                                   "Your original video is backed up before applying any changes.")
                    modes = list(_yt.MODES)
                    mode = yc.get("publish_mode", "schedule") if yc.get("publish_mode") in modes else "schedule"
                    if yc.get("enabled"):
                        mode = st.selectbox("Upload", modes, index=modes.index(mode), format_func=_yt.MODES.get,
                                            key=f"m_{it['id']}")
                    b1, b2 = st.columns(2)
                    label = "✅ Approve & upload to YouTube" if yc.get("enabled") else "✅ Approve"
                    if b1.button(label, key=f"a_{it['id']}", disabled=not ok_anyway, type="primary"):
                        bar = st.progress(0, text="Uploading...")
                        try:
                            yt_id = pipeline.approve(cfg, it["id"], override_qa=failed_qa and ok_anyway, mode=mode,
                                                     progress=lambda p: bar.progress(min(p, 100), text=f"Uploading {p}%"))
                            bar.progress(100, text="Done")
                            st.success(f"Uploaded: https://youtu.be/{yt_id}" if yt_id else
                                       "Approved. Connect YouTube in tab 5 to upload from here.")
                        except Exception as e:
                            st.error(str(e))
                    if b2.button("🗑️ Reject", key=f"r_{it['id']}"):
                        it["status"] = "rejected"
                        pipeline.save_meta(folder, it)
                        st.rerun()
                    if not yc.get("enabled"):
                        st.caption("YouTube is not connected: open tab 5 · YouTube channel to upload with one click.")
                if it.get("youtube_id"):
                    when = f"public at {it['publish_at']}" if it.get("publish_at") else it.get("publish_mode", "")
                    st.markdown(f"[Open on YouTube](https://youtu.be/{it['youtube_id']}) · {when}")
                    if it.get("qa_override"):
                        st.caption("Uploaded with a QA override.")
                    if "comment" in (it.get("upload_pending") or []) and st.button(
                            "💬 Post the question comment now", key=f"pc_{it['id']}",
                            help="Use this once the video is public. Then pin it in the YouTube app."):
                        try:
                            pipeline.post_pending_comment(cfg, it["id"])
                            st.success("Comment posted. Pin it in the YouTube app (⋮ > Pin).")
                        except Exception as e:
                            st.error(str(e)[:300])

with tab_living:
    from studio.living_ui import render_living_tab
    render_living_tab(cfg)

with tab_youtube:
    from studio.youtube_ui import render_youtube_tab
    render_youtube_tab(cfg)

with tab_polish:
    from studio.continuity_ui import render_cinematic_tab
    render_cinematic_tab(cfg)

with tab_setup:
    from studio import quota as _quota
    _b = _quota.budget(cfg)
    st.subheader("Free AI budget today")
    st.caption(f"About {_b['videos_left']} more full-quality video(s) fit in today's free Gemini limits. "
               f"Limits reset at {_b['resets']}. When Gemini is used up, Groq, Cloudflare and Wikipedia take over.")
    st.dataframe([{"Model": r["model"], "Used": r["used"], "Daily limit": r["daily_limit"],
                   "Left": r["left"], "Out for today": "yes" if r["out_for_today"] else ""} for r in _b["rows"]],
                 hide_index=True, width="stretch")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pipeline.check(cfg)
    st.code(buf.getvalue())
    st.write("Config file in use:", str(ROOT / ("config.toml" if (ROOT / "config.toml").exists() else "config.example.toml")))
