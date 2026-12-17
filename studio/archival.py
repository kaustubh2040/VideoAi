"""v4.0 Real photo: one free, licensed photograph or historical painting per video, from Wikimedia Commons.

Why: most AI history Shorts are 100% generated pictures. One real photo of the temple, fort, coin, inscription
or painting the story is about is proof, adds value, and is the clearest signal that the video is not
mass-produced (YouTube's "inauthentic content" policy). It costs no model call and no quota.

Only public-domain, CC0 and CC BY images are used (no share-alike, no non-commercial, no no-derivatives), so a
monetised video stays within the licence. The credit (title, author, licence, link) goes on the picture and into
the description, which is what CC BY asks for.
"""
from __future__ import annotations

import html
import io
import re
from pathlib import Path

import requests

API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "LocalShortsStudio/4.0 (personal video tool; https://github.com/)"}
STOP = {"the", "of", "and", "in", "at", "a", "an", "on", "to", "with", "from", "india", "indian", "old", "ancient"}


def license_ok(short: str) -> bool:
    """Public domain, CC0 or CC BY (any version). Never SA, NC or ND."""
    s = (short or "").strip().lower().replace("-", " ")
    if not s:
        return False
    if any(x in s.split() or x in s for x in (" sa", "nc", "nd", "share alike", "sharealike", "gfdl", "fair use")):
        return False
    return s.startswith(("public domain", "pd", "cc0", "cc by", "cc zero", "no restrictions"))


