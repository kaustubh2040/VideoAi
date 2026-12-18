"""Upload through the official YouTube Data API v3 (OAuth with your own Google Cloud project).

v4.0: everything is set up from the dashboard (tab "YouTube channel"):
  1. put client_secret.json in place (upload it in the dashboard, or copy it into the project folder)
  2. click Connect: Google opens in your browser, you pick your channel and allow access
  3. the dashboard shows the connected channel; Approve & upload then sends each video with the settings below

Settings live in data/youtube_settings.json (written by the dashboard) on top of [youtube] in config.toml.

v5.2: the connection survives a new zip. Every time the sign-in, the settings or client_secret.json are saved,
a copy is kept in your own Windows user folder (%LOCALAPPDATA%\\LocalShortsStudio\\youtube), outside the app
folder and outside git. A fresh download finds that copy and stays connected; Disconnect removes both. The
same works for the kids and the stories channels (each keeps its own sign-in).

What the upload does (uploads have their own bucket of 100 a day; the extras cost about 100-150 of the
10,000 daily units):
  - videos.insert with title, description, tags, category, Hindi as default + audio language, an English
    title/description as a localisation, "made for kids" = no, and the altered/synthetic-media disclosure on
  - publish now, or private with publishAt (your next free slot), or private only
  - adds it to your series playlist (created once, public) if you set one
  - posts your question as the first comment (YouTube's API cannot pin it: pin it in the app in 2 taps)
"""
from __future__ import annotations

import json
from pathlib import Path

from .config import DATA, ROOT

SCOPE_UPLOAD = "https://www.googleapis.com/auth/youtube.upload"
SCOPE_MANAGE = "https://www.googleapis.com/auth/youtube.force-ssl"  # playlists, comments, read your channel
SCOPES = [SCOPE_UPLOAD, SCOPE_MANAGE]
TOKEN = DATA / "youtube_token.json"
CLIENT = ROOT / "client_secret.json"
SETTINGS = DATA / "youtube_settings.json"

DEFAULTS = {
    "enabled": False,
    "require_manual_approval": True,
    "publish_mode": "schedule",          # schedule | public_now | private
    "privacy": "private",
    "category_id": "27",                 # Education
    "made_for_kids": False,
    "contains_synthetic_media": True,    # realistic AI visuals must be disclosed
    "notify_subscribers": True,
    "playlist_title": "",                # e.g. "इतिहास के अनसुने किस्से"; empty = no playlist
    "post_question_comment": True,
    "english_localization": True,
}

CATEGORIES = {"27": "Education", "22": "People & Blogs", "24": "Entertainment", "19": "Travel & Events"}
MODES = {"schedule": "Schedule at my next publish time (recommended)",
         "public_now": "Publish immediately",
         "private": "Upload as private (I publish it myself)"}


class NotConnected(RuntimeError):
    pass


# ---------------------------------------------------------------- v5.2: kept across new zips
def _kept(path: Path) -> Path | None:
    """Where the kept copy of an app file lives (user folder, never in git), or None if it is not ours."""
    try:
        rel = Path(path).resolve().relative_to(ROOT.resolve())
    except (ValueError, OSError):
        return None
    from . import user_data
    return user_data.folder("youtube") / "__".join(rel.parts)


def _keep(path: Path) -> None:
    """Copy a just-saved file to the kept place. Never raises: keeping is a bonus, not a step."""
    try:
        kept = _kept(path)
        if kept and Path(path).is_file():
            import shutil
            shutil.copy2(path, kept)
    except OSError:
        pass


def _restore(path: Path) -> bool:
    """A fresh download has no sign-in file yet: bring back the kept copy. Never overwrites a file."""
    try:
        path = Path(path)
        kept = _kept(path)
        if kept and kept.is_file() and not path.exists():
            import shutil
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(kept, path)
            return True
    except OSError:
        pass
    return False


def _sync(path: Path) -> None:
    """Bring the kept copy back if this download lacks the file; keep a copy if only the app folder has it."""
    if not _restore(path):
        kept = _kept(path)
        if kept and not kept.exists():
            _keep(path)


def _forget(path: Path) -> None:
    try:
        kept = _kept(path)
        if kept:
            kept.unlink(missing_ok=True)
    except OSError:
        pass


def restore_all() -> list[str]:
    """Bring back every kept YouTube file that this download does not have yet (history, kids, stories)."""
    from . import user_data
    out = []
    try:
        for kept in sorted(user_data.folder("youtube").glob("*.json")):
            target = ROOT.joinpath(*kept.name.split("__"))
            if _restore(target):
                out.append(kept.name.replace("__", "/"))
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- settings
def settings(cfg: dict | None = None) -> dict:
    """[youtube] from config.toml, then the dashboard's choices on top."""
    out = dict(DEFAULTS)
    out.update((cfg or {}).get("youtube", {}) or {})
    _restore(SETTINGS)
    if SETTINGS.exists():
        try:
            out.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def save_settings(values: dict) -> dict:
    current = {}
    _restore(SETTINGS)
    if SETTINGS.exists():
        try:
            current = json.loads(SETTINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            current = {}
    current.update({k: v for k, v in values.items() if k in DEFAULTS})
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(current, ensure_ascii=False, indent=1), encoding="utf-8")
    _keep(SETTINGS)
    return current


