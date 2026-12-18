"""v3.8 Shot director: cut ONE picture into 1-3 meaningful camera shots.

v3.7 held every image for its whole sentence (5+ s in the Lakshmibai video), which reads as a
slideshow. A documentary editor would cut wide -> close-up on what the sentence is about ->
detail. This module decides those cuts:

  * cut points sit on WORD BOUNDARIES (after a comma or a pause when possible), never mid-word;
  * each close-up is framed on a box found by scene_intel (subject / focus / face), not a
    random centre crop;
  * crops are never tighter than `max_zoom` so a 896x1600 source stays sharp at 1080x1920;
  * scenes with saved living-motion masks stay one shot (the mask geometry is full-frame).

Pure function, no I/O except `crop_image`.
"""
from __future__ import annotations

import re
from pathlib import Path

PAUSE = re.compile(r"[,;:!?।.…—-]$")
OPPOSITE = {"zoom_in": "zoom_out", "zoom_out": "zoom_in", "pan_left": "pan_right",
            "pan_right": "pan_left", "pan_up": "pan_down", "pan_down": "zoom_in",
            "drift_left": "drift_right", "drift_right": "drift_left"}
# v4.3: close-ups alternate between these moves so two shots in a row never move the same way
CLOSE_MOVES = ("zoom_in", "drift_left", "zoom_out", "drift_right", "pan_down")
# v4.3: shot counts by scene length (a human editor cuts every 1.5 to 3 seconds in a Short)
PARTS_AT = ((6.0, 4), (4.2, 3), (2.3, 2))
# v5.0 "fast": the reference Shorts change what is on screen every 1-2 seconds, so no framing lasts much
# more than about 2 seconds (graphics and labels add more changes on top).
PARTS_FAST = ((8.4, 6), (6.8, 5), (5.2, 4), (3.6, 3), (2.0, 2))
# v5.2 "calm" (the default): v5.0 changed the framing every 1-2 s and the picture never settled. Now a picture
# holds for its sentence (about 3-4 s with 16 pictures a minute) with one slow camera move; only a long scene
# gets a second framing (from 5.6 s) or a third (from 9 s). Graphics, maps and cards fill the calmer frames.
PARTS_CALM = ((9.0, 3), (5.6, 2))
CALM_MIN_SHOT = 2.6


def pace(cfg: dict | None) -> str:
    return str((cfg or {}).get("shots", {}).get("pace", "calm")).lower()


def min_shot_for(cfg: dict | None) -> float:
    sc = (cfg or {}).get("shots", {})
    m = float(sc.get("min_shot", 1.1))
    return max(m, CALM_MIN_SHOT) if pace(cfg) == "calm" else m


def crop_for(box: list[float], *, min_size: float = 0.52, max_size: float = 0.84, pad: float = 1.45,
             face: bool = False) -> list[float]:
    """9:16 crop (in normalised coordinates of a 9:16 frame, so width == height fraction)."""
    x0, y0, x1, y1 = box
    s = max(x1 - x0, (y1 - y0)) * pad
    s = max(min_size, min(max_size, s))
    cx = (x0 + x1) / 2
    # faces: leave head-room below for captions -> put the face in the upper third of the crop
    cy = (y0 + y1) / 2 + (s * 0.12 if face else 0.0)
    left = min(max(0.0, cx - s / 2), 1 - s)
    top = min(max(0.0, cy - s / 2), 1 - s)
    return [round(left, 4), round(top, 4), round(left + s, 4), round(top + s, 4)]


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def cut_points(words: list[dict], length: float, parts: int, min_shot: float = 1.3) -> list[float]:
    """Pick `parts-1` cut times on word starts, preferring the word after a pause."""
    if parts <= 1 or not words:
        return []
    cands = []
    for k in range(1, len(words)):
        t = float(words[k]["start"])
        if min_shot <= t <= length - min_shot:
            pause = bool(PAUSE.search(str(words[k - 1].get("text", "")))) or \
                (t - float(words[k - 1].get("end", t)) > 0.12)
            cands.append((t, pause))
    cuts = []
    for j in range(1, parts):
        ideal = length * j / parts
        options = [c for c in cands if all(abs(c[0] - x) >= min_shot for x in cuts)]
        if not options:
            break
        t, _ = min(options, key=lambda c: abs(c[0] - ideal) - (0.45 if c[1] else 0))
        cuts.append(t)
    return sorted(cuts)


def shot_count(length: float, cfg: dict | None = None) -> int:
    sc = (cfg or {}).get("shots", {})
    if str(sc.get("pace", "live")).lower() == "classic":  # v4.2 pace, kept for anyone who prefers it
        split_at = float(sc.get("split_seconds", 3.0))
        three_at = float(sc.get("three_shot_seconds", 5.4))
        return 1 if length < split_at else (3 if length >= three_at else 2)
    p = pace(cfg)
    table = PARTS_AT if p == "live" else PARTS_CALM if p == "calm" else PARTS_FAST
    for at, n in table:
        if length >= at:
            return n
    return 1


