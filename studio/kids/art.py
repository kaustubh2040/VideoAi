"""Cartoon pictures for the Kids section: one background per place and one cut-out picture per character.

Characters are drawn once on a plain key colour, cut out (colour key + biggest shape + soft edge) and kept in
kids/cast/<id>/ so the same friend looks the same in every video and costs nothing the next time.
Backgrounds are kept by their description too. A whole video needs about 5-7 new pictures, about 900 of
Cloudflare's 10,000 free daily credits; with a known cast it is only the backgrounds (about 470).
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config as kc

KEY_GREEN, KEY_MAGENTA = (0, 220, 0), (255, 0, 255)
GREENISH = re.compile(r"green|turtle|tortoise|frog|leaf|parrot|lizard|caterpillar|crocodile|grass|lime|olive", re.I)


def _slug(s: str, n: int = 12) -> str:
    return hashlib.sha1(str(s).encode("utf-8")).hexdigest()[:n]


def key_colour(look: str) -> tuple[int, int, int]:
    """Green-screen unless the character itself is green; then magenta."""
    return KEY_MAGENTA if GREENISH.search(look or "") else KEY_GREEN


def sprite_prompt(cfg: dict, c: dict) -> str:
    key = "magenta pink (#FF00FF)" if key_colour(c["look"]) == KEY_MAGENTA else "bright green (#00DD00)"
    what = ("One single cartoon object (a prop) for a children's animation" if c.get("kind") == "object"
            else "One single cute cartoon character for a children's animation")
    body = ("The whole object, upright, centred with empty space " if c.get("kind") == "object" else
            "Full body from head to toes, standing, facing right in a three-quarter view, centred with empty space ")
    return (f"{cfg['art']['style']}. {what}: {c['look']}. "
            f"{body}"
            f"around it, on a plain flat solid {key} background. No shadow, no ground, no other objects, no text, "
            f"no frame.")


def background_prompt(cfg: dict, p: dict) -> str:
    # v4.7: "an empty stage" made the image model draw a real theatre stage (a grey slab and a dark band) in the
    # pond video; the scene now fills the whole picture like a storybook page
    return (f"{cfg['art']['style']}. Full-bleed background illustration for a children's cartoon, edge to edge: "
            f"{p['look']}. The same place continues to every edge of the picture: no stage, no platform, no floor "
            f"slab, no border, no frame, no curtains, no black or grey bands. No characters, no animals, no people, "
            f"no text and no letters. Natural open ground in the lower third where characters can stand. "
            f"Tall vertical 9:16 composition, bright cheerful daylight colours unless it is night.")


def stage_like(path: Path) -> bool:
    """True when a picture ends in a flat grey band at the bottom: the look of a theatre stage or a floor slab,
    not of a place. Such a picture is drawn again. (A dark sky at the top is fine: night scenes have one.)"""
    try:
        import numpy as np
        a = np.asarray(Image.open(path).convert("RGB").resize((96, 168)), dtype=np.float32) / 255
    except (OSError, ValueError):
        return False

    bottom = a[-22:]
    sat = bottom.max(axis=2) - bottom.min(axis=2)
    return float(bottom.std(axis=(0, 1)).mean()) < .045 and float(sat.mean()) < .10


# ---------------------------------------------------------------- cut-out
def cutout(src: Image.Image, key: tuple[int, int, int] | None = None) -> tuple[Image.Image, list[str]]:
    """Remove the flat background. Returns (RGBA picture cropped to the character, problems)."""
    import cv2
    im = np.asarray(src.convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    b = max(4, int(min(h, w) * .03))
    border = np.concatenate([im[:b].reshape(-1, 3), im[-b:].reshape(-1, 3), im[:, :b].reshape(-1, 3),
                             im[:, -b:].reshape(-1, 3)])
    bg = np.median(border, 0) if key is None else np.array(key, np.float32) * .3 + np.median(border, 0) * .7
    dist = np.sqrt(((im - bg) ** 2).sum(2))
    spread = float(np.percentile(np.sqrt(((border - bg) ** 2).sum(1)), 95))
    t0 = max(28.0, spread * 1.25)
    t1 = t0 + 55
    alpha = np.clip((dist - t0) / (t1 - t0), 0, 1)
    # Same colour family as the key (grass, a soft shadow on the green floor, a magenta glow): background too.
    # Safe because a green character always gets the magenta key, and a magenta key is never used otherwise.
    r_, g_, b_ = im[..., 0], im[..., 1], im[..., 2]
    if key is not None and key[1] > key[0]:      # green key
        family = (g_ - np.maximum(r_, b_) > 40) & (g_ > 90)
    elif key is not None:                       # magenta key
        family = (np.minimum(r_, b_) - g_ > 80) & (b_ > 150)
    else:
        family = np.zeros(alpha.shape, bool)
    alpha = np.where(family, 0.0, alpha)
    solid = (alpha > .5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(solid, 8)
    problems = []
    if n <= 1:
        return Image.new("RGBA", (8, 8)), ["no character found on the picture"]
    big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    keep = (lab == big).astype(np.uint8)
    for k in range(1, n):  # small separate parts close to the body (an ear tip, a tail) stay
        if k != big and stats[k, cv2.CC_STAT_AREA] > stats[big, cv2.CC_STAT_AREA] * .02:
            x, y, ww, hh = stats[k, :4]
            bx, by, bw, bh = stats[big, :4]
            if x < bx + bw + 30 and x + ww > bx - 30 and y < by + bh + 30 and y + hh > by - 30:
                keep[lab == k] = 1
    holes = (1 - keep).astype(np.uint8)  # fill only tiny holes (speckles); real gaps (between ears) stay open
    hn, hl, hs, _ = cv2.connectedComponentsWithStats(holes, 4)
    for k in range(1, hn):
        x, y, ww, hh, ar = hs[k]
        if ar < h * w * .002 and x > 0 and y > 0 and x + ww < w and y + hh < h:
            m = hl == k
            if float(dist[m].mean()) > t0 * .7:  # a key-coloured hole is real background
                keep[m] = 1
    keep = cv2.erode(keep, np.ones((3, 3), np.uint8), iterations=1)
    a = cv2.GaussianBlur(keep.astype(np.float32), (0, 0), 1.2) * np.where(keep > 0, 1.0, alpha)
    a = np.clip(np.maximum(a, keep * .999), 0, 1)
    edge = (a > .02) & (a < .98)
    rgb = im.copy()
    if True:  # take the key colour's tint off the soft edge
        k = np.argmax(bg)
        others = [i for i in range(3) if i != k]
        lim = rgb[..., others].max(2) if bg[k] > 150 and bg[others].max() < 120 else None
        if lim is not None:
            rgb[..., k] = np.where(edge, np.minimum(rgb[..., k], lim + 10), rgb[..., k])
    area = keep.sum() / (h * w)
    if area < .05:
        problems.append(f"character too small ({area:.0%} of the picture)")
    if area > .8:
        problems.append("background was not removed (the picture is not on a plain colour)")
    ys, xs = np.nonzero(a > .05)
    if len(xs) == 0:
        return Image.new("RGBA", (8, 8)), ["no character found on the picture"]
    if ys.min() <= 1 and ys.max() >= h - 2:
        problems.append("character is cut off at the top or bottom")
    out = np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8)
    pad = 6
    # v4.7: the bottom edge is the last row with real body in it (a few stray specks or a faint drawn shadow
    # under the feet made characters look like they float above their own shadow)
    rows = np.nonzero((a > .5).sum(axis=1) >= max(3, int(w * .004)))[0]
    bottom = int(rows.max()) + 1 if len(rows) else int(ys.max()) + 1
    x0, x1 = max(0, xs.min() - pad), min(w, xs.max() + pad + 1)
    y0, y1 = max(0, ys.min() - pad), min(h, bottom)
    return Image.fromarray(out, "RGBA").crop((x0, y0, x1, y1)), problems


# ---------------------------------------------------------------- generation with the shared image services
def _generate(cfg: dict, prompt: str, out: Path, w: int, h: int, seed: int, log=print) -> dict:
    from .. import images
    c2 = copy.deepcopy(cfg)
    c2["images"]["width"], c2["images"]["height"] = w, h
    c2["images"]["vision_check"] = False
    if "mock" in c2["images"].get("order", []):
        return {"provider": "mock"}
    return images.generate(c2, prompt, out, seen_hashes=[], log=log, seed=seed)


def cast_dir(cid: str) -> Path:
    return kc.CAST / re.sub(r"[^a-z0-9_]", "", cid.lower())


def library(include_practice: bool = False) -> list[dict]:
    """Characters already drawn. Practice-run drawings (made offline, provider "mock") are left out, so the
    writer never builds a real story around them."""
    out = []
    for m in sorted(kc.CAST.glob("*/meta.json")):
        try:
            d = json.loads(m.read_text(encoding="utf-8"))
            if (m.parent / "sprite.png").exists() and (include_practice or d.get("provider") != "mock"):
                out.append(d)
        except (OSError, ValueError):
            continue
    return out


def _similar(a: str, b: str) -> float:
    ta, tb = set(re.findall(r"[a-z]+", a.lower())), set(re.findall(r"[a-z]+", b.lower()))
    return len(ta & tb) / max(1, len(ta | tb))


def character(cfg: dict, c: dict, mock: bool = False, log=print) -> dict:
    """The cut-out picture of one character, from the library or newly drawn. Returns meta with 'sprite' path."""
    d = cast_dir(c["id"])
    meta_p = d / "meta.json"
    practice = mock or "mock" in cfg["images"].get("order", [])
    # v4.7: a practice drawing (the round no-arms figure in the pond video) is never reused in a real video;
    # the real run draws the character properly and replaces it
    usable = lambda m: practice or m.get("provider") != "mock"  # noqa: E731
    if meta_p.exists() and (d / "sprite.png").exists() and cfg.get("art", {}).get("reuse_cast", True):
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if (_similar(meta.get("look", ""), c["look"]) >= .25 or meta.get("locked")) and usable(meta):
            return {**meta, "sprite": str(d / "sprite.png"), "reused": True}
        if usable(meta):
            d = cast_dir(f"{c['id']}{_slug(c['look'], 4)}")
            meta_p = d / "meta.json"
            if meta_p.exists() and (d / "sprite.png").exists():
                m2 = json.loads(meta_p.read_text(encoding="utf-8"))
                if usable(m2):
                    return {**m2, "sprite": str(d / "sprite.png"), "reused": True}
    d.mkdir(parents=True, exist_ok=True)
    key = key_colour(c["look"])
    W, H = int(cfg["art"].get("sprite_width", 768)), int(cfg["art"].get("sprite_height", 1024))
    raw = d / "raw.png"
    seed = int(_slug(c["id"] + c["look"], 8), 16) % (2**31 - 1) or 7
    problems = []
    for attempt in range(3):
        if mock or "mock" in cfg["images"].get("order", []):
            mock_character(c, raw, W, H, key)
            info = {"provider": "mock"}
        else:
            log(f"  drawing character {c['name']} ({c['look'][:60]})")
            info = _generate(cfg, sprite_prompt(cfg, c), raw, W, H, seed + attempt * 7919, log)
        pic, problems = cutout(Image.open(raw), key)
        if not problems:
            break
        log(f"  ! character picture rejected ({'; '.join(problems)}), drawing again")
    pic.save(d / "sprite.png")
    meta = {k: c.get(k) for k in ("id", "name", "kind", "size", "voice", "look")}
    meta.update({"provider": info.get("provider"), "problems": problems, "flip": False, "locked": False})
    meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**meta, "sprite": str(d / "sprite.png"), "reused": False}


def background(cfg: dict, p: dict, mock: bool = False, log=print) -> Path:
    places = kc.CAST / "_places"
    places.mkdir(parents=True, exist_ok=True)
    out = places / f"{_slug(p['look'])}.png"
    side = out.with_suffix(".json")
    practice = mock or "mock" in cfg["images"].get("order", [])
    if out.exists():
        try:
            made_by = json.loads(side.read_text(encoding="utf-8")).get("provider") if side.exists() else None
        except (OSError, ValueError):
            made_by = None
        if practice or (made_by != "mock" and not stage_like(out)):
            return out
        log(f"  place picture is a practice drawing or looks like a stage; drawing it again: {p['look'][:60]}")
    W, H = int(cfg["art"].get("background_width", 768)), int(cfg["art"].get("background_height", 1344))
    if practice:
        mock_background(p["look"], out, W, H)
        info = {"provider": "mock"}
    else:
        log(f"  drawing place: {p['look'][:70]}")
        seed = int(_slug(p["look"], 8), 16) % (2**31 - 1)
        info = {}
        for attempt in range(2):
            info = _generate(cfg, background_prompt(cfg, p), out, W, H, seed + attempt * 7919, log) or {}
            if not stage_like(out):
                break
            log("  ! place picture looks like a stage or has a frame, drawing again")
    side.write_text(json.dumps({"look": p["look"], "provider": (info or {}).get("provider")}, ensure_ascii=False),
                    encoding="utf-8")
    return out


def credits_needed(cfg: dict, story: dict) -> dict:
    """Pictures still to draw for this story, and roughly how many Cloudflare credits they cost."""
    tiles = lambda w, h: math.ceil(w / 512) * math.ceil(h / 512)  # noqa: E731
    art = cfg.get("art", {})
    def practice(meta: Path) -> bool:  # practice drawings are drawn again in a real run
        try:
            return json.loads(meta.read_text(encoding="utf-8")).get("provider") == "mock"
        except (OSError, ValueError):
            return False

    new_c = [c for c in story.get("cast", []) if not (cast_dir(c["id"]) / "sprite.png").exists()
             or practice(cast_dir(c["id"]) / "meta.json")]
    new_p = [p for p in story.get("places", []) if not (kc.CAST / "_places" / f"{_slug(p['look'])}.png").exists()
             or practice(kc.CAST / "_places" / f"{_slug(p['look'])}.json")]
    cost = (len(new_c) * tiles(art.get("sprite_width", 768), art.get("sprite_height", 1024))
            + len(new_p) * tiles(art.get("background_width", 768), art.get("background_height", 1344))) * 26.05
    return {"characters": len(new_c), "places": len(new_p), "credits": round(cost)}


# ---------------------------------------------------------------- offline cartoon drawings (tests, mock mode)
PALETTE = {"white": (250, 250, 250), "pink": (255, 150, 190), "red": (230, 60, 70), "brown": (150, 95, 55),
           "orange": (245, 150, 50), "yellow": (250, 210, 60), "green": (90, 190, 90), "blue": (70, 140, 240),
           "grey": (160, 165, 175), "gray": (160, 165, 175), "black": (50, 50, 60), "purple": (150, 90, 220),
           "golden": (240, 190, 60)}
SPECIES = ["bunny", "rabbit", "turtle", "tortoise", "bear", "cat", "dog", "monkey", "elephant", "lion", "mouse",
           "crow", "sparrow", "bird", "owl", "fox", "deer", "girl", "boy", "child", "squirrel", "frog", "fish"]


def _first_colours(look: str) -> list[tuple]:
    found = []
    for w in re.findall(r"[a-z]+", look.lower()):
        if w in PALETTE and PALETTE[w] not in found:
            found.append(PALETTE[w])
    return found


def mock_character(c: dict, out: Path, W: int, H: int, key=KEY_GREEN):
    """A cute procedural cartoon character (so the whole studio can be tested with no internet)."""
    look = (c.get("look") or "").lower()
    people = ("mother", "father", "woman", "man", "king", "emperor", "minister", "teacher", "grandma", "grandpa")
    words = set(re.findall(r"[a-z]+", look))
    sp = next((s for s in SPECIES if s in words or s + "s" in words), None) or \
        ("child" if c.get("kind") in ("child", "adult") or any(w in look for w in people) else "bear")
    cols = _first_colours(look) or [(200, 150, 100)]
    if c.get("kind") == "object" and not any(s in words for s in SPECIES):
        return mock_object(look, cols, out, W, H, key)
    human = sp in ("girl", "boy", "child")
    if human:  # people: skin-coloured face, clothes in the first clothes colour (not a hair colour)
        clothes = [c_ for c_ in cols if c_ not in (PALETTE["black"], PALETTE["white"], PALETTE["brown"])]
        cols = clothes + [c_ for c_ in cols if c_ not in clothes] if clothes else cols
    body = cols[0] if sp not in ("turtle", "tortoise") else PALETTE["green"]
    headc = (238, 190, 150) if human else body
    acc = cols[1] if len(cols) > 1 else (230, 70, 80)
    S = 2
    im = Image.new("RGB", (W * S, H * S), key)
    d = ImageDraw.Draw(im)
    ink, ow = (45, 35, 60), 9 * S
    cx = W * S // 2

    def ell(x0, y0, x1, y1, fill, outline=ink, width=ow):
        d.ellipse([x0, y0, x1, y1], fill=fill, outline=outline, width=width)

    U = W * S / 768
    hy = int(400 * U)  # head centre
    by = int(745 * U)  # body centre
    if sp in ("turtle", "tortoise"):
        ell(cx - 250 * U, by - 150 * U, cx + 230 * U, by + 170 * U, (150, 100, 60))
        for k in range(3):
            ell(cx - 150 * U + k * 100 * U, by - 70 * U, cx - 70 * U + k * 100 * U, by + 10 * U, (120, 80, 45), width=5 * S)
        for fx in (-170, 120):
            ell(cx + fx * U, by + 120 * U, cx + (fx + 70) * U, by + 260 * U, body)
        hy = int(by - 120 * U)
        hx = cx + int(200 * U)
    else:
        hx = cx
        ell(cx - 170 * U, by - 210 * U, cx + 170 * U, by + 210 * U, body)
        ell(cx - 100 * U, by - 110 * U, cx + 100 * U, by + 150 * U, tuple(min(255, v + 45) for v in body), width=0)
        for fx in (-140, 50):
            ell(cx + fx * U, by + 160 * U, cx + (fx + 90) * U, by + 250 * U, body)
    if sp in ("bunny", "rabbit"):
        for ex in (-90, 30):
            ell(hx + ex * U, hy - 360 * U, hx + (ex + 70) * U, hy - 60 * U, body)
            ell(hx + (ex + 18) * U, hy - 320 * U, hx + (ex + 52) * U, hy - 90 * U, PALETTE["pink"], width=0)
    elif sp in ("bear", "monkey", "mouse", "lion", "elephant", "dog"):
        r = 110 if sp in ("mouse", "elephant") else 65
        for ex in (-1, 1):
            ell(hx + ex * 150 * U - r * U, hy - 150 * U - r * U, hx + ex * 150 * U + r * U, hy - 150 * U + r * U, body)
        if sp == "lion":
            for k in range(14):
                a = k * 2 * math.pi / 14
                ell(hx + math.cos(a) * 190 * U - 70 * U, hy + math.sin(a) * 190 * U - 70 * U,
                    hx + math.cos(a) * 190 * U + 70 * U, hy + math.sin(a) * 190 * U + 70 * U, PALETTE["orange"])
    elif sp in ("cat", "fox"):
        for ex in (-1, 1):
            d.polygon([(hx + ex * 70 * U, hy - 150 * U), (hx + ex * 190 * U, hy - 300 * U), (hx + ex * 200 * U, hy - 80 * U)],
                      fill=body, outline=ink, width=ow)
    hr = 200 * U if sp not in ("turtle", "tortoise") else 130 * U
    ell(hx - hr, hy - hr * .95, hx + hr, hy + hr * .95, headc)
    if sp in ("girl", "boy", "child"):
        hair = (60, 40, 30)
        d.chord([hx - hr, hy - hr, hx + hr, hy + hr * .4], 180, 360, fill=hair, outline=ink, width=ow)
        if sp == "girl":
            ell(hx - hr - 60 * U, hy - 40 * U, hx - hr + 40 * U, hy + 160 * U, hair)
            ell(hx + hr - 40 * U, hy - 40 * U, hx + hr + 60 * U, hy + 160 * U, hair)
    if sp in ("crow", "sparrow", "bird", "owl"):
        d.polygon([(hx + hr * .7, hy), (hx + hr * 1.35, hy + 30 * U), (hx + hr * .7, hy + 70 * U)], fill=(250, 170, 40),
                  outline=ink, width=ow)
    if sp == "elephant":
        d.line([(hx + 40 * U, hy + 60 * U), (hx + 120 * U, hy + 250 * U), (hx + 200 * U, hy + 280 * U)], fill=ink,
               width=int(70 * U))
        d.line([(hx + 40 * U, hy + 60 * U), (hx + 120 * U, hy + 250 * U), (hx + 200 * U, hy + 280 * U)], fill=body,
               width=int(52 * U))
    ex0 = hx + int(30 * U)  # facing right: eyes shifted right
    for k, ex in enumerate((ex0 - 75 * U, ex0 + 55 * U)):
        r = (46 if sp != "owl" else 66) * U * (1 if sp not in ("turtle", "tortoise") else .7)
        ell(ex - r, hy - 40 * U - r, ex + r, hy - 40 * U + r, (255, 255, 255), width=5 * S)
        pr = r * .55
        ell(ex - pr + r * .25, hy - 40 * U - pr + r * .1, ex + pr + r * .25, hy - 40 * U + pr + r * .1, (30, 25, 40), width=0)
        ell(ex + r * .2, hy - 40 * U - r * .35, ex + r * .5, hy - 40 * U - r * .05, (255, 255, 255), width=0)
    for ex in (ex0 - 140 * U, ex0 + 120 * U):
        ell(ex - 32 * U, hy + 50 * U, ex + 32 * U, hy + 80 * U, (255, 140, 160), width=0)
    d.arc([ex0 - 60 * U, hy + 10 * U, ex0 + 60 * U, hy + 110 * U], 20, 160, fill=ink, width=7 * S)
    if sp not in ("crow", "sparrow", "bird", "owl", "turtle", "tortoise"):
        ell(ex0 - 22 * U, hy + 15 * U, ex0 + 22 * U, hy + 45 * U, (60, 40, 50), width=0)
    if "scarf" in look:
        d.rounded_rectangle([hx - 170 * U, hy + hr * .78, hx + 170 * U, hy + hr * .78 + 70 * U], 30 * S, fill=acc,
                            outline=ink, width=ow)
    if "glasses" in look:
        for ex in (ex0 - 75 * U, ex0 + 55 * U):
            d.ellipse([ex - 60 * U, hy - 100 * U, ex + 60 * U, hy + 20 * U], outline=ink, width=7 * S)
    if words & {"hat", "cap", "crown", "turban", "hats", "caps"}:
        d.pieslice([hx - hr * .8, hy - hr * 1.5, hx + hr * .8, hy - hr * .3], 180, 360, fill=acc, outline=ink, width=ow)
    im.resize((W, H), Image.LANCZOS).save(out)


def mock_object(look: str, cols: list, out: Path, W: int, H: int, key=KEY_GREEN):
    """A simple procedural prop: a pot, a cloud, a box or a ball; a friendly face only if the look asks for one."""
    S = 2
    im = Image.new("RGB", (W * S, H * S), key)
    d = ImageDraw.Draw(im)
    ink, ow = (45, 35, 60), 9 * S
    U = W * S / 768
    cx, cy = W * S // 2, int(H * S * .62)
    col = cols[0]
    if "cloud" in look:
        col = (245, 248, 255) if "white" in look or len(cols) == 0 else col
        for dx, dy, r in ((-170, 40, 150), (0, -40, 210), (170, 40, 150), (0, 90, 160)):
            d.ellipse([cx + (dx - r) * U, cy + (dy - r) * U, cx + (dx + r) * U, cy + (dy + r) * U], fill=col,
                      outline=ink, width=ow)
        for dx, dy, r in ((-170, 40, 140), (0, -40, 200), (170, 40, 140), (0, 90, 150)):
            d.ellipse([cx + (dx - r) * U, cy + (dy - r) * U, cx + (dx + r) * U, cy + (dy + r) * U], fill=col)
    elif "pot" in look or "jar" in look or "vase" in look:
        d.ellipse([cx - 230 * U, cy - 180 * U, cx + 230 * U, cy + 260 * U], fill=col, outline=ink, width=ow)
        d.rounded_rectangle([cx - 110 * U, cy - 320 * U, cx + 110 * U, cy - 140 * U], int(30 * U), fill=col,
                            outline=ink, width=ow)
        d.ellipse([cx - 140 * U, cy - 350 * U, cx + 140 * U, cy - 290 * U], fill=tuple(max(0, v - 50) for v in col),
                  outline=ink, width=ow)
        d.arc([cx - 200 * U, cy - 60 * U, cx + 200 * U, cy + 120 * U], 20, 160, fill=tuple(max(0, v - 40) for v in col),
              width=int(14 * U))
    else:
        d.rounded_rectangle([cx - 220 * U, cy - 220 * U, cx + 220 * U, cy + 220 * U], int(60 * U), fill=col,
                            outline=ink, width=ow)
    if any(w in look for w in ("face", "smil", "eyes", "happy", "friendly")):
        for ex in (-70, 70):
            d.ellipse([cx + (ex - 34) * U, cy - 40 * U, cx + (ex + 34) * U, cy + 28 * U], fill=(30, 25, 40))
            d.ellipse([cx + (ex - 8) * U, cy - 30 * U, cx + (ex + 12) * U, cy - 10 * U], fill=(255, 255, 255))
        d.arc([cx - 60 * U, cy + 10 * U, cx + 60 * U, cy + 90 * U], 20, 160, fill=ink, width=7 * S)
    im.resize((W, H), Image.LANCZOS).save(out)


def mock_background(look: str, out: Path, W: int, H: int):
    look = " " + " ".join(re.findall(r"[a-z]+", (look or "").lower())) + " "
    rnd = random.Random(look)
    night = any(f" {w}" in look for w in ("night", "moon", "starry", "dark"))
    water = any(f" {w}" in look for w in ("underwater", "under the sea", "ocean floor", "coral"))
    if water:
        night = False
    S = 2
    im = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(im)
    top, bottom = ((20, 30, 90), (70, 70, 160)) if night else ((95, 180, 255), (200, 235, 255))
    if water:
        top, bottom = (20, 110, 190), (60, 190, 220)
    for y in range(H * S):
        t = y / (H * S)
        d.line([(0, y), (W * S, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    U = W * S / 768
    if night:
        for _ in range(60):
            x, y, r = rnd.uniform(0, W * S), rnd.uniform(0, H * S * .55), rnd.uniform(2, 5) * U
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 200))
        d.ellipse([W * S * .65, 120 * U, W * S * .65 + 150 * U, 270 * U], fill=(255, 240, 170))
    elif water:
        for _ in range(40):
            x, y, r = rnd.uniform(0, W * S), rnd.uniform(0, H * S * .65), rnd.uniform(6, 18) * U
            d.ellipse([x - r, y - r, x + r, y + r], outline=(200, 240, 255), width=int(3 * U))
    else:
        d.ellipse([W * S * .7, 90 * U, W * S * .7 + 160 * U, 250 * U], fill=(255, 220, 80))
        for _ in range(3):
            x, y = rnd.uniform(0, W * S), rnd.uniform(150, 500) * U
            for k in range(4):
                r = rnd.uniform(40, 70) * U
                d.ellipse([x + k * 60 * U - r, y - r, x + k * 60 * U + r, y + r], fill=(255, 255, 255))
    hill = (70, 160, 90) if not night else (40, 80, 70)
    if water:
        hill = (230, 110, 140)  # coral
    for k in range(3):
        y0 = H * S * (.5 + k * .06)
        d.ellipse([-W * S * .3 + k * 300 * U, y0, W * S * .9 + k * 300 * U, y0 + 700 * U],
                  fill=tuple(max(0, v - k * 15) for v in hill))
    ground = (110, 200, 90) if not night else (50, 100, 70)
    if water:
        ground = (235, 215, 160)
    if any(f" {w} " in look or f" {w}s " in look for w in ("room", "bedroom", "bathroom", "house", "home", "kitchen", "school",
                                                                            "classroom", "palace", "hall", "court")):
        d.rectangle([0, 0, W * S, H * S * .66], fill=(255, 230, 190) if not night else (90, 80, 140))
        d.rectangle([W * S * .15, H * S * .18, W * S * .5, H * S * .4], fill=top, outline=(150, 100, 60), width=12 * S)
        ground = (200, 150, 100)
    d.rectangle([0, H * S * .66, W * S, H * S], fill=ground)
    if not water and any(f" {w}" in look for w in ("river", "lake", "pond", "water", "sea ")):
        d.polygon([(0, H * S * .72), (W * S, H * S * .69), (W * S, H * S * .8), (0, H * S * .84)], fill=(70, 160, 240))
    if any(f" {w}" in look for w in ("forest", "jungle", "tree", "garden", "park", "orchard")):
        for x in (60, 240, 600, 720):
            tx = x * U
            d.rectangle([tx - 22 * U, H * S * .45, tx + 22 * U, H * S * .67], fill=(130, 85, 50))
            for k in range(3):
                r = (110 - k * 15) * U
                d.ellipse([tx - r, H * S * .4 - k * 80 * U - r, tx + r, H * S * .4 - k * 80 * U + r], fill=(60, 150, 70))
            if "apple" in look or "orchard" in look:
                for _ in range(5):
                    ax, ay = tx + rnd.uniform(-80, 80) * U, H * S * .36 + rnd.uniform(-120, 40) * U
                    d.ellipse([ax - 14 * U, ay - 14 * U, ax + 14 * U, ay + 14 * U], fill=(230, 50, 60))
    for _ in range(18):
        x, y = rnd.uniform(0, W * S), rnd.uniform(H * S * .68, H * S * .98)
        c = rnd.choice([(255, 120, 160), (255, 220, 70), (190, 120, 255), (255, 255, 255)])
        r = rnd.uniform(8, 14) * U
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    im.filter(ImageFilter.SMOOTH).resize((W, H), Image.LANCZOS).save(out)
