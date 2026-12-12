"""Opt-in, local, mask-bounded cinemagraph motion for *existing* images.

Never calls a model or external service. Only pixels in an explicitly saved
mask can move. A scene without a saved mask uses the original v3 renderer.
This intentionally does not pretend to simulate full human animation.
"""
from __future__ import annotations

import math
import json
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

EFFECTS = {
    "water": "Flow / ripples",
    "clouds": "Drifting clouds",
    "fire": "Torch / fire flicker",
    "flag": "Small cloth ripple",
    "light": "Lantern / lamp flicker",
    "foliage": "Subtle leaves / branches",
    "smoke": "Slow smoke movement",
}
COLORS = {"water": "#17A9E8", "clouds": "#BFCBD7", "fire": "#FF9540",
          "flag": "#A68CEC", "light": "#EFCB51", "foliage": "#49BF8B", "smoke": "#A6A7B3"}
_SCENE = re.compile(r"^scene_(\d{2})\.png$")


def scene_id(image_path: Path) -> int | None:
    p = Path(image_path)
    match = _SCENE.fullmatch(p.name)
    return int(match.group(1)) if match and p.parent.name == "images" else None


def masks_dir(image_path: Path) -> Path | None:
    p = Path(image_path)
    return p.parent.parent / "living_masks" if scene_id(p) is not None else None


def mask_file(image_path: Path, effect: str) -> Path:
    if effect not in EFFECTS:
        raise ValueError(f"Unsupported effect: {effect}")
    folder = masks_dir(image_path)
    if folder is None:
        raise ValueError("Masks require output/<video-id>/images/scene_NN.png")
    return folder / f"{Path(image_path).stem}.{effect}.png"


def list_masks(image_path: Path) -> dict[str, Path]:
    return {e: mask_file(image_path, e) for e in EFFECTS if mask_file(image_path, e).is_file()} if scene_id(image_path) else {}


def has_masks(image_path: Path) -> bool:
    return bool(list_masks(image_path))


def write_mask(image_path: Path, effect: str, mask: np.ndarray, flag_fixed_side: str = "left",
               source: str = "manual") -> Path:
    """Save a selected region, never the image itself. Pixels outside remain untouched."""
    out = mask_file(image_path, effect)
    if not Path(image_path).is_file():
        raise FileNotFoundError(image_path)
    arr = np.asarray(mask)
    if arr.ndim != 2:
        raise ValueError("Mask must be a 2D grayscale image")
    if min(arr.shape) < 16:
        raise ValueError("Mask is too small")
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    arr = np.where(arr > 40, 255, 0).astype(np.uint8)
    if np.count_nonzero(arr) < 20:
        raise ValueError("Paint a visible area before saving")
    # Keep compact mask; all transformations happen at render time.
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(out)
    settings = {}
    if effect == "flag":
        if flag_fixed_side not in ("left", "right"):
            raise ValueError("Flag fixed side must be left or right")
        settings["fixed_side"] = flag_fixed_side
    if source == "auto":
        # Auto masks are deliberately weaker than user-confirmed painted masks.
        settings.update({"source": "auto", "strength_multiplier": 0.55})
    meta = out.with_suffix(".json")
    if settings:
        meta.write_text(json.dumps(settings), encoding="utf-8")
    else:
        meta.unlink(missing_ok=True)
    out.with_name(f"{Path(image_path).stem}_preview.mp4").unlink(missing_ok=True)
    return out


def delete_mask(image_path: Path, effect: str) -> None:
    mask_file(image_path, effect).unlink(missing_ok=True)
    mask_file(image_path, effect).with_suffix(".json").unlink(missing_ok=True)
    previews = masks_dir(image_path)
    if previews is not None:
        (previews / f"{Path(image_path).stem}_preview.mp4").unlink(missing_ok=True)


def cover_crop(src: np.ndarray, W: int, H: int) -> np.ndarray:
    """Match image geometry with a true cover crop; never stretch proportions."""
    h, w = src.shape[:2]
    scale = max(W / w, H / h)
    new_w, new_h = max(W, round(w * scale)), max(H, round(h * scale))
    interp = cv2.INTER_LINEAR if src.ndim == 2 else cv2.INTER_LANCZOS4
    scaled = cv2.resize(src, (new_w, new_h), interpolation=interp)
    left, top = (new_w - W) // 2, (new_h - H) // 2
    return np.ascontiguousarray(scaled[top:top + H, left:left + W])