def plan_shots(length: float, words: list[dict], intel: dict | None, motion: str = "zoom_in", *,
               masked: bool = False, cfg: dict | None = None, opening: bool = False,
               sharp=None) -> list[dict]:
    """Return [{'start','dur','crop' (None = full frame),'motion','label'}] covering exactly `length`.

    v4.3: more cuts (2 shots from 2.3 s, 3 from 4.2 s, 4 from 6 s), a gentle reframe of the whole
    picture when the picture has no detail worth a close-up, and `sharp(crop) -> bool` drops a
    close-up that would land on a blurry part of the picture (bokeh, a soft background)."""
    sc = (cfg or {}).get("shots", {})
    if not sc.get("enabled", True):
        return [{"start": 0.0, "dur": length, "crop": None, "motion": motion, "label": "full"}]
    if masked:
        return masked_punches(length, words, intel, cfg)
    intel = intel or {}
    max_zoom = float(sc.get("max_zoom", 1.9))  # 1/0.52
    min_size = max(0.4, 1 / max_zoom)
    min_shot = min_shot_for(cfg)
    parts = shot_count(length, cfg)
    cuts = cut_points(words, length, parts, min_shot=min_shot)
    parts = len(cuts) + 1
    if parts == 1:
        return [{"start": 0.0, "dur": length, "crop": None, "motion": motion, "label": "full"}]
    faces = intel.get("faces", [])
    targets = []
    subj = (intel.get("subject") or {}).get("box")
    if subj:
        targets.append((crop_for(subj, min_size=min_size), (intel["subject"].get("label") or "subject")))
    for f in intel.get("focus", []):
        is_face = f.get("label", "").lower() in ("face",) or any(_iou(f["box"], fb) > .5 for fb in faces)
        targets.append((crop_for(f["box"], min_size=min_size, face=is_face, pad=1.9 if is_face else 1.5),
                        f.get("label") or "detail"))
    for fb in faces[:1]:
        targets.append((crop_for(fb, min_size=min_size, face=True, pad=2.2), "face"))
    # Discard crops that are basically the full frame or duplicate each other.
    useful = []
    for c, label in targets:
        if c[2] - c[0] > 0.86:
            continue  # basically the full frame
        if any(_iou(c, u[0]) > 0.6 for u in useful):
            continue
        if sharp is not None and not _safe_call(sharp, c):
            continue  # v4.3: a close-up on a blurry patch reads as a mistake
        useful.append((c, label))
    # v4.3: a mild reframe (78% of the frame, still sharp) keeps the edit moving when the picture
    # has no detail worth a tight close-up; it sits where the subject or the upper third is.
    if len(useful) < parts - 1:
        anchor = (intel.get("subject") or {}).get("box") or [0.3, 0.2, 0.7, 0.55]
        cx = (anchor[0] + anchor[2]) / 2
        cy = (anchor[1] + anchor[3]) / 2
        for size, label in ((0.78, "reframe"), (0.70, "medium")):
            left = min(max(0.0, cx - size / 2), 1 - size)
            top = min(max(0.0, cy - size / 2), 1 - size)
            c = [round(left, 4), round(top, 4), round(left + size, 4), round(top + size, 4)]
            if any(_iou(c, u[0]) > 0.75 for u in useful):
                continue
            if sharp is not None and not _safe_call(sharp, c):
                continue
            useful.append((c, label))
            if len(useful) >= parts - 1:
                break
    if len(useful) < parts - 1 and str(sc.get("pace", "fast")).lower() == "fast":
        # v5.0: a soft background used to leave a 5-second picture as one shot. A gentle 82% punch-in
        # stays sharp (it only enlarges 1.2x) and still reads as a new camera set-up.
        anchor = (intel.get("subject") or {}).get("box") or [0.3, 0.2, 0.7, 0.55]
        cx, cy = (anchor[0] + anchor[2]) / 2, (anchor[1] + anchor[3]) / 2
        for size, label, dx in ((0.82, "punch", 0.0), (0.84, "punch_left", -0.06), (0.84, "punch_right", 0.06)):
            left = min(max(0.0, cx + dx - size / 2), 1 - size)
            top = min(max(0.0, cy - size / 2), 1 - size)
            c = [round(left, 4), round(top, 4), round(left + size, 4), round(top + size, 4)]
            if any(_iou(c, u[0]) > 0.9 for u in useful):
                continue
            useful.append((c, label))
            if len(useful) >= parts - 1:
                break
    if not useful:
        # Nothing sharp enough for a second framing: keep one continuous shot.
        return [{"start": 0.0, "dur": length, "crop": None, "motion": motion, "label": "full"}]
    framing: list[tuple[list[float] | None, str]] = [(None, "full")]
    if opening:
        # The hook opens tight on the subject, then reveals the scene.
        framing = [useful[0], (None, "full")]
        rest = useful[1:]
    else:
        rest = useful
    while len(framing) < parts:
        if rest:
            framing.append(rest.pop(0))
        else:
            break
    framing = framing[:parts]
    if len(framing) < parts:  # merge leftover time into the last shot
        cuts = cuts[:len(framing) - 1]
    edges = [0.0, *cuts, length]
    shots = []
    for k, (crop, label) in enumerate(framing):
        mv = motion if k == 0 else (OPPOSITE.get(motion, "zoom_in") if crop is None else
                                     CLOSE_MOVES[(k + len(str(label))) % len(CLOSE_MOVES)])
        if k and shots and mv == shots[-1]["motion"]:
            mv = CLOSE_MOVES[(CLOSE_MOVES.index(mv) + 1) % len(CLOSE_MOVES)] if mv in CLOSE_MOVES else "zoom_in"
        shots.append({"start": round(edges[k], 4), "dur": round(edges[k + 1] - edges[k], 4),
                      "crop": crop, "motion": mv, "label": label})
    return shots


