"""The kids' cartoon animator: real character animation, not a picture slideshow.

Every frame is composed from the place's background and the cut-out characters:
- characters breathe when idle, bob in time with their own words when they speak, and act out the script's
  action (hop, jump with squash and stretch, walk in and out, run, shake, nod, spin, sleep, bounce, dance,
  wave, think, fly, fall and bounce back, peek in from the side, cheer)
- soft shadows under their feet that shrink when they jump
- a first appearance pops in with a bounce; characters face the one they talk to
- a gentle camera: a punch-in on the hook, a slow push toward whoever is speaking, a little shake on surprises
- circle, star and cloud wipes when the story moves to a new place
Frames are drawn with Pillow and streamed to FFmpeg; scenes are drawn in parallel.
"""
from __future__ import annotations

import math
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pickle import PicklingError
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

# no black console window flashing up for every scene on Windows
_NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}

FLOATY = ("cloud", "balloon", "kite", "moon", "bubble", "butterfly")
def floating_ids(story: dict) -> set:
    """Objects that float in the air (a cloud, a balloon, a kite)."""
    return {c["id"] for c in story.get("cast", []) if c.get("kind") == "object"
            and any(w in (c.get("look") or "").lower() for w in FLOATY)}


def is_flying(story: dict, o: dict) -> bool:
    """True when this character is drawn up in the air in this scene (overlays must follow it)."""
    return o["action"] == "fly" or (o["id"] in floating_ids(story) and o["action"] in ("idle", "nod", "think", "wave", "bounce"))


X3 = {"left": .19, "center": .5, "right": .81}  # wider spacing for three characters
FLOOR = 0.775      # feet line as a share of the frame height
X = {"left": 0.26, "center": 0.5, "right": 0.74}
HEIGHT = {"small": 0.29, "medium": 0.36, "big": 0.43}


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def back_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def layout(scene: dict, sprites: dict, W: int, H: int) -> dict:
    """Where each character stands (camera at rest): {id: (feet_x, feet_y, width, height, scale)}."""
    out = {}
    n = len(scene.get("on_stage") or [])
    for o in scene.get("on_stage") or []:
        sp = sprites.get(o["id"])
        if not sp:
            continue
        sw, sh = sp["size"]
        want_h = HEIGHT.get(sp.get("cast_size", "medium"), .36) * H
        max_w = (.3 if n >= 3 else .46 if n == 2 else .7) * W  # three friends must not hide each other
        s = min(want_h / sh, max_w / sw)
        x = (X3 if n >= 3 else X).get(o["pos"], .5) * W if n > 1 else W * .5
        out[o["id"]] = (x, FLOOR * H, sw * s, sh * s, s)
    return _no_overlap(out, W)


def _no_overlap(out: dict, W: int, gap: float = .02) -> dict:
    """v4.7: two wide characters side by side covered each other in the pond video. Characters that would
    overlap are shrunk together (same factor for everyone, so sizes stay true to each other)."""
    if len(out) < 2:
        return out
    row = sorted(out.items(), key=lambda kv: kv[1][0])
    f = 1.0
    for (_, a), (_, b) in zip(row, row[1:]):
        room = (b[0] - a[0]) - gap * W
        need = (a[2] + b[2]) * .5 * .9  # sprites have a little air around them, so 10% touching is fine
        if need > 0 and room < need:
            f = min(f, max(.55, room / need))
    if f >= 1.0:
        return out
    return {k: (x, y, w * f, h * f, s * f) for k, (x, y, w, h, s) in out.items()}


CAM_Y = 0.52      # the camera's resting height as a share of the frame height
SHOTS = {"wide": 1.0, "medium": 1.16, "close": 1.34}
BG_COVER = 1.14   # the background is drawn this much bigger than the frame, so the camera can move


def _shot_kind(sc: dict, prev: dict | None, k: int, lay: dict) -> str:
    spk = sc["speaker"] if sc["speaker"] in lay else None
    if k == 0 or sc.get("interaction") or (prev and prev["place"] != sc["place"]) or not lay:
        return "wide"  # opening, arriving somewhere new, questions: everything must be visible
    if spk and sc.get("mood") in ("sad", "surprised", "proud", "brave", "excited", "funny") and len(lay) <= 2:
        return "close"  # a character's feelings
    if spk or sc["beat"] in ("moral", "celebrate"):
        return "medium"
    return "wide" if k % 2 else "medium"