def save_client_secret(raw: bytes) -> Path:
    """Checks that the file is an OAuth client for a Desktop app before saving it."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError("That is not a JSON file. Download the OAuth client JSON from Google Cloud.") from exc
    if not isinstance(data, dict) or "installed" not in data:
        kind = next(iter(data), "unknown") if isinstance(data, dict) and data else "unknown"
        raise ValueError(f"This client is of type '{kind}'. Create an OAuth client of type 'Desktop app'.")
    if not data["installed"].get("client_id") or not data["installed"].get("client_secret"):
        raise ValueError("The file has no client_id/client_secret. Download it again from Google Cloud.")
    CLIENT.write_bytes(raw)
    _keep(CLIENT)
    return CLIENT


# ---------------------------------------------------------------- credentials
def _load_creds():
    from google.oauth2.credentials import Credentials
    _sync(TOKEN)
    if not TOKEN.exists():
        return None
    try:
        return Credentials.from_authorized_user_file(str(TOKEN))
    except (ValueError, OSError):
        return None


def granted_scopes(creds=None) -> set[str]:
    creds = creds or _load_creds()
    if not creds:
        return set()
    return set(getattr(creds, "granted_scopes", None) or creds.scopes or [])


def _credentials(interactive=False):
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    creds = None if interactive else _load_creds()
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as exc:
            TOKEN.unlink(missing_ok=True)
            _forget(TOKEN)
            raise NotConnected(
                "The YouTube connection expired. Google ends connections every 7 days while your Google Cloud "
                "app is in 'Testing'. Open the 'YouTube channel' tab and click Connect again (or publish the "
                "app, see docs/YOUTUBE_SETUP.md).") from exc
    if not creds or not creds.valid:
        if not interactive:
            raise NotConnected("YouTube is not connected. Open the 'YouTube channel' tab and click Connect.")
        from google_auth_oauthlib.flow import InstalledAppFlow
        _restore(CLIENT)
        if not CLIENT.exists():
            raise NotConnected("client_secret.json is missing. Add it in the 'YouTube channel' tab first.")
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True, timeout_seconds=300,
                                      authorization_prompt_message="Opening Google in your browser: {url}",
                                      success_message="Connected. You can close this tab and go back to the studio.")
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(creds.to_json(), encoding="utf-8")
    _keep(TOKEN)  # v5.2: so the next download is still connected
    return creds


def _service(creds=None):
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds or _credentials(), cache_discovery=False)


def authorise():
    """Opens Google in the browser, saves the connection and switches uploads on."""
    creds = _credentials(interactive=True)
    save_settings({"enabled": True})
    info = channel_info(creds)
    print("YouTube connected. Token saved to data/youtube_token.json, with a private copy in your user folder "
          "so new versions stay connected (keep both private).")
    if info:
        print(f"Channel: {info['title']} ({info['id']})")
    return info


def disconnect():
    """Forgets the connection on this PC and asks Google to revoke it."""
    creds = _load_creds()
    TOKEN.unlink(missing_ok=True)
    _forget(TOKEN)  # v5.2: a disconnect is remembered too, the kept sign-in must not come back
    save_settings({"enabled": False})
    if creds and (creds.refresh_token or creds.token):
        try:
            import requests
            requests.post("https://oauth2.googleapis.com/revoke",
                          params={"token": creds.refresh_token or creds.token}, timeout=15)
        except Exception:
            pass


def status() -> dict:
    """What the dashboard shows. Never raises and never opens a browser."""
    _sync(CLIENT)
    _sync(TOKEN)
    _sync(SETTINGS)
    out = {"client_secret": CLIENT.exists(), "connected": False, "channel": None, "problem": "",
           "can_manage": False, "libraries": True}
    try:
        import google_auth_oauthlib  # noqa: F401
        import googleapiclient  # noqa: F401
    except ImportError:
        out["libraries"] = False
        out["problem"] = "Google libraries are missing. Run START_STUDIO.bat once (it installs them)."
        return out
    if not TOKEN.exists():
        return out
    try:
        creds = _credentials()
        out["connected"] = True
        out["can_manage"] = SCOPE_MANAGE in granted_scopes(creds)
        if out["can_manage"]:
            out["channel"] = channel_info(creds)
    except Exception as exc:
        out["problem"] = str(exc)[:300]
    return out


def channel_info(creds=None) -> dict | None:
    """Your channel's name, id, subscribers and video count (1 quota unit)."""
    try:
        res = _service(creds).channels().list(part="snippet,statistics", mine=True).execute()
    except Exception:
        return None
    items = res.get("items") or []
    if not items:
        return None
    ch = items[0]
    sn, stats = ch.get("snippet", {}), ch.get("statistics", {})
    return {"id": ch.get("id"), "title": sn.get("title", ""),
            "thumbnail": ((sn.get("thumbnails") or {}).get("default") or {}).get("url", ""),
            "subscribers": stats.get("subscriberCount", "hidden"), "videos": stats.get("videoCount", "0"),
            "url": f"https://www.youtube.com/channel/{ch.get('id')}"}