def _strip(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", str(text).lower()) if len(w) > 2 and w not in STOP]


def search(query: str, limit: int = 12, timeout: int = 30) -> list[dict]:
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
              "gsrsearch": f"filetype:bitmap {query}", "gsrlimit": limit, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600}
    r = requests.get(API, params=params, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        out.append({"title": p.get("title", "").removeprefix("File:"),
                    "url": info.get("thumburl") or info.get("url"),
                    "page": info.get("descriptionurl", ""),
                    "width": info.get("width") or 0, "height": info.get("height") or 0,
                    "mime": info.get("mime", ""),
                    "license": _strip((meta.get("LicenseShortName") or {}).get("value", "")),
                    "author": _strip((meta.get("Artist") or {}).get("value", ""))[:80] or "unknown",
                    "description": _strip((meta.get("ImageDescription") or {}).get("value", ""))[:300],
                    "date": _strip((meta.get("DateTimeOriginal") or {}).get("value", ""))[:60]})
    return out


def item_years(r: dict) -> list[int]:
    """Years named in a file's title, date, author or description (e.g. "fl. 1394")."""
    text = " ".join(str(r.get(k, "")) for k in ("title", "date", "author", "description"))
    return [int(y) for y in re.findall(r"(?<!\d)(1[0-9]{3}|[5-9][0-9]{2}|20[0-2][0-9])(?!\d)", text)]


def too_old(r: dict, story_year: int | None, slack: int = 120) -> bool:
    """v4.2: a document made long BEFORE the story is not evidence for it (the uploaded video showed a
    1394 manuscript as a Mughal-era report). A modern photo of an old monument is fine."""
    if not story_year:
        return False
    ys = item_years(r)
    return bool(ys) and max(ys) < story_year - slack


def pick(results: list[dict], query: str, used: set | None = None, story_year: int | None = None) -> dict | None:
    """The first result that is licensed for a monetised video, big enough and actually about the query."""
    used = used or set()
    want = _words(query)
    need = 1 if len(want) <= 2 else 2
    for r in results:
        if r["title"] in used or not license_ok(r["license"]):
            continue
        if r["mime"] not in ("image/jpeg", "image/png") or min(r["width"], r["height"]) < 700:
            continue
        if too_old(r, story_year):
            continue
        have = set(_words(r["title"] + " " + r["description"]))
        if sum(w in have for w in want) >= need:
            return r
    return None


def _font(size: int):
    from PIL import ImageFont
    for name in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def credit_line(item: dict) -> str:
    return f"{item['title']} by {item['author']}, {item['license']}, via Wikimedia Commons"


def compose(data: bytes, out: Path, w: int, h: int, item: dict) -> Path:
    """9:16 frame: the whole photo, sharp, over a blurred and darkened copy of itself, with a 'REAL PHOTO' tag
    and the licence credit on the picture."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    src = Image.open(io.BytesIO(data)).convert("RGB")
    bg = src.copy()
    scale = max(w / bg.width, h / bg.height)
    bg = bg.resize((max(w, round(bg.width * scale)), max(h, round(bg.height * scale))))
    left, top = (bg.width - w) // 2, (bg.height - h) // 2
    bg = bg.crop((left, top, left + w, top + h)).filter(ImageFilter.GaussianBlur(28))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)
    fg = src.copy()
    # v4.2: keep everything inside the centre 80 %, so the camera's slow push never cuts the tag
    # or the credit, and below the source tag at the top of the screen
    fit = min(w * 0.80 / fg.width, h * 0.52 / fg.height)
    fg = fg.resize((max(1, round(fg.width * fit)), max(1, round(fg.height * fit))))
    x, y = (w - fg.width) // 2, round(h * 0.42 - fg.height / 2)
    y = max(round(h * 0.22), y)
    # v5.0: the photo sits like a printed piece of evidence: a white border, a slight tilt, a soft shadow
    bd = max(4, round(w * 0.018))
    card = Image.new("RGBA", (fg.width + 2 * bd, fg.height + 2 * bd), (246, 241, 228, 255))
    card.paste(fg, (bd, bd))
    tilt = card.rotate(-2.2, resample=Image.BICUBIC, expand=True)
    shadow = Image.new("RGBA", tilt.size, (0, 0, 0, 0))
    shadow.putalpha(tilt.getchannel("A").point(lambda v: 150 if v else 0))
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(4, round(w * 0.016))))
    ox, oy = x - (tilt.width - fg.width) // 2, y - (tilt.height - fg.height) // 2
    off = max(3, round(w * 0.012))
    bg = bg.convert("RGBA")
    bg.alpha_composite(shadow, (max(0, ox + off), max(0, oy + off)))
    bg.alpha_composite(tilt, (max(0, ox), max(0, oy)))
    bg = bg.convert("RGB")
    d = ImageDraw.Draw(bg)
    tag, f_tag = "REAL PHOTO", _font(round(w * 0.045))
    tw = d.textlength(tag, font=f_tag)
    pad = round(w * 0.02)
    ty = y - round(w * 0.075)
    tx = round((w - tw - 2 * pad) / 2)
    d.rounded_rectangle((tx, ty, tx + tw + 2 * pad, ty + round(w * 0.06)), radius=pad, fill=(255, 200, 48))
    d.text((tx + pad, ty + round(w * 0.006)), tag, font=f_tag, fill=(20, 12, 8))
    f_cr = _font(max(12, round(w * 0.024)))
    author, tail = str(item.get("author", ""))[:60], f" · {item['license']} · Wikimedia Commons"
    credit = author + tail
    while d.textlength(credit, font=f_cr) > w * 0.78 and len(author) > 4:
        author = author[:-2].rstrip()  # shorten the name, never the licence
        credit = author + "…" + tail
    cw = d.textlength(credit, font=f_cr)
    d.text((round((w - cw) / 2), y + fg.height + bd + (tilt.height - card.height) // 2 + round(w * 0.02)), credit, font=f_cr, fill=(235, 235, 235))
    out.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out, "PNG")
    return out


def find_image(query: str, out: Path, w: int, h: int, used: set | None = None, log=print,
               story_year: int | None = None) -> dict | None:
    """Search, pick, download and compose. Returns credit info, or None (the scene falls back to an AI image)."""
    if not query or not query.strip():
        return None
    try:
        item = pick(search(query), query, used, story_year=story_year)
        if not item or not item.get("url"):
            log(f"  real photo: nothing free to use for '{query}'")
            return None
        r = requests.get(item["url"], headers=HEADERS, timeout=60)
        r.raise_for_status()
        compose(r.content, out, w, h, item)
    except Exception as exc:  # a real photo is a bonus: never stop a video
        log(f"  ! real photo skipped: {str(exc)[:140]}")
        return None
    if used is not None:
        used.add(item["title"])
    return {**item, "path": out, "credit": credit_line(item)}
