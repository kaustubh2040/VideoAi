"""v4.0 dashboard tab: connect your YouTube channel and choose how videos are uploaded."""
from __future__ import annotations

import streamlit as st

from . import youtube

GUIDE = """
**One-time setup (about 10 minutes, free).** Only you can do these steps, in your own Google account.

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create a project (any name, e.g. *Shorts Studio*).
2. **APIs & Services → Library →** search **YouTube Data API v3 → Enable**.
3. **Google Auth Platform → Branding**: app name, your email (support + developer contact) → Save.
4. **Audience**: User type **External**. Under *Test users* add the Google account that owns your channel.
5. **Clients → Create client → Application type: Desktop app** → Create → **Download JSON**.
6. Upload that JSON file below, then click **Connect my channel** and allow access in the browser tab that opens.

Google shows *"Google hasn't verified this app"* because the app is yours and private: click **Continue**.
While the app is in **Testing**, Google ends the connection every 7 days; the studio tells you and you click
Connect again. To stop that, set **Audience → Publish app** (it may ask for a privacy-policy link; not needed
for personal use if the button is available). Full guide: `docs/YOUTUBE_SETUP.md`.
"""


def render_youtube_tab(cfg: dict) -> None:
    with st.expander("Monetization: channel About text (v4.4)"):
        from . import viral
        st.caption("YouTube reviews the whole channel for monetization. A clear About section that says how videos "
                   "are researched and that pictures are AI reconstructions helps. Paste this in YouTube Studio > "
                   "Customization > Basic info, and edit it to your own words.")
        st.code(viral.ABOUT_TEXT, language=None)
    st.subheader("Connect your YouTube channel")
    stt = youtube.status()
    yc = youtube.settings(cfg)

    if not stt["libraries"]:
        st.error(stt["problem"])
        return

    c1, c2 = st.columns([1.2, 1])
    with c1:
        if stt["connected"] and stt.get("channel"):
            ch = stt["channel"]
            st.success(f"Connected to **{ch['title']}** · {ch['subscribers']} subscribers · {ch['videos']} videos")
            st.markdown(f"[Open the channel]({ch['url']})")
        elif stt["connected"]:
            st.success("Connected (uploads work).")
            st.info("Click **Connect my channel** once more to also allow playlists, the question comment "
                    "and showing your channel name here.")
        elif stt["problem"]:
            st.warning(stt["problem"])
        else:
            st.info("Not connected yet.")

        if not stt["client_secret"]:
            st.markdown(GUIDE)
        up = st.file_uploader("OAuth client file (client_secret.json, type Desktop app)", type=["json"],
                              key="yt_client_secret")
        if up is not None:
            try:
                youtube.save_client_secret(up.getvalue())
                st.success("Saved client_secret.json. Now click Connect my channel.")
            except ValueError as exc:
                st.error(str(exc))

        b1, b2 = st.columns(2)
        if b1.button("🔗 Connect my channel", type="primary", disabled=not youtube.CLIENT.exists(),
                     help="Opens Google in your browser. Pick the account and channel, then allow access."):
            with st.spinner("Waiting for you to allow access in the browser tab (up to 5 minutes)..."):
                try:
                    info = youtube.authorise()
                    st.success(f"Connected{(' to ' + info['title']) if info else ''}. Uploads are on.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not connect: {str(exc)[:300]}")
        if stt["connected"] and b2.button("Disconnect", help="Removes the connection from this PC"):
            youtube.disconnect()
            st.rerun()

    with c2:
        st.markdown("**How each video is uploaded**")
        with st.form("yt_settings"):
            modes = list(youtube.MODES)
            mode = st.radio("When it goes public", modes, index=modes.index(yc.get("publish_mode", "schedule"))
                            if yc.get("publish_mode") in modes else 0, format_func=youtube.MODES.get)
            times = ", ".join(cfg.get("schedule", {}).get("publish_times", []))
            st.caption(f"Your publish times: {times} (config.toml → [schedule]). Post when your viewers are "
                       "online; YouTube Studio → Analytics → Audience shows when that is.")
            playlist = st.text_input("Series playlist (videos are added to it; empty = none)",
                                     yc.get("playlist_title", ""),
                                     help="One playlist per series helps viewers binge and helps suggestions.")
            comment = st.checkbox("Post the video's question as the first comment", bool(yc.get("post_question_comment", True)),
                                  help="YouTube's API cannot pin comments: pin it in the app (⋮ > Pin).")
            english = st.checkbox("Add an English title and description (localisation)",
                                  bool(yc.get("english_localization", True)),
                                  help="Viewers with English YouTube see the English title; Hindi stays the default.")
            notify = st.checkbox("Notify subscribers", bool(yc.get("notify_subscribers", True)))
            cats = list(youtube.CATEGORIES)
            cat = st.selectbox("Category", cats, index=cats.index(str(yc.get("category_id", "27")))
                               if str(yc.get("category_id", "27")) in cats else 0, format_func=youtube.CATEGORIES.get)
            st.caption("Always on: 'Altered or synthetic content' = Yes (realistic AI pictures must be disclosed), "
                       "'Made for kids' = No, Hindi as the video and audio language.")
            if st.form_submit_button("Save upload settings"):
                youtube.save_settings({"publish_mode": mode, "playlist_title": playlist.strip(),
                                       "post_question_comment": comment, "english_localization": english,
                                       "notify_subscribers": notify, "category_id": cat})
                st.success("Saved.")
        st.caption("Quota: YouTube gives every project 100 uploads a day plus 10,000 units for everything else; "
                   "one video with playlist and comment uses about 150 units.")
