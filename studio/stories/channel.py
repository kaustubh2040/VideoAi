"""The young adult stories' YouTube channel: its own connection (stories/data/youtube_token.json), separate from
the history and kids channels. Uploads are never marked "made for kids" and always carry YouTube's disclosure
for realistic AI pictures."""
from __future__ import annotations

import contextlib
import threading

from .. import youtube
from . import config as sc

TOKEN = sc.DATA / "youtube_token.json"
SETTINGS = sc.DATA / "youtube_settings.json"
FORCED = {"made_for_kids": False, "contains_synthetic_media": True, "post_question_comment": False}
_lock = threading.Lock()


@contextlib.contextmanager
def stories_channel():
    with _lock:
        old = youtube.TOKEN, youtube.SETTINGS
        youtube.TOKEN, youtube.SETTINGS = TOKEN, SETTINGS
        try:
            yield
        finally:
            youtube.TOKEN, youtube.SETTINGS = old


def status() -> dict:
    with stories_channel():
        return youtube.status()


def connect():
    with stories_channel():
        info = youtube.authorise()
        youtube.save_settings(FORCED)
        return info


def disconnect():
    with stories_channel():
        youtube.disconnect()


def body(meta: dict, cfg: dict, publish_at=None, mode=None) -> dict:
    with stories_channel():
        youtube.save_settings(FORCED)
        b = youtube.build_body(meta, cfg, publish_at, mode)
    b["status"]["selfDeclaredMadeForKids"] = False
    b["status"]["containsSyntheticMedia"] = True
    return b


def upload(video, meta: dict, cfg: dict, publish_at=None, mode=None, progress=None) -> str:
    with stories_channel():
        youtube.save_settings(FORCED)
        return youtube.upload(video, meta, cfg, publish_at, mode, progress)