def _half_cut(lay: dict, cx: float, z: float, W: int) -> list[str]:
    """Characters that a framing would cut through at the left or right edge: more than a sliver of them is
    outside the picture, but more than a sliver is still inside (a tiny edge cut reads as natural framing)."""
    out = []
    for cid, (x, _y, w, _h, _s) in lay.items():
        l, r = (x - w * .42 - cx) * z + W / 2, (x + w * .42 - cx) * z + W / 2  # sprites have a little air at the sides
        seen = max(0.0, min(r, W) - max(l, 0.0)) / max(1.0, r - l)
        if .12 < seen < .9:
            out.append(cid)
    return out


def _frame(kind: str, lay: dict, spk: str | None, W: int) -> float:
    z = SHOTS[kind]
    focus = lay[spk][0] if spk else (sum(v[0] for v in lay.values()) / len(lay) if lay else W / 2)
    if kind == "medium" and len(lay) > 1:  # a medium shot frames the whole group, so nobody is cut in half
        focus = sum(v[0] for v in lay.values()) / len(lay)
    half = W / (2 * z)
    room = BG_COVER * W / 2 - half - 24
    return min(max(focus, W / 2 - room), W / 2 + room) if z > 1 else W / 2


def plan_shots(scenes: list[dict], sprites: dict, W: int, H: int) -> list[dict]:
    """One framing per scene, chosen from the story alone so any story gets variety (wide, medium, close),
    never the same tight shot twice in a row. Overlays use the same plan, so they stay on the characters.
    v4.8: a framing never cuts a character in half at the edge (the swan close-up cut Nilu in two): the camera
    then frames everyone, or steps back to a wider shot."""
    out: list[dict] = []
    for k, sc in enumerate(scenes):
        lay = layout(sc, sprites, W, H)
        kind = _shot_kind(sc, scenes[k - 1] if k else None, k, lay)
        if out and kind != "wide" and out[-1]["kind"] == kind:
            kind = "medium" if kind == "close" else "wide"
        spk = sc["speaker"] if sc["speaker"] in lay else None
        cx = _frame(kind, lay, spk, W)
        while kind != "wide":
            z = SHOTS[kind] * 1.07  # the camera pushes in a little during the scene
            fx = lay[spk][0] if spk else cx
            room = BG_COVER * W / 2 - W / (2 * SHOTS[kind]) - 24
            clean = lambda c: not (_half_cut(lay, c, z, W) or _half_cut(lay, c + (fx - c) * .2, z, W))  # noqa: E731
            # the nearest camera position to the ideal one where nobody is cut in half (the speaker stays in)
            options = sorted((W / 2 - room + i * (2 * room) / 40 for i in range(41)), key=lambda c: abs(c - cx))
            best = next((c for c in [cx] + options if clean(c)
                         and (not spk or abs(lay[spk][0] - c) * z <= W / 2 - 40)), None)
            if best is not None:
                cx = best
                break
            kind = "medium" if kind == "close" else "wide"
            cx = _frame(kind, lay, spk, W)
        out.append({"kind": kind, "zoom": SHOTS[kind], "cx": cx})
    return out


def to_screen(x: float, y: float, cam: dict, W: int, H: int) -> tuple[float, float]:
    """World point -> screen point for a resting camera (used to line the overlays up with the characters)."""
    z = cam.get("zoom", 1.0)
    return (x - cam.get("cx", W / 2)) * z + W / 2, (y - H * CAM_Y) * z + H / 2


