"""The Kids section of the dashboard. Completely separate from the history section's tabs and files."""
from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

import streamlit as st

from . import art, assets, channel, pipeline, topics, writer
from . import config as kc


def _story_folders_unfinished() -> list[Path]:
    return [f for f in sorted(kc.OUTPUT.glob("*"), reverse=True)
            if (f / "story.json").exists() and not (f / "meta.json").exists()]


def _run(base_cfg: dict, **kw):
    box = st.empty()
    lines: list[str] = []

    def log(msg):
        lines.append(str(msg))
        box.code("\n".join(lines[-18:]), language=None)

    with st.spinner("Making the kids video: story, pictures, voices, animation..."):
        try:
            res = pipeline.make(base_cfg, log=log, **kw)
            st.success(f"Ready: **{res['title']}** · {res['qa']['duration']} s. Watch it in tab 2.")
            st.video(res["video"])
        except Exception as exc:  # noqa: BLE001
            from .. import images
            if isinstance(exc, images.ImagesUsedUp):
                st.error(str(exc))
            else:
                st.error(f"The kids video stopped: {str(exc)[:600]}")
                st.caption("Anything already finished is kept. Use **Resume** below to carry on from there.")


def tab_make(base_cfg: dict, cfg: dict):
    ch = cfg["channel"]
    stock = topics.stock(cfg)
    st.write(f"**Audience:** ages 3 to 12 · **Age band now:** {ch.get('age_band')} · **Formats:** "
             f"{', '.join(ch.get('formats', []))}")
    st.caption(f"Ideas left: {stock['file']} in kids/topics.txt, {stock['bank']} in the story bank, then fresh AI "
               f"ideas. Characters you already have: {len(art.library())} (reused for free).")
    c1, c2 = st.columns([2, 1])
    own = c1.text_input("Your own story idea (optional, Hindi or English)",
                        placeholder="e.g. नन्हा हाथी और खोई हुई मम्मी")
    fmt = c2.selectbox("Format", ["(pick for me)"] + list(topics.FORMATS),
                       format_func=lambda f: f if f.startswith("(") else f"{f}: {topics.FORMATS[f][:38]}")
    band = st.radio("Age band for this video", ["3-5", "4-8", "7-12"], horizontal=True,
                    index=["3-5", "4-8", "7-12"].index(ch.get("age_band", "4-8")),
                    help="3-5: very simple words and repetition · 4-8: the default · 7-12: riddles and clever twists")
    mock = st.toggle("Practice run (no AI or picture credits, offline test pictures)", value=False)
    st.caption("A new video draws about 5-7 pictures (about 900 of Cloudflare's 10,000 free daily credits). "
               "Stories with characters you already have only draw the backgrounds (about 470).")
    if st.button("✨ Make a kids video", type="primary"):
        idea = None
        if own.strip():
            idea = {"topic": own.strip(), "format": fmt if not fmt.startswith("(") else "fable",
                    "source": "your idea", "note": ""}
        base = json.loads(json.dumps(base_cfg))
        base.setdefault("_kids_overrides", {})["age_band"] = band
        if not fmt.startswith("("):
            base["_kids_overrides"]["format"] = fmt
        _run(base, idea=idea, mock=mock)
    unfinished = _story_folders_unfinished()
    if unfinished:
        st.subheader("Unfinished stories")
        for f in unfinished[:5]:
            story = json.loads((f / "story.json").read_text(encoding="utf-8"))
            a, b = st.columns([3, 1])
            a.write(f"**{story.get('title')}** · {f.name}")
            if b.button("▶ Resume", key=f"resume_{f.name}"):
                _run(base_cfg, folder=f)


def _qa_table(meta: dict):
    for c in meta.get("qa", {}).get("checks", []):
        icon = "✅" if c["ok"] else ("❌" if c["hard"] else "⚠️")
        st.write(f"{icon} **{c['check']}**: {c['detail']}")
    jf = Path(meta.get("folder", "")) / "judge.json"
    if jf.exists():
        try:
            j = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        st.write(f"🎬 **Video judge: {j['score']}/100** ({j['verdict']})")
        for x in j.get("items", []):
            if not x["ok"]:
                st.caption(f"⚠️ {x['check']}: {x['detail']}. Fix: {x['fix']}")


def tab_review(cfg: dict):
    vids = pipeline.videos()
    if not vids:
        st.info("No kids videos yet. Make one in tab 1.")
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
                _qa_table(v)
                up = v.get("upload", {})
                title = st.text_input("Title", up.get("title", v["title"]), key=f"t_{v['folder']}", max_chars=100)
                desc = st.text_area("Description", up.get("description", ""), key=f"d_{v['folder']}", height=140)
                st.caption("Uploads are always marked **Made for kids**: no comments, notifications or personalised "
                           "ads on this video (YouTube's rule for children's content).")
                if v.get("uploaded"):
                    st.success(f"Uploaded: https://youtu.be/{v['uploaded']}")
                    continue
                if not stt.get("connected"):
                    st.warning("Connect the kids channel in tab 4 to upload from here.")
                    continue
                mode = st.radio("When", ["private", "public_now", "schedule"], horizontal=True, key=f"m_{v['folder']}",
                                format_func={"private": "Private (check it on YouTube first)",
                                             "public_now": "Public now", "schedule": "Schedule"}.get)
                when = None
                if mode == "schedule":
                    d = st.date_input("Day", dt.date.today() + dt.timedelta(days=1), key=f"day_{v['folder']}")
                    t = st.time_input("Time (your PC's clock)", dt.time(17, 30), key=f"time_{v['folder']}")
                    when = dt.datetime.combine(d, t).astimezone().astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if st.button("⬆ Upload to the kids channel", key=f"u_{v['folder']}", type="primary"):
                    meta = {**up, "title": title, "description": desc}
                    bar = st.progress(0)
                    try:
                        vid = channel.upload(Path(v["video"]), meta, kc.load(), when, mode, progress=bar.progress)
                        mp = Path(v["folder"]) / "meta.json"
                        m = json.loads(mp.read_text(encoding="utf-8"))
                        m["uploaded"] = vid
                        m["upload"] = meta
                        mp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
                        st.success(f"Uploaded: https://youtu.be/{vid}")
                    except Exception as exc:  # noqa: BLE001
                        st.error(f"Upload failed: {str(exc)[:400]}")


