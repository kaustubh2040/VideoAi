"""Offline, deterministic editing decisions for Hindi history Shorts.

No generative API calls. Cuts preserve distinct scenes; very short dissolves are
used only for suitable quiet transitions. Users may override any boundary.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

STYLES = ("cut", "dissolve")
# v4.1: motivated transitions chosen by the edit template (see transitions.py). The classic
# automatic plan above still only uses cuts and dissolves; these appear when a template is active
# or when you pick one in the editor.
EXTRA_STYLES = ("blur_dissolve", "whip_left", "whip_right", "push_left", "push_up", "smooth_left",
                "zoom_through", "flash", "dip_black", "light_leak")
ALL_STYLES = STYLES + EXTRA_STYLES
DEFAULT_DISSOLVE = 0.20
PLAN_FILENAME = "continuity.json"


def visual_features(src: Path) -> tuple[np.ndarray, float] | None:
    """Tiny local thumbnail stats; no provider call or full-frame inference."""
    try:
        if not src.is_file() or src.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            return None
        with Image.open(src) as image:
            image = ImageOps.exif_transpose(image).convert("RGB").resize((48, 72))
            arr = np.asarray(image, dtype=np.uint8)
        # Compare coarse appearance only, not human identities or historical facts.
        hist, _ = np.histogramdd(arr.reshape(-1, 3), bins=(5, 5, 5), range=((0,256),)*3)
        hist = hist.ravel().astype(float)
        hist /= max(1.0, hist.sum())
        return hist, float(arr.mean())
    except (OSError, ValueError):
        return None


def _auto_boundary(prev: dict, nxt: dict) -> dict:
    """Use conservative editorial heuristics, never random animation transitions."""
    prev_kind = str(prev.get("delivery", "")).lower()
    next_kind = str(nxt.get("delivery", "")).lower()
    fp, fn = visual_features(Path(prev["src"])), visual_features(Path(nxt["src"]))
    appearance = None
    brightness_delta = None
    if fp and fn:
        appearance = max(0.0, min(1.0, float(np.minimum(fp[0], fn[0]).sum())))
        brightness_delta = abs(fp[1] - fn[1])
    # A dissolve between dissimilar battle images often looks like two ghost figures.
    quiet = next_kind in {"somber", "calm", "reveal"} and prev_kind not in {"tense", "energetic"}
    if quiet and appearance is not None and appearance >= 0.57 and brightness_delta <= 24:
        return {"style": "dissolve", "duration": DEFAULT_DISSOLVE,
                "reason": "Reflective beat with compatible color and exposure"}
    return {"style": "cut", "duration": 0.0,
            "reason": "Clear cinematic cut avoids unwanted overlapping subjects"}


def new_plan(scenes: list[dict]) -> dict:
    boundaries = []
    for i in range(max(0, len(scenes)-1)):
        choice = _auto_boundary(scenes[i], scenes[i+1])
        boundaries.append({"after_scene": i+1, **choice})
    return {"schema_version": 1, "scene_count": len(scenes), "boundaries": boundaries}


def validate(plan: dict, scene_count: int) -> dict:
    if not isinstance(plan, dict) or plan.get("scene_count") != scene_count:
        raise ValueError("Scene count changed: transition plan must be regenerated")
    rows = plan.get("boundaries")
    if not isinstance(rows, list) or len(rows) != max(0, scene_count-1):
        raise ValueError("Transition count does not match scene count")
    checked = []
    for i, item in enumerate(rows, 1):
        if not isinstance(item, dict) or item.get("after_scene") != i:
            raise ValueError(f"Transition order is invalid at scene {i}")
        style = item.get("style")
        if style not in ALL_STYLES:
            raise ValueError(f"Unsupported transition style: {style!r}")
        duration = float(item.get("duration", 0))
        if not math.isfinite(duration) or (style == "dissolve" and not 0.08 <= duration <= 0.35):
            raise ValueError(f"Dissolve length must be 0.08-0.35 seconds at scene {i}")
        if style in EXTRA_STYLES and not 0.15 <= duration <= 0.60:
            raise ValueError(f"Transition length must be 0.15-0.60 seconds at scene {i}")
        checked.append({"after_scene": i, "style": style,
                        "duration": duration if style != "cut" else 0.0,
                        "reason": str(item.get("reason", "User-selected edit"))[:160]})
    return {"schema_version": 1, "scene_count": scene_count, "boundaries": checked}


def load(folder: Path, scene_count: int) -> dict | None:
    file = Path(folder) / PLAN_FILENAME
    if not file.is_file():
        return None
    return validate(json.loads(file.read_text(encoding="utf-8")), scene_count)


def save(folder: Path, plan: dict) -> Path:
    p = Path(folder) / PLAN_FILENAME
    checked = validate(plan, plan["scene_count"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(checked, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
    return p


def get_or_create(folder: Path, scenes: list[dict], template: dict | None = None,
                  plan_scenes: list[dict] | None = None) -> dict:
    existing = load(folder, len(scenes))
    if existing is not None:
        return existing
    if template:
        from . import transitions
        candidate = transitions.plan_boundaries(scenes, template, plan_scenes=plan_scenes)
    else:
        candidate = new_plan(scenes)
    save(folder, candidate)
    return candidate


def fade_lengths(plan: dict, scenes: list[dict], fps: int) -> list[float]:
    """FFmpeg durations must be frame-aligned and shorter than both shots."""
    plan = validate(plan, len(scenes))
    lengths = []
    for i, boundary in enumerate(plan["boundaries"]):
        if boundary["style"] == "cut":
            # One exact source-B frame is used at the switch, without blending.
            # FFmpeg xfade cannot reliably start at the end of a zero-overlap
            # source; a one-frame no-blend custom transition is deterministic.
            lengths.append(round(1.0 / fps, 8))
            continue
        desired_frames = max(2, round(boundary["duration"] * fps))
        prev_seconds = float(scenes[i]["audio"]["duration"])
        next_seconds = float(scenes[i+1]["audio"]["duration"])
        max_frames = int(min(prev_seconds, next_seconds) * fps * .35)
        frames = max(0, min(desired_frames, max_frames))
        lengths.append(round(frames / fps, 8) if frames >= 2 else 0.0)
    return lengths