def suggest_mask(image_path: Path, effect: str, W: int = 288, H: int = 512) -> np.ndarray | None:
    """Propose a SMALL region for user review; NEVER save/apply it automatically.

    Deliberately abstains on flags and smoke: their appearance is too variable.
    Color-based proposals are not semantic understanding of a scene.
    """
    if effect not in EFFECTS:
        raise ValueError(effect)
    if effect in ("flag", "smoke"):
        return None
    raw = cv2.imread(str(image_path))
    if raw is None:
        raise RuntimeError("Cannot open scene")
    img = cover_crop(raw, W, H)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hue, sat, val = [hsv[..., i] for i in range(3)]
    yy = np.arange(H)[:, None]
    if effect == "water":
        m = (yy >= H * .48) & (hue >= 78) & (hue <= 131) & (sat > 45)
    elif effect == "fire":
        # Bright orange/amber *relative to surroundings*, not arbitrary cloth.
        local = val.astype(np.int16) - cv2.GaussianBlur(val, (0, 0), 13).astype(np.int16)
        m = (hue >= 3) & (hue <= 28) & (sat > 135) & (val > 210) & (local > 15)
    elif effect == "clouds":
        m = (yy < H * .55) & (sat < 80) & (val > 155)
    elif effect == "foliage":
        m = (hue >= 32) & (hue <= 87) & (sat > 60) & (val > 45)
    else:  # light
        local = val.astype(np.int16) - cv2.GaussianBlur(val, (0, 0), 17).astype(np.int16)
        m = (val > 225) & (local > 22)
    m = (m.astype(np.uint8) * 255)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    if np.count_nonzero(m) < 45:
        return None
    # Abstain when the suggestion is huge. It probably selected the whole sky
    # or wall rather than a precise movable element.
    if np.count_nonzero(m) > .52 * W * H:
        return None
    return m


