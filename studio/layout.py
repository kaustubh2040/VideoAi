"""v4.2 Where may a graphic go? Finds empty space on screen, away from faces and the subject.

Every scene image has a scene_intel result (faces, subject, focus details as 0..1 boxes on the
source picture). The camera may show a close-up crop of that picture (shot_director), and the
slow zoom makes things grow a little during the shot. This module maps the boxes to the screen
for the time a graphic is visible and then scores candidate spots:

  * a face (with the head-wear above and the chin below) costs the most,
  * the subject of the line costs less, other focus details a little,
  * the caption band, the hook/source band at the top and the Shorts buttons at the bottom
    are never used.

Returns the spot with the least important content behind it, plus how much it covers, so the
caller can shrink the graphic when every spot is busy.
"""
from __future__ import annotations

FACE_W, SUBJECT_W, FOCUS_W, HEAD_GUESS_W = 10.0, 3.0, 1.5, 6.0
Y_MIN, Y_MAX = 0.125, 0.60    # below the hook/source tags, above the captions (Cap MarginV 0.30H)


def map_box(box, crop) -> list[float] | None:
    """Source-picture box (0..1) -> screen box for a camera crop (None = full frame)."""
    if not box:
        return None
    if not crop:
        return [float(v) for v in box[:4]]
    cx0, cy0, cx1, cy1 = crop
    sw, sh = max(1e-6, cx1 - cx0), max(1e-6, cy1 - cy0)
    x0, y0 = (box[0] - cx0) / sw, (box[1] - cy0) / sh
    x1, y1 = (box[2] - cx0) / sw, (box[3] - cy0) / sh
    if x1 <= 0 or y1 <= 0 or x0 >= 1 or y0 >= 1:
        return None
    return [max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)]


def _grow(box, zoom=1.10, pad=0.02):
    """Room for the slow camera push: boxes drift outward from the centre by up to ~10 %."""
    x0, y0, x1, y1 = box
    x0, x1 = 0.5 + (x0 - 0.5) * zoom, 0.5 + (x1 - 0.5) * zoom
    y0, y1 = 0.5 + (y0 - 0.5) * zoom, 0.5 + (y1 - 0.5) * zoom
    return [x0 - pad, y0 - pad, x1 + pad, y1 + pad]


def _head(face):
    """A face box only covers the face: protect the turban/crown above and the chin/beard below."""
    x0, y0, x1, y1 = face
    w, h = x1 - x0, y1 - y0
    return [x0 - w * .25, y0 - h * .9, x1 + w * .25, y1 + h * .45]


def scene_boxes(scene: dict, t0: float, t1: float) -> list[tuple[list[float], float]]:
    """Weighted screen boxes of one scene for local times t0..t1 (seconds from the scene start)."""
    intel = scene.get("intel") or {}
    if not intel:
        return []
    shots = scene.get("shots") or [{"start": 0.0, "dur": 1e9, "crop": None}]
    crops = [s.get("crop") for s in shots
             if s["start"] < t1 and s["start"] + s["dur"] > t0] or [shots[-1].get("crop")]
    out = []
    subj = (intel.get("subject") or {}).get("box")
    for crop in crops:
        for f in intel.get("faces", []) or []:
            m = map_box(_head(f), crop)
            if m:
                out.append((_grow(m), FACE_W))
        if subj and not intel.get("faces"):
            # no face found (small or turned away): in a history picture the head is usually at the
            # top of the subject, so keep that part clear too
            sx0, sy0, sx1, sy1 = subj
            guess = [sx0 + (sx1 - sx0) * .15, sy0, sx1 - (sx1 - sx0) * .15, sy0 + (sy1 - sy0) * .35]
            m = map_box(guess, crop)
            if m:
                out.append((_grow(m), HEAD_GUESS_W))
        if subj:
            m = map_box(subj, crop)
            if m:
                out.append((_grow(m, pad=0.0), SUBJECT_W))
        for f in intel.get("focus", []) or []:
            m = map_box(f.get("box"), crop)
            if m:
                out.append((_grow(m, pad=0.0), FOCUS_W))
    return out


def timeline_boxes(scenes: list[dict], a: float, b: float) -> list[tuple[list[float], float]]:
    """Boxes of every scene on screen between video times a and b."""
    out, t = [], 0.0
    for sc in scenes:
        d = float(sc["audio"]["duration"])
        if t < b and t + d > a:
            out += scene_boxes(sc, max(0.0, a - t), min(d, b - t))
        t += d
    return out


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def best_spot(W: int, H: int, w: float, h: float, boxes: list[tuple[list[float], float]], *,
              y_min: float = Y_MIN, y_max: float = Y_MAX, centre_only: bool = False) -> tuple[int, int, float]:
    """Top-left pixel spot for a w x h graphic. Returns (x, y, cost); cost 0 = only empty space behind it."""
    nw, nh = w / W, h / H
    margin = 0.045
    if centre_only or nw > 1 - 2 * margin - 0.05:
        xs = [(1 - nw) / 2]
    else:
        xs = [margin, (1 - nw) / 2, 1 - margin - nw]
    top, bottom = y_min, max(y_min, y_max - nh)
    ys, y = [], top
    while y <= bottom + 1e-9:
        ys.append(y)
        y += 0.02
    best = None
    area = max(1e-6, nw * nh)
    for yy in ys:
        for k, xx in enumerate(xs):
            g = [xx, yy, xx + nw, yy + nh]
            cost = sum(wt * _overlap(g, bx) for bx, wt in boxes) / area
            cost += (yy - top) * 0.12          # a little preference for higher up
            cost += 0.015 if (len(xs) == 3 and k == 1) else 0.0  # corners read as "inset", not "cover"
            if best is None or cost < best[2]:
                best = (xx, yy, cost)
    xx, yy, cost = best
    return round(xx * W), round(yy * H), round(cost, 4)


def face_cover(x: float, y: float, w: float, h: float, W: int, H: int,
               boxes: list[tuple[list[float], float]]) -> float:
    """Share of the graphic that lies on a face/head (0..1)."""
    g = [x / W, y / H, (x + w) / W, (y + h) / H]
    area = max(1e-6, (g[2] - g[0]) * (g[3] - g[1]))
    return sum(_overlap(g, bx) for bx, wt in boxes if wt >= FACE_W) / area
