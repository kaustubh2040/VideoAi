"""Upload through the official YouTube Data API v3 (OAuth, your own Google Cloud project).

Setup once: create an OAuth client (Desktop app) in Google Cloud Console with the YouTube Data API v3
enabled, save it as client_secret.json in the project folder, then run: python -m studio.pipeline auth
"""
from pathlib import Path

from .config import ROOT

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN = ROOT / "data" / "youtube_token.json"
CLIENT = ROOT / "client_secret.json"


def _credentials(interactive=False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("YouTube not authorised. Run: python -m studio.pipeline auth")
        from google_auth_oauthlib.flow import InstalledAppFlow
        if not CLIENT.exists():
            raise RuntimeError("client_secret.json not found in the project folder (see README)")
        creds = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0)
    TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return creds


def authorise():
    _credentials(interactive=True)
    print("YouTube authorised. Token saved to data/youtube_token.json (keep it private).")


def upload(video: Path, meta: dict, cfg: dict, publish_at: str | None = None) -> str:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yc = cfg["youtube"]
    yt = build("youtube", "v3", credentials=_credentials())
    status = {"privacyStatus": yc.get("privacy", "private"),
              "selfDeclaredMadeForKids": bool(yc.get("made_for_kids", False)),
              "containsSyntheticMedia": bool(yc.get("contains_synthetic_media", True))}
    if publish_at:
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at
    body = {"snippet": {"title": meta["title"][:100], "description": meta["description"][:4900],
                        "tags": meta.get("tags", [])[:15], "categoryId": str(yc.get("category_id", "27")),
                        "defaultLanguage": meta.get("language_code", "hi"),
                        "defaultAudioLanguage": meta.get("language_code", "hi")},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True, chunksize=8 << 20))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]
