"""Free licensed stock footage from Pexels (free API key; credit kept in the report)."""
from pathlib import Path

import requests

from .config import secret


def find_clip(query: str, folder: Path, min_seconds: float, used: set) -> dict | None:
    key = secret("PEXELS_API_KEY")
    if not key or not query:
        return None
    try:
        r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key},
                         params={"query": query, "orientation": "portrait", "per_page": 10, "size": "medium"},
                         timeout=40)
        r.raise_for_status()
    except Exception:
        return None
    for item in r.json().get("videos", []):
        if item["id"] in used or item.get("duration", 0) < min_seconds:
            continue
        files = [f for f in item.get("video_files", []) if f.get("file_type") == "video/mp4"
                 and (f.get("height") or 0) >= 1280 and (f.get("height") or 0) > (f.get("width") or 0)]
        if not files:
            continue
        best = min(files, key=lambda f: abs((f.get("height") or 0) - 1920))
        path = folder / f"pexels_{item['id']}.mp4"
        with requests.get(best["link"], stream=True, timeout=120) as dl:
            dl.raise_for_status()
            with open(path, "wb") as fh:
                for chunk in dl.iter_content(1 << 20):
                    fh.write(chunk)
        used.add(item["id"])
        return {"path": path, "provider": "Pexels", "creator": item.get("user", {}).get("name", ""),
                "url": item.get("url"), "id": item["id"]}
    return None
