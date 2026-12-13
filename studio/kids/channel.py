"""The kids' YouTube channel: its own connection, separate from the history channel.

It reuses the history channel's upload code, pointed at kids/data/youtube_token.json and
kids/data/youtube_settings.json. Every upload is marked "made for kids" (US COPPA law) and posts no comment
(YouTube switches comments off on kids videos anyway). The same client_secret.json works: when connecting,
pick the kids channel's Google account or brand channel in the browser.
"""
from __future__ import annotations

import contextlib
import threading

from .. import youtube
from . import config as kc

TOKEN = kc.DATA / "youtube_token.json"
SETTINGS = kc.DATA / "youtube_settings.json"
FORCED = {"made_for_kids": True, "post_question_comment": False}
_lock = threading.Lock()


@contextlib.contextmanager
def kids_channel():
    """Point the shared YouTube code at the kids channel for the length of a call."""
    with _lock:
        old = youtube.TOKEN, youtube.SETTINGS
        youtube.TOKEN, youtube.SETTINGS = TOKEN, SETTINGS
        try:
            yield
        finally:
            youtube.TOKEN, youtube.SETTINGS = old


def settings(cfg: dict) -> dict:
    with kids_channel():
        return {**youtube.settings(cfg), **FORCED}


def save_settings(values: dict) -> dict:
    with kids_channel():
        return youtube.save_settings({**values, **FORCED})


def status() -> dict:
    with kids_channel():
        return youtube.status()


def connect():
    with kids_channel():
        info = youtube.authorise()
        youtube.save_settings(FORCED)
        return info


def disconnect():
    with kids_channel():
        youtube.disconnect()


def body(meta: dict, cfg: dict, publish_at=None, mode=None) -> dict:
    with kids_channel():
        youtube.save_settings(FORCED)
        b = youtube.build_body(meta, cfg, publish_at, mode)
    b["status"]["selfDeclaredMadeForKids"] = True
    return b


def upload(video, meta: dict, cfg: dict, publish_at=None, mode=None, progress=None) -> str:
    with kids_channel():
        youtube.save_settings(FORCED)
        vid = youtube.upload(video, meta, cfg, publish_at, mode, progress)
        playlist = (cfg.get("youtube", {}) or {}).get("playlist_title") or youtube.settings(cfg).get("playlist_title")
        if playlist:
            try:
                pid = youtube.ensure_playlist(playlist, "बच्चों की प्यारी कहानियाँ")
                if pid:
                    youtube.add_to_playlist(pid, vid)
            except Exception:  # noqa: BLE001  playlists need the manage permission; uploads still worked
                pass
    return vid
