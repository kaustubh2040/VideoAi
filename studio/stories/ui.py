"""The young adult stories section of the dashboard (v4.8). Separate from the history and kids sections."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import streamlit as st

from . import channel, pipeline, topics
from . import config as sc


def _run(base_cfg: dict, **kw):
    box = st.empty()
    lines: list[str] = []

    def log(msg):
        lines.append(str(msg))
        box.code("\n".join(lines[-18:]), language=None)

    with st.spinner("Making the story: writing, pictures, storyteller, camera, captions..."):
        try:
            res = pipeline.make(base_cfg, log=log, **kw)
            st.success(f"Ready: **{res['title']}** · {res['qa']['duration']} s. Watch it in tab 2.")
            st.video(res["video"])
        except Exception as exc:  # noqa: BLE001
            from .. import images
            if isinstance(exc, images.ImagesUsedUp):
                st.error(str(exc))
            else:
                st.error(f"The story video stopped: {str(exc)[:600]}")
                st.caption("Anything already finished is kept. Use **Resume** below to carry on from there.")


def tab_make(base_cfg: dict, cfg: dict):
    stock = topics.stock()
    st.write("**Audience:** young men and women aged 18 to 24 · **Length:** 60 to 75 seconds · one natural "
             "storyteller · cinematic realistic pictures · no quiz")
    st.caption(f"Ideas left: {stock['file']} in stories/topics.txt, {stock['bank']} in the idea bank, then fresh AI "
               "ideas. Genres and places rotate so no two videos look alike.")
    c1, c2 = st.columns([2, 1])
    own = c1.text_input("Your own story idea (optional, Hindi or English)",
                        placeholder="e.g. लोकल ट्रेन में छूटा बैग, जिसमें किसी की पूरी ज़िंदगी थी")
    genre = c2.selectbox("Genre", ["(pick for me)"] + list(topics.GENRES),
                         format_func=lambda g: g if g.startswith("(") else f"{g}: {topics.GENRES[g][:36]}")
    mock = st.toggle("Practice run (no AI or picture credits, offline test pictures)", value=False)
    st.caption("A video draws about 10 pictures (about 1,600 of Cloudflare's 10,000 free daily credits) and uses "
               "one Gemini storyteller recording (about 10 free a day).")
    if st.button("🎬 Make a story video", type="primary"):
        idea = None
        if own.strip():
            idea = {"topic": own.strip(), "genre": genre if not genre.startswith("(") else "adventure",
                    "setting": "", "source": "your idea"}
        base = json.loads(json.dumps(base_cfg))
        if not genre.startswith("("):
            base.setdefault("_stories_overrides", {})["genre"] = genre
        _run(base, idea=idea, mock=mock)
    left = pipeline.unfinished()
    if left:
        st.subheader("Unfinished stories")
        for f in left[:5]:
            story = json.loads((f / "story.json").read_text(encoding="utf-8"))
            a, b = st.columns([3, 1])
            a.write(f"**{story.get('title')}** · {f.name}")
            if b.button("▶ Resume", key=f"sresume_{f.name}"):
                _run(base_cfg, folder=f)


def tab_review(cfg: dict):
    vids = pipeline.videos()
    if not vids:
        st.info("No story videos yet. Make one in tab 1.")
        return
    stt = channel.status()
    for v in vids[:12]:
        icon = {"ready_for_review": "🟢", "needs_attention": "🟠"}.get(v.get("status"), "⚪")
        with st.expander(f"{icon} {v['title']} · {v.get('created', '')}" + (" · uploaded" if v.get("uploaded") else ""),
                         expanded=v is vids[0]):
            a, b = st.columns([1, 1.3])
            if Path(v["video"]).exists():
                a.video(v["video"])
            with b:
                for c in v.get("qa", {}).get("checks", []):
                    st.write(f"{'✅' if c['ok'] else ('❌' if c['hard'] else '⚠️')} **{c['check']}**: {c['detail']}")
                up = v.get("upload", {})
                title = st.text_input("Title", up.get("title", v["title"]), key=f"st_{v['folder']}", max_chars=100)
                desc = st.text_area("Description", up.get("description", ""), key=f"sd_{v['folder']}", height=140)
                st.caption("Uploads are **not** marked made for kids, and YouTube's label for realistic AI pictures "
                           "is switched on.")
                if v.get("uploaded"):
                    st.success(f"Uploaded: https://youtu.be/{v['uploaded']}")
                    continue
                if not stt.get("connected"):
                    st.warning("Connect the stories channel in tab 3 to upload from here.")
                    continue
                mode = st.radio("When", ["private", "public_now", "schedule"], horizontal=True, key=f"sm_{v['folder']}",
                                format_func={"private": "Private (check it on YouTube first)",
                                             "public_now": "Public now", "schedule": "Schedule"}.get)
                when = None
                if mode == "schedule":
                    d = st.date_input("Day", dt.date.today() + dt.timedelta(days=1), key=f"sday_{v['folder']}")
                    t = st.time_input("Time (your PC's clock)", dt.time(20, 0), key=f"stime_{v['folder']}")
                    when = dt.datetime.combine(d, t).astimezone().astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if st.button("⬆ Upload to the stories channel", key=f"su_{v['folder']}", type="primary"):
                    meta = {**up, "title": title, "description": desc}
                    bar = st.progress(0)
                    try:
                        vid = channel.upload(Path(v["video"]), meta, sc.load(), when, mode, progress=bar.progress)
                        mp = Path(v["folder"]) / "meta.json"
                        m = json.loads(mp.read_text(encoding="utf-8"))
                        m["uploaded"], m["upload"] = vid, meta
                        mp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
                        st.success(f"Uploaded: https://youtu.be/{vid}")
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Upload failed: {str(exc)[:400]}")


def tab_setup(cfg: dict):
    st.subheader("Stories YouTube channel")
    stt = channel.status()
    if not stt.get("libraries", True):
        st.error(stt.get("problem"))
    elif stt.get("connected"):
        st.success("Stories channel connected" + (f": **{stt['channel']['title']}**" if stt.get("channel") else "."))
    else:
        st.info("Not connected. This uses the same client_secret.json as the history channel. When Google opens, "
                "pick the account or brand channel for these stories.")
    a, b = st.columns(2)
    from .. import youtube
    if a.button("🔗 Connect the stories channel", disabled=not youtube.CLIENT.exists()):
        with st.spinner("Waiting for you to allow access in the browser tab..."):
            try:
                info = channel.connect()
                st.success(f"Connected{(' to ' + info['title']) if info else ''}.")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not connect: {str(exc)[:300]}")
    if stt.get("connected") and b.button("Disconnect the stories channel"):
        channel.disconnect()
        st.rerun()
    st.subheader("How this section is kept separate")
    st.markdown(
        "- Its own settings: **stories.example.toml** (copy it to **stories/config.toml** to change anything, "
        "for example the storyteller voice)\n"
        "- Its own ideas list **stories/topics.txt** (one idea per line, optionally `idea | genre`), history and "
        "videos (**stories/output**)\n"
        "- Its own YouTube connection (above); history and kids uploads are untouched\n"
        "- It shares only the API keys in **.env** and the daily AI budget counter")
    with st.expander("Settings in use"):
        st.json({k: cfg[k] for k in ("channel", "story", "voice", "pictures", "render", "youtube") if k in cfg})


def render(base_cfg: dict):
    st.title("🎬 Stories for 18-24")
    st.caption("v4.8 · original, gripping Hindi stories of 60-75 seconds · one natural storyteller · cinematic "
               "pictures · adventure, mystery, survival, thriller, sci-fi, folklore, heist, emotional")
    cfg = sc.load(base_cfg)
    t1, t2, t3 = st.tabs(["1 · Make a story", "2 · Review & upload", "3 · Channel & setup"])
    with t1:
        tab_make(base_cfg, cfg)
    with t2:
        tab_review(cfg)
    with t3:
        tab_setup(cfg)