# ---------------------------------------------------------------- upload
def build_body(meta: dict, cfg: dict, publish_at: str | None = None, mode: str | None = None) -> dict:
    """The exact metadata sent to YouTube. Pure function, tested."""
    yc = settings(cfg)
    mode = mode or yc.get("publish_mode", "schedule")
    lang = meta.get("language_code", "hi")
    status = {"privacyStatus": "public" if mode == "public_now" else "private",
              "selfDeclaredMadeForKids": bool(yc.get("made_for_kids", False)),
              "containsSyntheticMedia": bool(yc.get("contains_synthetic_media", True)),
              "embeddable": True, "license": "youtube"}
    if mode == "schedule" and publish_at:
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at
    tags, total = [], 0
    for t in meta.get("tags", []) or []:  # YouTube allows about 500 characters of tags in all
        t = str(t).strip().lstrip("#").replace("<", "").replace(">", "")
        if t and t not in tags and total + len(t) + 2 <= 480:
            tags.append(t)
            total += len(t) + 2
    snippet = {"title": str(meta["title"])[:100], "description": str(meta.get("description", ""))[:4900],
               "tags": tags, "categoryId": str(yc.get("category_id", "27")),
               "defaultLanguage": lang, "defaultAudioLanguage": lang}
    body = {"snippet": snippet, "status": status}
    if yc.get("english_localization", True) and meta.get("title_en") and lang != "en":
        body["localizations"] = {"en": {"title": str(meta["title_en"])[:100],
                                        "description": (str(meta.get("description_en") or "") + "\n\n"
                                                        + str(meta.get("description", ""))).strip()[:4900]}}
    return body


def upload(video: Path, meta: dict, cfg: dict, publish_at: str | None = None, mode: str | None = None,
           progress=None) -> str:
    from googleapiclient.http import MediaFileUpload
    yc = settings(cfg)
    body = build_body(meta, cfg, publish_at, mode)
    parts = "snippet,status" + (",localizations" if "localizations" in body else "")
    req = _service().videos().insert(part=parts, body=body,
                                     notifySubscribers=bool(yc.get("notify_subscribers", True)),
                                     media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True,
                                                                chunksize=8 << 20))
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st and progress:
            progress(int(st.progress() * 100))
    return resp["id"]


def ensure_playlist(title: str, description: str = "", lang: str = "hi") -> str | None:
    """Finds your playlist by title, or creates it once (public)."""
    title = (title or "").strip()
    if not title:
        return None
    yt = _service()
    token = None
    for _ in range(10):
        res = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token).execute()
        for p in res.get("items", []):
            if p.get("snippet", {}).get("title", "").strip() == title:
                return p["id"]
        token = res.get("nextPageToken")
        if not token:
            break
    res = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": title[:150], "description": description[:4900], "defaultLanguage": lang},
        "status": {"privacyStatus": "public"}}).execute()
    return res["id"]


def add_to_playlist(playlist_id: str, video_id: str) -> None:
    _service().playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()


def post_comment(video_id: str, text: str) -> str:
    res = _service().commentThreads().insert(part="snippet", body={"snippet": {
        "videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text[:9000]}}}}).execute()
    return res.get("id", "")


def after_upload(video_id: str, meta: dict, cfg: dict, log=print) -> dict:
    """Playlist and the question comment. Each step is optional and never undoes the upload."""
    yc = settings(cfg)
    done = {"playlist_id": None, "comment_id": None, "pending": []}
    wants_comment = bool(yc.get("post_question_comment", True) and meta.get("pinned_comment"))
    if SCOPE_MANAGE not in granted_scopes():
        if yc.get("playlist_title") or wants_comment:
            log("  playlist/comment skipped: click Connect once more in the YouTube tab to allow them")
            done["pending"].append("reconnect")
        return done
    if yc.get("playlist_title"):
        try:
            pid = ensure_playlist(yc["playlist_title"], lang=meta.get("language_code", "hi"))
            add_to_playlist(pid, video_id)
            done["playlist_id"] = pid
            log(f"  added to playlist '{yc['playlist_title']}'")
        except Exception as exc:
            log(f"  ! playlist step failed: {str(exc)[:160]}")
            done["pending"].append("playlist")
    if wants_comment:
        try:
            done["comment_id"] = post_comment(video_id, meta["pinned_comment"])
            log("  question comment posted (pin it in the YouTube app: ⋮ > Pin)")
        except Exception as exc:  # comments on a private/scheduled video can be refused until it is public
            log(f"  ! comment not posted yet ({str(exc)[:120]}); post it from the dashboard once the video is public")
            done["pending"].append("comment")
    return done