def tab_characters(cfg: dict):
    lib = art.library()
    st.caption("Every character is drawn once and reused, so kids meet the same friends again. Flip one if it "
               "faces the wrong way; lock one to always keep its look; forget one to draw it again next time.")
    if not lib:
        st.info("No characters yet. They appear here after the first kids video.")
    cols = st.columns(4)
    for i, c in enumerate(lib):
        d = art.cast_dir(c["id"])
        with cols[i % 4]:
            st.image(str(d / "sprite.png"), caption=f"{c.get('name')} ({c['id']})", use_container_width=True)
            st.caption(c.get("look", "")[:120])
            flip = st.toggle("Flip direction", value=bool(c.get("flip")), key=f"flip_{c['id']}")
            lock = st.toggle("Lock look", value=bool(c.get("locked")), key=f"lock_{c['id']}")
            if flip != bool(c.get("flip")) or lock != bool(c.get("locked")):
                c.update({"flip": flip, "locked": lock})
                (d / "meta.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
                st.rerun()
            if st.button("Forget", key=f"forget_{c['id']}"):
                shutil.rmtree(d, ignore_errors=True)
                st.rerun()
    with st.expander(f"The {len(assets.CATALOG)} cartoon effects"):
        by = {}
        for a in assets.CATALOG.values():
            by.setdefault(a.kind, []).append(a)
        for kind, items in by.items():
            st.write(f"**{kind.title()} ({len(items)})**: " + ", ".join(f"{a.label}" for a in items))


def tab_setup(cfg: dict):
    st.subheader("Kids YouTube channel")
    stt = channel.status()
    if not stt.get("libraries", True):
        st.error(stt.get("problem"))
    elif stt.get("connected") and stt.get("channel"):
        st.success(f"Connected to **{stt['channel']['title']}** (kids channel)")
    elif stt.get("connected"):
        st.success("Kids channel connected (uploads work).")
    else:
        st.info("Not connected. This uses the same client_secret.json as the history channel. When Google opens, "
                "pick the kids channel's account or brand channel, not the history one.")
    a, b = st.columns(2)
    from .. import youtube
    if a.button("🔗 Connect the kids channel", disabled=not youtube.CLIENT.exists()):
        with st.spinner("Waiting for you to allow access in the browser tab..."):
            try:
                info = channel.connect()
                st.success(f"Connected{(' to ' + info['title']) if info else ''}.")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not connect: {str(exc)[:300]}")
    if stt.get("connected") and b.button("Disconnect the kids channel"):
        channel.disconnect()
        st.rerun()
    st.subheader("How the Kids section is kept separate")
    st.markdown(
        "- Its own settings: **kids.example.toml** (copy it to **kids/config.toml** to change anything)\n"
        "- Its own ideas list **kids/topics.txt**, history, videos (**kids/output**) and characters (**kids/cast**)\n"
        "- Its own YouTube connection (above); history uploads are untouched\n"
        "- It shares only the API keys in **.env** (Gemini, Groq, Cloudflare) and the daily AI budget counter, "
        "so both sections see the same remaining credits")
    st.subheader("Cloudflare pictures")
    st.markdown(
        "The Kids section uses the same Cloudflare account. A second free account to get more free credits is "
        "not allowed by Cloudflare's terms (using extra accounts to get around usage limits can get both "
        "accounts closed), so the studio does not switch accounts. Instead it saves credits: characters are "
        "drawn once and reused, pictures are smaller, and a video needs about 900 credits (about 470 with known "
        "characters). If you need more: Cloudflare's paid Workers plan (about $0.011 per 1,000 credits over the "
        "free 10,000 a day) or ComfyUI on your own graphics card (set images order in config.toml).")
    with st.expander("Settings in use"):
        st.json({k: cfg[k] for k in ("channel", "story", "art", "render", "youtube") if k in cfg})
    st.caption(f"Writer rules: {len(writer.BEATS)}-beat stories · {len(writer.ACTIONS)} character actions · "
               f"{len(writer.INTERACTIONS)} kinds of questions for the child · {len(assets.CATALOG)} effects")


def render(base_cfg: dict):
    st.title("🧸 Kids Stories Studio")
    st.caption("v4.6 · simple Hindi stories for ages 3-12 · animated cartoon characters · questions kids answer · "
               "59 cartoon effects · a video judge · its own channel, settings and files (the history section is not touched)")
    cfg = kc.load(base_cfg)
    t1, t2, t3, t4 = st.tabs(["1 · Make a story", "2 · Review & upload", "3 · Characters & effects",
                              "4 · Kids channel & setup"])
    with t1:
        tab_make(base_cfg, cfg)
    with t2:
        tab_review(cfg)
    with t3:
        tab_characters(cfg)
    with t4:
        tab_setup(cfg)
