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
            "pan_right": "pan_left", "pan_up": "zoom_in"}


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


def plan_shots(length: float, words: list[dict], intel: dict | None, motion: str = "zoom_in", *,
               masked: bool = False, cfg: dict | None = None, opening: bool = False) -> list[dict]:
    """Return [{'start','dur','crop' (None = full frame),'motion','label'}] covering exactly `length`."""
    sc = (cfg or {}).get("shots", {})
    if masked or not sc.get("enabled", True) or not intel:
        return [{"start": 0.0, "dur": length, "crop": None, "motion": motion, "label": "full"}]
    split_at = float(sc.get("split_seconds", 3.0))
    three_at = float(sc.get("three_shot_seconds", 5.4))
    max_zoom = float(sc.get("max_zoom", 1.9))  # 1/0.52
    min_size = max(0.4, 1 / max_zoom)
    parts = 1 if length < split_at else (3 if length >= three_at else 2)
    cuts = cut_points(words, length, parts)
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
            continue
        if any(_iou(c, u[0]) > 0.6 for u in useful):
            continue
        useful.append((c, label))
    if not useful:
        # Nothing worth a close-up: keep one continuous shot instead of a random punch-in.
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
                                     ("zoom_in" if k % 2 else "zoom_out"))
        shots.append({"start": round(edges[k], 4), "dur": round(edges[k + 1] - edges[k], 4),
                      "crop": crop, "motion": mv, "label": label})
    return shots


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