# ---------------------------------------------------------------- actions
def motion(action: str, t: float, dur: float, face: int, ph: float, still: bool = False) -> dict:
    """Pose offsets at time t (seconds into the scene). dx, dy in units of the character's height."""
    m = {"dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "rot": 0.0, "alpha": 1.0, "flip": False}
    br = math.sin(2 * math.pi * (t / 2.3 + ph))
    if not still:  # living things breathe; a pot or a cloud does not
        m["sy"], m["sx"] = 1 + .012 * br, 1 - .006 * br
    if action == "hop":
        p = ((t + ph) % .62) / .62
        m["dy"] = -.09 * math.sin(math.pi * p)
        sq = .07 * (1 - abs(math.sin(math.pi * p))) ** 6
        m["sy"] -= sq
        m["sx"] += sq
    elif action in ("jump", "cheer"):
        starts = [.35] if action == "jump" else [.25, 1.15]
        for s0 in starts:
            p = (t - s0) / .75
            if -.18 < p < 0:
                k = (p + .18) / .18  # crouch before the jump
                m["sy"] -= .12 * math.sin(math.pi * k)
                m["sx"] += .08 * math.sin(math.pi * k)
            elif 0 <= p <= 1:
                m["dy"] = -.32 * math.sin(math.pi * p)
                m["sy"] += .1 * math.sin(math.pi * p) * (1 - p)
                m["sx"] -= .05 * math.sin(math.pi * p) * (1 - p)
            elif 1 < p < 1.25:
                k = (p - 1) / .25
                m["sy"] -= .14 * math.sin(math.pi * k)
                m["sx"] += .1 * math.sin(math.pi * k)
    elif action == "walk_in":
        k = ease(t / 1.3)
        m["dx"] = -face * 1.4 * (1 - k)
        if k < 1:
            m["dy"] = -.03 * abs(math.sin(t * 9))
            m["rot"] = 3 * math.sin(t * 9) * face
    elif action == "walk_out":
        k = ease((t - (dur - 1.3)) / 1.3)
        m["dx"] = face * 1.5 * k
        if k > 0:
            m["dy"] = -.03 * abs(math.sin(t * 9))
            m["rot"] = 3 * math.sin(t * 9)
    elif action == "run":
        m["dy"] = -.05 * abs(math.sin(t * 14 + ph))
        m["rot"] = -7 * face
        m["dx"] = .04 * math.sin(t * 3) * face
    elif action == "shake":
        a = max(0.0, 1 - t / 1.2)
        m["dx"] = .03 * math.sin(t * 45) * a
    elif action == "nod":
        m["rot"] = 5 * math.sin(t * 7) * (1 if (t % 1.6) < .9 else 0)
    elif action == "spin":
        p = (t - .3) / .7
        if 0 <= p <= 1:
            c = math.cos(math.pi * 2 * p)
            m["sx"] *= max(.05, abs(c))
            m["flip"] = c < 0
            m["dy"] = -.08 * math.sin(math.pi * p)
    elif action == "sleep":
        m["sy"] = 1 + .03 * math.sin(2 * math.pi * t / 3.2)
        m["rot"] = -6 * face
    elif action == "bounce":
        p = ((t + ph) % .5) / .5
        m["dy"] = -.05 * abs(math.sin(math.pi * p))
        m["sy"] += .04 * math.cos(2 * math.pi * p)
    elif action == "hide":
        k = ease((t - .3) / .5) - ease((t - (dur - .8)) / .5)
        m["dx"] = -face * 1.2 * k
        m["rot"] = -10 * face * k
    elif action == "peek":
        k = ease((t - .2) / .9)
        m["dx"] = -face * .9 * (1 - k)
        m["rot"] = 12 * face * (1 - k) + 3 * math.sin(t * 2)
    elif action == "wobble":
        m["rot"] = 8 * math.sin(t * 6) * max(.3, 1 - t / 3)
    elif action == "dance":
        p = (t + ph) / .5
        m["rot"] = 8 * math.sin(math.pi * p)
        m["dy"] = -.04 * abs(math.sin(math.pi * p))
        m["flip"] = int(p) % 4 in (2, 3)
    elif action == "wave":
        m["rot"] = 4 * math.sin(t * 5)
        m["dy"] = -.015 * abs(math.sin(t * 5))
    elif action == "think":  # head tilt plus a gentle sway, so a thinking pause never looks frozen
        m["rot"] = (5 * ease(t / .6) + 3 * math.sin(t * 2.2 + ph * 6)) * face
        m["dy"] = -.018 * abs(math.sin(t * 2.2 + ph * 6))
    elif action == "fly":
        m["dy"] = -.22 - .04 * math.sin(t * 2.2 + ph)
        m["rot"] = 3 * math.sin(t * 2.2)
    elif action == "fall":
        p = (t - .4) / .35
        if 0 <= p <= 1:
            m["rot"] = -75 * face * ease(p)
        elif 1 < p < 3.2:
            m["rot"] = -75 * face
            m["sy"] -= .05
        elif p >= 3.2:
            k = (p - 3.2) / .8
            m["rot"] = -75 * face * (1 - back_out(min(1, k)))
            m["dy"] = -.08 * math.sin(math.pi * min(1, k))
    return m


# ---------------------------------------------------------------- drawing helpers
def _paste(frame: Image.Image, img: Image.Image, x: int, y: int):
    W, H = frame.size
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + img.width), min(H, y + img.height)
    if x1 <= x0 or y1 <= y0:
        return
    frame.alpha_composite(img.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


def _shadow(w: int) -> Image.Image:
    w = max(8, w)
    im = Image.new("RGBA", (w + 40, w // 4 + 40), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([20, 20, w + 20, w // 4 + 20], fill=(20, 10, 40, 95))
    return im.filter(ImageFilter.GaussianBlur(9))


def _mask(kind: str, k: float, W: int, H: int, cx: float, cy: float) -> Image.Image:
    """Wipe mask at progress k (0 = closed, 1 = open). White = picture shows."""
    w2, h2 = W // 3, H // 3
    m = Image.new("L", (w2, h2), 0)
    d = ImageDraw.Draw(m)
    R = math.hypot(max(cx, W - cx), max(cy, H - cy)) / 3 * 1.05
    r = R * ease(k)
    x, y = cx / 3, cy / 3
    if kind == "star_wipe":
        rr = r * 1.6
        pts = [(x + (rr if i % 2 == 0 else rr * .48) * math.cos(math.radians(-90 + i * 36)),
                y + (rr if i % 2 == 0 else rr * .48) * math.sin(math.radians(-90 + i * 36))) for i in range(10)]
        d.polygon(pts, fill=255)
    elif kind == "cloud_puff":
        m = Image.new("L", (w2, h2), 255)
        d = ImageDraw.Draw(m)
        cover = 1 - ease(k)
        if cover > 0:
            for i in range(14):
                px = (i % 4 + .5) / 4 * w2 + math.sin(i * 1.7) * 30
                py = (i // 4 + .5) / 4 * h2 + math.cos(i * 2.3) * 30
                rr = cover * (w2 * .42)
                d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=0)
        return m.resize((W, H), Image.BILINEAR)
    else:
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    return m.filter(ImageFilter.GaussianBlur(1.2)).resize((W, H), Image.BILINEAR)


WIPE_COLOUR = {"iris_wipe": (43, 33, 64), "star_wipe": (155, 93, 229), "cloud_puff": (255, 255, 255)}


# ---------------------------------------------------------------- one scene
def render_scene(job: dict) -> str:
    W, H, fps = job["W"], job["H"], job["fps"]
    n = max(1, round(job["duration"] * fps))
    bg = Image.open(job["bg"]).convert("RGB")
    cover = max(W * BG_COVER / bg.width, H * BG_COVER / bg.height)
    bg = bg.resize((round(bg.width * cover), round(bg.height * cover)), Image.LANCZOS)
    actors = []
    for a in job["actors"]:
        im = Image.open(a["sprite"]).convert("RGBA")
        if a["mirror"]:
            im = ImageOps.mirror(im)
        base = im.resize((max(2, round(a["w"] * 1.2)), max(2, round(a["h"] * 1.2))), Image.LANCZOS)
        actors.append({**a, "img": base, "img_flip": ImageOps.mirror(base), "shadow": _shadow(round(a["w"] * .62))})
    part = str(job["out"]) + ".part.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", part]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, **_NO_WINDOW)
    cam = job["camera"]
    for f in range(n):
        t = f / fps
        # camera
        zb, cx0 = cam.get("zoom", 1.0), cam.get("cx", W / 2)
        if cam.get("punch"):
            zk = .16 * (1 - ease(t / .9))
        else:
            zk = cam.get("push", .055) * ease(t / max(1.0, job["duration"]))
        z = zb * (1 + zk)
        fx = cam["fx"]
        cx = cx0 + (fx - cx0) * zk * 3.0
        room = BG_COVER * W / 2 - W / (2 * z) - 16
        cx = min(max(cx, W / 2 - room), W / 2 + room)
        cy = H * CAM_Y
        if cam.get("shake") and t < .35:
            cx += 14 * math.sin(t * 70) * (1 - t / .35)
        def S(px, py):  # noqa: E306  world -> screen
            return (px - cx) * z + W / 2, (py - cy) * z + H / 2
        # background with a slow drift
        bw, bh = bg.size
        drift = 14 * math.sin(t * .35 + job["seed"])
        vx0 = (cx - W / (2 * z)) - (W / 2 - bw / 2) - drift
        vy0 = (cy - H / (2 * z)) - (H / 2 - bh / 2)
        frame = bg.transform((W, H), Image.EXTENT, (vx0, vy0, vx0 + W / z, vy0 + H / z), Image.BILINEAR).convert("RGBA")
        # characters
        for a in sorted(actors, key=lambda a: a["layer"]):
            m = motion(a["action"], t, job["duration"], a["face"], a["phase"], a.get("still", False))
            talk = 0.0
            for w in a["words"]:
                if w["start"] <= t <= w["end"]:
                    p = (t - w["start"]) / max(.05, w["end"] - w["start"])
                    talk = math.sin(math.pi * p)
                    break
            if a.get("listening") and not a.get("still"):
                m["rot"] += 1.5 * math.sin(t * 2.4)
            m["dy"] -= .025 * talk
            m["sy"] += .03 * talk
            m["sx"] -= .012 * talk
            pop = 1.0
            if a["enter_pop"]:
                pop = back_out(t / .4) if t < .4 else 1.0
                if t < .4:
                    pop = max(.01, pop)
            sx, sy = m["sx"] * pop, m["sy"] * pop
            wx = a["x"] + m["dx"] * a["h"]
            wy = a["y"] + m["dy"] * a["h"]
            # shadow on the floor
            fx_, fy_ = S(wx, a["y"])
            lift = max(0.0, -m["dy"])
            sh = a["shadow"]
            ss = z * max(.35, 1 - lift * 2.2) * pop
            if ss > .05:
                shi = sh.resize((max(2, round(sh.width * ss)), max(2, round(sh.height * ss))), Image.BILINEAR)
                _paste(frame, shi, round(fx_ - shi.width / 2), round(fy_ - shi.height / 2))
            src = a["img_flip"] if m["flip"] else a["img"]
            w_ = max(2, round(a["w"] * z * sx))
            h_ = max(2, round(a["h"] * z * sy))
            im = src.resize((w_, h_), Image.BILINEAR)
            if m["alpha"] < 1:
                im.putalpha(im.getchannel("A").point(lambda v, al=m["alpha"]: int(v * al)))
            px, py = S(wx, wy)
            if abs(m["rot"]) > .3:
                th = math.radians(m["rot"])
                im = im.rotate(m["rot"], resample=Image.BICUBIC, expand=True)
                ccx, ccy = px - h_ / 2 * math.sin(th), py - h_ / 2 * math.cos(th)
                _paste(frame, im, round(ccx - im.width / 2), round(ccy - im.height / 2))
            else:
                _paste(frame, im, round(px - w_ / 2), round(py - h_))
        # wipes between places
        tin, tout = job.get("wipe_in"), job.get("wipe_out")
        wd = .45
        k = None
        if tin and t < wd:
            k, kind = t / wd, tin
        elif tout and t > job["duration"] - wd:
            k, kind = (job["duration"] - t) / wd, tout
        if k is not None and k < 1:
            mask = _mask(kind, k, W, H, *S(cam["fx"], H * .55))
            solid = Image.new("RGBA", (W, H), WIPE_COLOUR.get(kind, (43, 33, 64)) + (255,))
            frame = Image.composite(frame, solid, mask)
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError(f"FFmpeg could not encode {job['out']}")
    os.replace(part, job["out"])  # a half-written clip never counts as finished when resuming
    return job["out"]


def build_jobs(story: dict, voice: list[dict], sprites: dict, backgrounds: dict, folder: Path, rc: dict) -> list[dict]:
    W, H, fps = int(rc.get("width", 1080)), int(rc.get("height", 1920)), int(rc.get("fps", 30))
    jobs, seen = [], set()
    from .assets import TRANSITIONS
    wipe_no = 0
    scenes = story["scenes"]
    shots = plan_shots(scenes, sprites, W, H)
    objects = {c["id"] for c in story.get("cast", []) if c.get("kind") == "object"}
    floaty = floating_ids(story)
    for k, (sc, va) in enumerate(zip(scenes, voice)):
        lay = layout(sc, sprites, W, H)
        prev_place = scenes[k - 1]["place"] if k else None
        next_place = scenes[k + 1]["place"] if k + 1 < len(scenes) else None
        prev_ids = {o["id"] for o in scenes[k - 1]["on_stage"]} if k else set()
        actors = []
        for li, o in enumerate(sc["on_stage"]):
            if o["id"] not in lay:
                continue
            x, y, w, h, s = lay[o["id"]]
            face = 1 if o["face"] == "right" else -1
            sp = sprites[o["id"]]
            words = [{"start": w_["start"], "end": w_["end"]} for w_ in va["words"] if w_.get("who") == o["id"]]
            action = o["action"]
            still = o["id"] in objects and not words
            it = sc.get("interaction") or {}
            if it.get("type") == "find" and it.get("target") == o["id"] and action in ("hide", "walk_out", "fall", "spin"):
                action = "peek"  # the child must be able to find it while the question waits
            if o["id"] in floaty and action in ("idle", "nod", "think", "wave", "bounce"):
                action = "fly"  # a cloud, a balloon or a kite floats instead of standing on the ground
            if va.get("pause") and action == "idle" and not still:
                action = "think"
            actors.append({"sprite": sp["path"], "mirror": (face < 0) != bool(sp.get("flip")), "w": w, "h": h, "x": x,
                           "y": y, "face": face, "action": action, "words": words, "layer": li,
                           "still": still, "phase": (hash(o["id"]) % 100) / 100,
                           "enter_pop": (o["id"] not in seen or (o["id"] not in prev_ids and sc["place"] == prev_place))
                           and action not in ("walk_in", "peek", "hide"),
                           "listening": sc["speaker"] not in ("narrator", o["id"])})
            seen.add(o["id"])
        spk = lay.get(sc["speaker"])
        fx = spk[0] if spk else W / 2
        wipe_in = wipe_out = None
        if k and sc["place"] != prev_place:
            wipe_in = TRANSITIONS[(wipe_no - 1) % 3]
        if next_place and next_place != sc["place"]:
            wipe_out = TRANSITIONS[wipe_no % 3]
            wipe_no += 1
        jobs.append({"W": W, "H": H, "fps": fps, "duration": va["duration"], "bg": str(backgrounds[sc["place"]]),
                     "actors": actors, "out": str(folder / f"clip_{k:02d}.mp4"), "seed": k * 1.7,
                     "camera": {"punch": k == 0, "fx": fx, "zoom": shots[k]["zoom"], "cx": shots[k]["cx"], "push": .045 if sc.get("interaction") else .06,
                                "shake": sc.get("mood") == "surprised" or any(o["action"] == "fall" for o in sc["on_stage"])},
                     "wipe_in": wipe_in, "wipe_out": wipe_out})
    return jobs


def render_all(jobs: list[dict], workers: int | None = None, log=print) -> list[str]:
    workers = workers or max(1, min(4, (os.cpu_count() or 2) - 1))
    log(f"Animating {len(jobs)} scenes ({workers} at a time)...")
    if workers == 1:
        return [render_scene(j) for j in jobs]
    try:  # "spawn" is what Windows uses anyway; testing it everywhere keeps both the same
        import multiprocessing as mp
        with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as ex:
            return list(ex.map(render_scene, jobs))
    except (BrokenProcessPool, OSError, PicklingError) as exc:
        # some PCs block extra Python processes (antivirus, frozen launchers): threads still work, just slower
        log(f"Parallel animation was not possible here ({type(exc).__name__}); animating with threads instead.")
        from concurrent.futures import ThreadPoolExecutor
        todo = [j for j in jobs if not Path(j["out"]).exists()]
        with ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(render_scene, todo))
        return [j["out"] for j in jobs]