def _safe_call(fn, crop) -> bool:
    try:
        return bool(fn(crop))
    except Exception:  # a failed check must not drop the shot plan
        return True


def sharpness_check(src: Path, ratio: float = 0.42):
    """v4.3: returns sharp(crop) -> bool. A crop passes when its fine detail (variance of the
    Laplacian) is at least `ratio` of the whole picture's, so a punch-in never lands on bokeh."""
    import numpy as np
    from PIL import Image
    with Image.open(src) as im:
        g = np.asarray(im.convert("L").resize((360, 640)), dtype=np.float32)
    lap = np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:])
    full = float(lap.var()) + 1e-6
    h, w = lap.shape

    def sharp(crop):
        x0, y0, x1, y1 = (int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h))
        part = lap[y0:max(y0 + 2, y1), x0:max(x0 + 2, x1)]
        return part.size == 0 or float(part.var()) >= ratio * full
    return sharp


def crop_image(src: Path, crop: list[float], dest: Path) -> Path:
    """Write the crop at full source resolution (the renderer oversamples it)."""
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGB")
        w, h = im.size
        # map 9:16 normalised crop onto the cover-cropped source geometry
        target = 9 / 16
        if w / h > target:  # source wider than 9:16
            vw, vh, ox, oy = h * target, h, (w - h * target) / 2, 0
        else:
            vw, vh, ox, oy = w, w / target, 0, (h - w / target) / 2
        box = (int(ox + crop[0] * vw), int(oy + crop[1] * vh), int(ox + crop[2] * vw), int(oy + crop[3] * vh))
        part = im.crop(box)
        # upscale once with Lanczos + light unsharp so the close-up does not look soft
        from PIL import ImageFilter
        scale = max(1.0, 1920 / part.size[1])
        if scale > 1.01:
            part = part.resize((round(part.size[0] * scale), round(part.size[1] * scale)), Image.LANCZOS)
            part = part.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=3))
        dest.parent.mkdir(parents=True, exist_ok=True)
        part.save(dest, "PNG")
    return dest


def map_box(box: list[float], crop: list[float] | None) -> list[float] | None:
    """Box in full-frame coordinates -> coordinates inside a crop (None if off-screen)."""
    if crop is None:
        return box
    s = crop[2] - crop[0]
    out = [(box[0] - crop[0]) / s, (box[1] - crop[1]) / s, (box[2] - crop[0]) / s, (box[3] - crop[1]) / s]
    if out[2] <= 0.05 or out[0] >= 0.95 or out[3] <= 0.05 or out[1] >= 0.95:
        return None
    return [max(0.0, min(1.0, v)) for v in out]


def masked_punches(length: float, words: list[dict], intel: dict | None, cfg: dict | None = None) -> list[dict]:
    """v5.0: a scene with painted living masks keeps one continuous render (the mask geometry is full-frame),
    but its long hold is cut into a wide / closer / wide rhythm by cropping the RENDERED clip. Each shot's
    'punch' is a zoom factor and 'centre' where it looks; the renderer applies it to the finished frames."""
    sc = (cfg or {}).get("shots", {})
    p = pace(cfg)
    if p not in ("fast", "calm"):
        return [{"start": 0.0, "dur": length, "crop": None, "motion": "masked", "label": "full"}]
    parts = shot_count(length, cfg)  # v5.2: calm = a long living scene gets at most one or two gentle reframes
    min_s = float(sc.get("min_shot", 1.1))
    cuts = cut_points(words, length, parts, min_shot=max(min_s, CALM_MIN_SHOT) if p == "calm" else min_s)
    if not cuts:
        return [{"start": 0.0, "dur": length, "crop": None, "motion": "masked", "label": "full"}]
    box = ((intel or {}).get("subject") or {}).get("box") or [0.3, 0.2, 0.7, 0.55]
    centre = [round((box[0] + box[2]) / 2, 4), round((box[1] + box[3]) / 2, 4)]
    edges = [0.0, *cuts, length]
    zooms = (1.0, 1.12, 1.05, 1.15) if p == "calm" else (1.0, 1.18, 1.08, 1.24)
    return [{"start": round(edges[k], 4), "dur": round(edges[k + 1] - edges[k], 4), "crop": None,
             "motion": "masked", "label": "full" if k == 0 else "punch", "punch": zooms[k % len(zooms)],
             "centre": centre} for k in range(len(edges) - 1)]