def _prepare(image_path: Path, W: int, H: int) -> tuple[np.ndarray, dict[str, dict]]:
    im = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if im is None:
        raise RuntimeError(f"Cannot open image: {image_path}")
    base = cover_crop(im, W, H)
    prepared = {}
    for effect, path in list_masks(image_path).items():
        raw = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if raw is None:
            raise RuntimeError(f"Cannot open painted mask: {path}")
        # Masks are painted against exactly the same cover-cropped image in the UI.
        # Resize directly when mask has display aspect; source images have same aspect.
        if abs(raw.shape[1] / raw.shape[0] - W / H) < 0.015:
            mask = cv2.resize(raw, (W, H), interpolation=cv2.INTER_LINEAR)
        else:
            mask = cover_crop(raw, W, H)
        where = np.where(mask > 12)
        if not where[0].size:
            continue
        # Margin includes the feather and maximum displacement.
        pad = max(5, int(W / 280 * 5))
        x0, x1 = max(0, int(where[1].min()) - pad), min(W, int(where[1].max()) + pad + 1)
        y0, y1 = max(0, int(where[0].min()) - pad), min(H, int(where[0].max()) + pad + 1)
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        crop = mask[y0:y1, x0:x1]
        # Blur *inside* the paint selection, not outside. Avoid touching protected pixels.
        strength = (crop.astype(np.float32) / 255.0)
        feather = cv2.GaussianBlur(strength, (0, 0), max(0.8, W / 400))
        alpha = np.minimum(feather, strength)  # no spill outside user-painted region
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        settings = {}
        config_path = path.with_suffix(".json")
        if config_path.exists():
            try:
                settings = json.loads(config_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                settings = {}
        prepared[effect] = {"bounds": (x0, y0, x1, y1), "alpha": alpha, "xx": xx, "yy": yy,
                            "settings": settings}
    return base, prepared


def animate_frame(base: np.ndarray, prepared: dict, t: float, strength: float = 0.7) -> np.ndarray:
    """Deterministic conservative motion, exactly zero changes outside approved masks."""
    if not prepared or strength <= 0:
        return base.copy()
    H, W = base.shape[:2]
    amp = max(0.0, min(1.0, float(strength))) * (W / 360.0)
    result = base.copy()
    for effect, p in prepared.items():
        x0, y0, x1, y1 = p["bounds"]
        yy, xx, alpha = p["yy"], p["xx"], p["alpha"]
        if alpha.max() < 0.005:
            continue
        # User-painted regions are stronger; automatic masks are subtler.
        effect_amp = amp * max(0.0, min(1.0, float(p.get("settings", {}).get("strength_multiplier", 1.0))))
        # Each effect samples the ORIGINAL region so the image never drifts.
        roi = base[y0:y1, x0:x1]
        sx, sy = xx - x0, yy - y0
        d_x = np.zeros_like(xx)
        d_y = np.zeros_like(yy)
        mod = 0.0
        if effect == "water":
            d_x = np.sin(yy * .090 + t * 4.0) * 2.1 * effect_amp
            d_y = np.sin(xx * .055 + t * 2.6) * .80 * effect_amp
        elif effect == "clouds":
            d_x = np.sin(yy * .012 + t * 1.10) * 1.5 * effect_amp
            d_y = np.sin(xx * .010 + t * .55) * .65 * effect_amp
        elif effect == "flag":
            # Anchor nearest the left boundary; stronger movement towards free end.
            fixed_side = p.get("settings", {}).get("fixed_side", "left")
            free = (x1 - xx) / max(1, x1 - x0) if fixed_side == "right" else (xx - x0) / max(1, x1 - x0)
            free = np.clip(free, 0, 1)
            d_y = np.sin((xx - x0) * .025 - t * 5.0) * 2.6 * effect_amp * free
            d_x = np.sin((yy - y0) * .018 - t * 3.0) * .8 * effect_amp * free
        elif effect == "foliage":
            d_x = np.sin(yy * .022 + t * 2.1) * 1.6 * effect_amp
            d_y = np.sin(xx * .019 + t * 1.6) * .45 * effect_amp
        elif effect == "smoke":
            d_y = np.sin(xx * .012 + t * 1.2) * 1.8 * effect_amp
            d_x = np.sin(yy * .019 + t * 1.45) * 1.6 * effect_amp
            mod = .025 * math.sin(t * 1.4)
        elif effect == "fire":
            d_x = np.sin(yy * .085 + t * 8.4) * 1.4 * effect_amp
            d_y = np.sin(xx * .035 - t * 10.0) * 1.7 * effect_amp
            mod = .085 * math.sin(t * 8.4) + .045 * math.sin(t * 13.9)
        elif effect == "light":
            mod = .06 * math.sin(t * 6.3) + .04 * math.sin(t * 13.2)
        if effect == "light":
            warped = roi
        else:
            warped = cv2.remap(roi, (sx + d_x).astype(np.float32), (sy + d_y).astype(np.float32),
                               cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        if mod:
            modified = np.clip(warped.astype(np.float32) * (1 + mod), 0, 255).astype(np.uint8)
        else:
            modified = warped
        # Blend against the current result to allow nonoverlapping different masks.
        old = result[y0:y1, x0:x1].astype(np.float32)
        blend = alpha[..., None]
        result[y0:y1, x0:x1] = np.clip(old * (1 - blend) + modified.astype(np.float32) * blend, 0, 255).astype(np.uint8)
    return result


def render_masked_scene(image_path: Path, out: Path, seconds: float, W: int, H: int,
                        fps: int, encoder: list[str], strength: float = 0.7, push: float = 0.06) -> list[str]:
    """Render directly to FFmpeg. Existing script, captions, and audio remain untouched."""
    if not has_masks(image_path):
        raise ValueError("No approved motion masks for this scene")
    if W % 2 or H % 2:
        raise ValueError("Dimensions must be even for H.264/yuv420p")
    base, prepared = _prepare(image_path, W, H)
    if not prepared:
        raise ValueError("Masks have no visible pixels")
    n = max(2, round(seconds * fps))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", *encoder, "-pix_fmt", "yuv420p", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for frame in range(n):
            image = animate_frame(base, prepared, frame / fps, strength=strength)
            if push > 0:
                # v3.8: a slow eased camera push so a living scene is never a locked-off still
                e = (1 - math.cos(math.pi * frame / max(1, n - 1))) / 2
                sc = 1 + push * e
                M = np.float32([[sc, 0, (1 - sc) * W / 2], [0, sc, (1 - sc) * H * 0.42]])
                image = cv2.warpAffine(image, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            proc.stdin.write(image.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        if proc.wait():
            raise RuntimeError("Masked motion render failed: " + err[-1500:])
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stderr is not None:
            proc.stderr.close()
    return list(prepared)


def render_preview(image_path: Path, dest: Path, seconds: float = 2.5,
                   width: int = 288, height: int = 512, strength: float = 0.7) -> Path:
    render_masked_scene(image_path, dest, seconds, width, height, 12,
                        ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "25"], strength)
    return dest
