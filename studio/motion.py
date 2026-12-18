"""Turns a still image into a living shot, for free, on a normal PC.

1. 2.5D camera: a depth map (Depth Anything V2 Small, ~27 MB ONNX, runs on CPU in about a second)
   lets near objects move more than far ones, so a push-in or pan reads as a real camera move
   instead of a flat zoom. If the model can't be loaded, a heuristic depth map is used.
2. Living elements: fire areas found in the image shimmer with heat haze and flicker with light,
   embers rise from them; smoke, fog, rain, dust in light beams, water shimmer and candle/torch
   flicker are added where the planner (or the image itself) calls for them.
3. Film finish: subtle grain and vignette so every frame changes like real footage.

All frames are rendered with numpy/OpenCV and piped straight into FFmpeg (NVENC when available).
"""
import math
import subprocess
import threading
import urllib.request
from pathlib import Path

import numpy as np

from .config import ROOT

try:
    import cv2
except ImportError:  # motion engine falls back to the FFmpeg Ken Burns path
    cv2 = None

MODEL_URL = "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx"
MODEL_PATH = ROOT / "assets" / "models" / "depth_anything_v2_small_q.onnx"
FX_NAMES = {"fire", "embers", "smoke", "fog", "rain", "dust", "flicker", "water", "sparks"}

_session = None
_session_lock = threading.Lock()


def available() -> bool:
    return cv2 is not None


# ---------------------------------------------------------------- depth
def _load_session(log=print):
    global _session
    with _session_lock:
        if _session is not None:
            return _session or None
        try:
            import onnxruntime as ort
            if not MODEL_PATH.exists():
                MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
                log("  downloading depth model (27 MB, one time)")
                tmp = MODEL_PATH.with_suffix(".part")
                urllib.request.urlretrieve(MODEL_URL, tmp)
                tmp.replace(MODEL_PATH)
            _session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
        except Exception as e:
            log(f"  ! depth model unavailable, using heuristic depth ({str(e)[:100]})")
            _session = False
        return _session or None


def heuristic_depth(img: np.ndarray) -> np.ndarray:
    """Bottom and sharp/salient areas are treated as near."""
    h, w = img.shape[:2]
    grad = np.linspace(0.2, 1.0, h, dtype=np.float32)[:, None].repeat(w, 1)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    detail = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), max(h, w) / 40)
    detail /= detail.max() + 1e-6
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    centre = 1 - np.clip(((xx - w / 2) / (w / 1.4)) ** 2 + ((yy - h * 0.45) / (h / 1.3)) ** 2, 0, 1)
    d = 0.5 * grad + 0.3 * detail + 0.2 * centre
    return (d - d.min()) / (d.max() - d.min() + 1e-6)


def estimate_depth(img: np.ndarray, log=print) -> np.ndarray:
    """Returns float32 depth in 0..1 where 1 = nearest, same size as img."""
    sess = _load_session(log)
    h, w = img.shape[:2]
    if sess is None:
        return heuristic_depth(img)
    try:
        x = cv2.resize(img, (518, 518), interpolation=cv2.INTER_CUBIC)[:, :, ::-1].astype(np.float32) / 255.0
        x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
        x = x.transpose(2, 0, 1)[None]
        out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
        d = np.squeeze(out).astype(np.float32)
        d = cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC)
        d = (d - np.percentile(d, 2)) / (np.percentile(d, 98) - np.percentile(d, 2) + 1e-6)
        return np.clip(d, 0, 1)
    except Exception as e:
        log(f"  ! depth inference failed, heuristic used ({str(e)[:100]})")
        return heuristic_depth(img)


# ---------------------------------------------------------------- masks
def _boxes_mask(shape, boxes, grow: float = 0.12) -> np.ndarray | None:
    """Normalised [x0, y0, x1, y1] boxes -> a 0/1 area mask (grown a little), or None without boxes."""
    if not boxes:
        return None
    h, w = shape[:2]
    m = np.zeros((h, w), np.uint8)
    for b in boxes:
        try:
            x0, y0, x1, y1 = (float(v) for v in b[:4])
        except (TypeError, ValueError):
            continue
        gx, gy = (x1 - x0) * grow, (y1 - y0) * grow
        m[max(0, int((y0 - gy) * h)):min(h, int((y1 + gy) * h) + 1),
          max(0, int((x0 - gx) * w)):min(w, int((x1 + gx) * w) + 1)] = 1
    return m if m.any() else None


def _face_guard(shape, faces, body: bool = False) -> np.ndarray:
    """1 where nothing may move: each face (and, for water/smoke, the body under it)."""
    h, w = shape[:2]
    g = np.zeros((h, w), np.uint8)
    for x, y, fw, fh in faces or []:
        x0, y0 = max(0, int(x - fw * 0.3)), max(0, int(y - fh * 0.4))
        x1, y1 = min(w, int(x + fw * 1.3)), min(h, int(y + fh * (4.5 if body else 1.4)))
        g[y0:y1, x0:x1] = 1
    return g


def _intel_boxes(intel: dict | None, *effects: str) -> list:
    return [m.get("box") for m in (intel or {}).get("motion") or []
            if isinstance(m, dict) and m.get("effect") in effects and m.get("box")]


def fire_mask(img: np.ndarray, boxes=None, faces=None) -> np.ndarray:
    """v5.2: only real flames. A flame is a warm, bright area that glows above its surroundings, has a
    brighter core, an uneven edge and is taller than a thin line; saffron cloth, a sunset or a warm wall
    fail at least one of these. When the picture's marks say where the fire or lamp is, nothing outside
    those boxes is touched; faces never are."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(np.int16) for i in range(3))
    H, W = img.shape[:2]
    local = v - cv2.GaussianBlur(hsv[..., 2], (0, 0), 21).astype(np.int16)
    warm = ((h <= 32) | (h >= 172)) & (s > 90) & (v > 175) & (local > 8)
    core = warm & (v > 220) & (local > 16)
    hot = cv2.dilate(((v > 232) & (s < 140)).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0  # white-hot centre
    area_m = _boxes_mask(img.shape, boxes)
    if area_m is not None:
        warm &= area_m > 0
    if faces:
        warm &= _face_guard(img.shape, faces) == 0
    m = cv2.morphologyEx(warm.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros((H, W), np.uint8)
    for i in range(1, n):
        x, y, w, hh, area = (int(z) for z in stats[i, :5])
        if area < max(30, H * W * 0.00008):
            continue
        reg = labels == i
        c = int(np.count_nonzero(core & reg))
        if c < 8 or c / area < 0.05:
            continue  # no bright core: warm cloth or stone, not a flame
        if int(np.count_nonzero(hot & reg)) < max(4, 0.08 * area):
            continue  # a flame has a near-white centre; sunlit stone and saffron cloth do not
        if area > H * W * 0.12 and area_m is None:
            continue  # a huge warm area without a mark is a sunset or a wall
        if float(v[reg].std()) < 14:
            continue  # flat colour: a banner or a painted shape
        pad = max(6, int(0.6 * max(w, hh)))
        box = (slice(max(0, y - pad), min(H, y + hh + pad)), slice(max(0, x - pad), min(W, x + w + pad)))
        ring = ~reg[box] & ~warm[box]
        if ring.any() and float(v[reg].mean()) - float(v[box][ring].mean()) < 45:
            continue  # it does not glow against its surroundings: sunlit stone, sand or a map
        keep[reg] = 255
    if not keep.any():
        return np.zeros((H, W), np.float32)
    keep = cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 25)), anchor=(4, 20))  # flame tips
    if faces:
        keep[_face_guard(img.shape, faces) > 0] = 0
    return cv2.GaussianBlur(keep, (0, 0), 5).astype(np.float32) / 255.0


def water_mask(img: np.ndarray, depth: np.ndarray, boxes=None, faces=None) -> np.ndarray:
    """v5.2: water is the smooth, blue-green or reflective area in the lower picture that reaches the
    bottom or the marked water box, never a blue robe or a person standing in it."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    texture = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), 6)
    smooth = texture < np.percentile(texture, 70)
    colour = (hsv[..., 0] >= 78) & (hsv[..., 0] <= 132) & (hsv[..., 1] > 45) & (hsv[..., 2] > 55)
    area_m = _boxes_mask(img.shape, boxes, grow=0.05)
    if area_m is not None:
        # inside a marked water box the colour may be grey or golden (reflections), so it is the box
        # minus edges and people
        m = (area_m > 0) & (smooth | colour)
    else:
        lower = np.zeros((h, w), bool)
        lower[int(h * 0.5):] = True
        m = colour & smooth & lower
        n, labels, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), 8)
        ok = np.zeros((h, w), bool)
        for i in range(1, n):
            x, y, bw, bh, area = (int(z) for z in stats[i, :5])
            if area > h * w * 0.01 and (y + bh >= h * 0.9 or bw > w * 0.45):
                ok |= labels == i  # wide or reaching the bottom: a river or sea, not a garment
        m = ok
    if faces:
        m &= _face_guard(img.shape, faces, body=True) == 0
    return cv2.GaussianBlur(m.astype(np.float32), (0, 0), 8)


def _fractal_noise(h, w, rng, octaves=4) -> np.ndarray:
    acc = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = 4 * 2 ** o
        small = rng.random((max(2, h * cells // w), cells)).astype(np.float32)
        acc += amp * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
        total += amp
        amp *= 0.5
    acc /= total
    return (acc - acc.min()) / (acc.max() - acc.min() + 1e-6)


def _smooth_noise(t, seed, speed=1.0):
    """Cheap 1D smooth noise for flicker."""
    return (math.sin(t * 7.1 * speed + seed) * 0.5 + math.sin(t * 13.7 * speed + seed * 2.3) * 0.3
            + math.sin(t * 23.3 * speed + seed * 0.7) * 0.2)


# ---------------------------------------------------------------- particles
class Particles:
    def __init__(self, rng, W, H, n, kind):
        self.rng, self.W, self.H, self.kind = rng, W, H, kind
        self.n = n
        self.p = np.zeros((n, 7), np.float32)  # x, y, vx, vy, life, maxlife, size
        for i in range(n):
            self._spawn(i, initial=True)

    def _spawn(self, i, initial=False, src=None):
        r, W, H = self.rng, self.W, self.H
        if self.kind == "embers":
            if src is not None and len(src[0]):
                k = r.integers(len(src[0]))
                x, y = src[1][k] * 4 + r.normal(0, 6), src[0][k] * 4 + r.normal(0, 6)
            else:
                x, y = r.uniform(0, W), H + r.uniform(0, H * 0.3) if not initial else r.uniform(0, H)
            self.p[i] = [x, y, r.normal(0, 25), -r.uniform(60, 180), 0, r.uniform(1.2, 3.5), r.uniform(1.2, 3.2)]
        elif self.kind == "dust":
            self.p[i] = [r.uniform(0, W), r.uniform(0, H), r.normal(0, 8), r.normal(-4, 6), 0,
                         r.uniform(3, 7), r.uniform(1.0, 2.6)]
        elif self.kind == "rain":
            self.p[i] = [r.uniform(-W * 0.2, W), r.uniform(-H, H) if initial else r.uniform(-H * 0.3, 0),
                         180, r.uniform(1500, 2200), 0, 9, r.uniform(1, 2)]
        if initial:
            self.p[i, 4] = r.uniform(0, self.p[i, 5])

    def step(self, dt, src=None):
        p = self.p
        p[:, 0] += p[:, 2] * dt
        p[:, 1] += p[:, 3] * dt
        p[:, 4] += dt
        if self.kind == "embers":
            p[:, 2] += self.rng.normal(0, 40, self.n).astype(np.float32) * dt
        dead = np.where((p[:, 4] > p[:, 5]) | (p[:, 1] < -20) | (p[:, 1] > self.H + 40))[0]
        for i in dead:
            self._spawn(i, src=src)

    def draw(self, layer):
        p = self.p
        for x, y, vx, vy, life, maxlife, size in p:
            if not (0 <= x < self.W and 0 <= y < self.H):
                continue
            fade = math.sin(math.pi * min(1.0, life / maxlife))
            if self.kind == "embers":
                c = (40 * fade, 140 * fade + 60 * fade * (size > 2), 255 * fade)
                cv2.circle(layer, (int(x), int(y)), int(size), c, -1, cv2.LINE_AA)
            elif self.kind == "dust":
                c = (200 * fade * 0.6,) * 3
                cv2.circle(layer, (int(x), int(y)), int(size), c, -1, cv2.LINE_AA)
            elif self.kind == "rain":
                cv2.line(layer, (int(x), int(y)), (int(x - vx * 0.02), int(y - vy * 0.02)), (170, 170, 170),
                         int(size), cv2.LINE_AA)


# ---------------------------------------------------------------- camera paths
def _camera(motion, t, opening, scale: float = 1.0):
    """Returns zoom, offset_x, offset_y (fractions of the margin).
    v5.2: `scale` ([motion] move_scale, default 0.85) makes every move gentler, since a picture now holds
    for its whole sentence: 15% less zoom and slide reads as a calm film camera, not a fast slideshow."""
    z, ox, oy = _camera_path(motion, t, opening)
    k = max(0.3, min(1.2, float(scale)))
    return 1 + (z - 1) * k, ox * k, oy * k


def _camera_path(motion, t, opening):
    e = (1 - math.cos(math.pi * t)) / 2
    a = 0.14 if opening else 0.085
    if motion == "zoom_out":
        return 1 + a - a * e, -0.3 + 0.3 * e, 0.0
    if motion == "pan_left":
        return 1.07, 0.9 - 1.8 * e, 0.0
    if motion == "pan_right":
        return 1.07, -0.9 + 1.8 * e, 0.0
    if motion == "pan_up":
        return 1.07, 0.0, 0.9 - 1.8 * e
    if motion == "pan_down":
        return 1.07, 0.0, -0.9 + 1.8 * e
    if motion == "drift_left":
        return 1 + a * e, 0.8 * e, -0.1 * e
    if motion == "drift_right":
        return 1 + a * e, -0.8 * e, -0.1 * e
    # zoom_in with a slight tilt up and (v5.0) a small sideways slide, so near and far layers separate
    return 1 + a * e, 0.3 * e, -0.15 * e


# ---------------------------------------------------------------- render
def subject_protection(img: np.ndarray, enabled: bool = True) -> np.ndarray:
    """Feathered face protection to avoid rubber-face depth warping.

    Runs once per still, not every frame. Safely becomes a zero mask if a
    portrait cannot be detected (historical art can be difficult to detect).
    """
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.float32)
    if not enabled:
        return mask
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            return mask
        factor = min(1.0, 480.0 / max(w, h))
        tiny = cv2.resize(img, None, fx=factor, fy=factor)
        gray = cv2.cvtColor(tiny, cv2.COLOR_BGR2GRAY)
        for x, y, fw, fh in cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4,
                                                      minSize=(20, 20)):
            x, y, fw, fh = [int(v / factor) for v in (x, y, fw, fh)]
            pad = int(max(fw, fh) * 0.28)
            cv2.rectangle(mask, (max(0, x-pad), max(0, y-pad)),
                          (min(w-1, x+fw+pad), min(h-1, y+fh+pad)), 1, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), max(8, w * 0.025))
    except Exception:
        return np.zeros((h, w), np.float32)
    return mask


def find_faces(img: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Face boxes (x, y, w, h) in image pixels; empty when none can be found (art is often hard)."""
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if cascade.empty():
            return []
        h, w = img.shape[:2]
        factor = min(1.0, 480.0 / max(w, h))
        gray = cv2.cvtColor(cv2.resize(img, None, fx=factor, fy=factor), cv2.COLOR_BGR2GRAY)
        found = [tuple(f) for f in cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(20, 20))]
        # v5.2: faces turned to the side (most film stills) were missed, so the 3D layer and the
        # "no icons on faces" rule did not know they were there
        prof = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
        if not prof.empty():
            gw = gray.shape[1]
            side = [tuple(f) for f in prof.detectMultiScale(gray, 1.12, 5, minSize=(24, 24))]
            side += [(gw - x - w, y, w, h) for x, y, w, h in prof.detectMultiScale(cv2.flip(gray, 1), 1.12, 5,
                                                                                  minSize=(24, 24))]
            for f in side:
                if not any(_overlap(f, g) > 0.3 for g in found):
                    found.append(f)
        return [tuple(int(v / factor) for v in f) for f in found]
    except Exception:
        return []


def _overlap(a, b) -> float:
    ax0, ay0, aw, ah = a
    bx0, by0, bw, bh = b
    ix = max(0, min(ax0 + aw, bx0 + bw) - max(ax0, bx0))
    iy = max(0, min(ay0 + ah, by0 + bh) - max(ay0, by0))
    return ix * iy / float(min(aw * ah, bw * bh) or 1)


def find_eyes(img: np.ndarray, faces) -> list[tuple[float, float, float, float]]:
    """v5.0: eye boxes (cx, cy, w, h) inside the larger faces, for blinking. Two per face at most."""
    out = []
    try:
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
        if cascade.empty():
            return []
        W = img.shape[1]
        for x, y, fw, fh in faces:
            if fw < W * 0.07:
                continue  # too small to see a blink
            top = img[y:y + int(fh * 0.58), x:x + fw]
            gray = cv2.cvtColor(top, cv2.COLOR_BGR2GRAY)
            eyes = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6,
                                            minSize=(max(6, fw // 10), max(6, fw // 10)), maxSize=(fw // 2, fw // 2))
            eyes = sorted(eyes, key=lambda e: -e[2])[:2]
            if len(eyes) == 2:  # v5.2: a real pair only (eyebrows, nostrils and jewels are not eyes)
                (ax, ay, aw, ah), (bx, by, bw, bh) = sorted(eyes, key=lambda e: e[0])
                gap = (bx + bw / 2) - (ax + aw / 2)
                if not (abs(ay - by) < fh * 0.1 and 0.22 * fw < gap < 0.62 * fw
                        and max(aw, bw) / max(1, min(aw, bw)) < 1.5
                        and ax + aw / 2 < fw * 0.55 and bx + bw / 2 > fw * 0.45
                        and fh * 0.18 < (ay + ah / 2) < fh * 0.52):
                    continue
                for ex, ey, ew, eh in eyes:
                    out.append((x + ex + ew / 2, y + ey + eh * 0.55, ew * 0.9, eh * 0.55))
    except Exception:
        return []
    return out


def alive_maps(canvas: np.ndarray, depth: np.ndarray, faces, eyes):
    """v5.0 cut-out life: a near-layer mask (the people in front) and a soft mask per eye."""
    Hc, Wc = depth.shape
    near = np.clip((depth - 0.55) / 0.25, 0, 1).astype(np.float32)
    near = cv2.GaussianBlur(near, (0, 0), max(6, Wc * 0.012))
    for x, y, fw, fh in faces:  # a face is always part of the living layer
        cv2.rectangle(near, (x, y), (x + fw, y + int(fh * 2.2)), 1.0, -1)
    near = cv2.GaussianBlur(near, (0, 0), max(6, Wc * 0.01))
    eye_mask = np.zeros((Hc, Wc), np.float32)
    for cx, cy, ew, eh in eyes:
        cv2.ellipse(eye_mask, (int(cx), int(cy)), (int(ew / 2), int(eh / 2)), 0, 0, 360, 1.0, -1)
    if eyes:
        eye_mask = cv2.GaussianBlur(eye_mask, (0, 0), max(1.5, eyes[0][2] * 0.08))
    return near, eye_mask


def _box_px(box, Wc: int, Hc: int):
    x0, y0, x1, y1 = [float(v) for v in box]
    return int(max(0, x0 * Wc)), int(max(0, y0 * Hc)), int(min(Wc, x1 * Wc)), int(min(Hc, y1 * Hc))


def subject_layer(canvas: np.ndarray, depth: np.ndarray, faces, intel: dict | None = None,
                  log=print) -> tuple[np.ndarray | None, str]:
    """v5.2: the main character cut out as ONE layer, so the 3D camera moves it rigidly.

    v5.0 warped every pixel by its depth; where the depth was soft (a face against a wall, a shoulder) the
    picture stretched. Now the character is found first (AI-marked subject and faces, the face detector,
    the near part of the depth map), cut out with GrabCut, and moved as a whole in front of the background.
    Returns (alpha 0..1 or None, kind): kind 'layer' (one character), 'closeup' (the character fills the
    picture: move the whole frame, no depth warp), 'crowd' (many people: gentle depth only) or 'none'."""
    Hc, Wc = depth.shape
    intel = intel or {}
    boxes = [tuple(f) for f in faces]  # (x, y, w, h) in canvas pixels
    for fb in intel.get("faces") or []:
        try:
            x0, y0, x1, y1 = _box_px(fb, Wc, Hc)
            if x1 - x0 > 4 and y1 - y0 > 4:
                boxes.append((x0, y0, x1 - x0, y1 - y0))
        except (TypeError, ValueError):
            continue
    subj = (intel.get("subject") or {}).get("box")
    if len(boxes) >= 4 and not subj:
        return None, "crowd"
    big = [b for b in boxes if b[2] * b[3] > 0.07 * Wc * Hc]
    if big:
        return None, "closeup"
    f = 0.25
    sw, sh = max(32, int(Wc * f)), max(32, int(Hc * f))
    small = cv2.resize(canvas, (sw, sh), interpolation=cv2.INTER_AREA)
    d = cv2.resize(depth, (sw, sh), interpolation=cv2.INTER_AREA)
    mask = np.full((sh, sw), cv2.GC_PR_BGD, np.uint8)
    mask[d < np.percentile(d, 30)] = cv2.GC_BGD
    mask[d > np.percentile(d, 75)] = cv2.GC_PR_FGD
    seeds = np.zeros((sh, sw), np.uint8)
    if subj:
        try:
            x0, y0, x1, y1 = _box_px(subj, sw, sh)
            region = mask[y0:y1, x0:x1]
            region[region == cv2.GC_BGD] = cv2.GC_PR_BGD
            mask[y0:y1, x0:x1][d[y0:y1, x0:x1] > np.percentile(d, 50)] = cv2.GC_PR_FGD
            seeds[y0:y1, x0:x1] = 1
        except (TypeError, ValueError):
            pass
    for x, y, w, h in boxes:
        if w < 0.075 * Wc and subj:
            continue  # a small face far behind the main character is part of the background
        if w < 0.05 * Wc:
            continue  # too small to be the main character
        x, y, w, h = int(x * f), int(y * f), max(2, int(w * f)), max(2, int(h * f))
        bx0, bx1 = max(0, x - w // 2), min(sw, x + w + w // 2)
        by1 = min(sh, y + h * 4)
        body = mask[y:by1, bx0:bx1]
        body[body != cv2.GC_FGD] = cv2.GC_PR_FGD  # the body under the face is probably the character
        ix, iy = max(0, x + w // 6), max(0, y + h // 6)
        mask[iy:y + h - h // 6, ix:x + w - w // 6] = cv2.GC_FGD  # the face itself is surely the character
        seeds[y:by1, bx0:bx1] = 1
    if not seeds.any():
        return None, "none"
    mask[: max(1, sh // 20), :][seeds[: max(1, sh // 20), :] == 0] = cv2.GC_BGD
    if not (mask == cv2.GC_PR_FGD).any() and not (mask == cv2.GC_FGD).any():
        return None, "none"
    try:
        bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
        cv2.grabCut(small, mask, None, bgd, fgd, 4, cv2.GC_INIT_WITH_MASK)
    except cv2.error as e:
        log(f"  ! character cut-out skipped ({str(e)[:80]})")
        return None, "none"
    fg = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(fg)
    keep = np.zeros_like(fg)
    for k in range(1, n):
        if (seeds[lab == k]).mean() > 0.5 and stats[k, cv2.CC_STAT_AREA] > 0.012 * sw * sh:
            keep[lab == k] = 1
    area = keep.mean()
    if area < 0.03:
        return None, "none"
    if area > 0.6:
        return None, "closeup"
    # fill holes inside the character (a dark eye socket must not show the background moving through)
    cnts, _ = cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    keep = cv2.drawContours(np.zeros_like(keep), cnts, -1, 1, -1)
    alpha = cv2.resize(keep.astype(np.float32), (Wc, Hc), interpolation=cv2.INTER_LINEAR)
    alpha = cv2.GaussianBlur(alpha, (0, 0), max(1.2, Wc / 700))
    return np.clip(alpha, 0, 1).astype(np.float32), "layer"


def background_plate(canvas: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """The picture with the character painted out, so the background behind them never shows a hole
    when the character layer moves a little more than the background."""
    Hc, Wc = alpha.shape
    f = 0.35
    small = cv2.resize(canvas, (int(Wc * f), int(Hc * f)), interpolation=cv2.INTER_AREA)
    m = cv2.resize((alpha > 0.2).astype(np.uint8), (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
    m = cv2.dilate(m, np.ones((7, 7), np.uint8))
    filled = cv2.inpaint(small, m * 255, 6, cv2.INPAINT_TELEA)
    filled = cv2.GaussianBlur(filled, (0, 0), 1.5)
    up = cv2.resize(filled, (Wc, Hc), interpolation=cv2.INTER_CUBIC)
    a = cv2.GaussianBlur(cv2.dilate(alpha, np.ones((9, 9), np.uint8)), (0, 0), 4)[..., None]
    return (canvas * (1 - a) + up * a).astype(np.uint8)


def blink_amount(tsec: float, seed: int) -> float:
    """0 = open, 1 = shut. A blink every 3 to 5 seconds, 0.16 s long."""
    period = 3.0 + (seed % 7) * 0.3
    ph = (tsec + (seed % 13) * 0.21) % period
    if ph > 0.16:
        return 0.0
    return math.sin(math.pi * ph / 0.16)


def render_scene(img_path: Path, out: Path, seconds: float, motion: str, fx: list[str], W: int, H: int,
                 fps: int, enc: list[str], punch: float = 1.0, opening: bool = False, mc: dict | None = None,
                 log=print, seed: int = 0):
    mc = mc or {}
    rng = np.random.default_rng(seed)
    src = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if src is None:
        raise RuntimeError(f"cannot read {img_path}")
    if punch > 1:
        sh, sw = src.shape[:2]
        ch, cw = int(sh / punch), int(sw / punch)
        y0, x0 = int((sh - ch) * 0.3), (sw - cw) // 2
        src = src[y0:y0 + ch, x0:x0 + cw]
    M = 1.18  # enough overscan to avoid mirror-edge artifacts
    Wc, Hc = int(W * M), int(H * M)
    sh, sw = src.shape[:2]
    scale = max(Wc / sw, Hc / sh)
    canvas = cv2.resize(src, (int(sw * scale + 0.5), int(sh * scale + 0.5)), interpolation=cv2.INTER_LANCZOS4)
    y0, x0 = (canvas.shape[0] - Hc) // 2, (canvas.shape[1] - Wc) // 2
    canvas = canvas[y0:y0 + Hc, x0:x0 + Wc]
    blur = cv2.GaussianBlur(canvas, (0, 0), 1.2)
    canvas = cv2.addWeighted(canvas, 1.35, blur, -0.35, 0)  # gentle sharpening after upscale

    depth = estimate_depth(canvas, log) if mc.get("parallax", True) else np.full((Hc, Wc), 0.5, np.float32)
    depth = cv2.GaussianBlur(depth, (0, 0), 13)
    protection = subject_protection(canvas, bool(mc.get("protect_faces", True)))
    # Confident high-contrast contours (masts, fort silhouettes, horizon) should
    # not receive strong differential parallax; depth edges create rubber artifacts.
    if mc.get("protect_edges", True):
        gray = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
        edge = cv2.Canny(cv2.resize(gray, (Wc//2, Hc//2)), 70, 145)
        edge = cv2.resize(edge, (Wc, Hc), interpolation=cv2.INTER_LINEAR)
        edge = cv2.GaussianBlur(edge, (0, 0), 11).astype(np.float32) / 255.0
        protection = np.maximum(protection, np.clip(edge * 0.85, 0, 0.8))
    # v5.0: stretch the depth to its full range, so every picture gets a clear near and far layer
    lo, hi = np.percentile(depth, (3, 97))
    if hi - lo > 0.05:
        depth = np.clip((depth - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)
    # Apply protection once per still, not once per rendered frame. v5.0: a protected face keeps the
    # depth of its own surroundings (it moves rigidly as part of the near layer) instead of being
    # pushed back to the middle, which is why the old camera looked flat on people.
    local = cv2.GaussianBlur(depth, (0, 0), max(20, Wc * 0.04))
    depth = depth * (1.0 - protection * 0.95) + local * protection * 0.95
    alive = bool(mc.get("alive", True))
    layered = bool(mc.get("layered", True)) and bool(mc.get("parallax", True))
    faces = find_faces(canvas) if (alive or layered) else []
    eyes = find_eyes(canvas, faces) if alive and mc.get("blink", True) else []
    near, eye_mask = alive_maps(canvas, depth, faces, eyes) if alive else (None, None)
    crowd = len(faces) >= 3  # a crowd or an army: a gentle marching bob instead of one person breathing
    # v5.2: pick the character first and move it as one piece (no stretched faces)
    alpha, layer_kind, bg_plate = None, "off", None
    if layered:
        try:
            alpha, layer_kind = subject_layer(canvas, depth, faces, mc.get("_intel"), log)
            if alpha is not None:
                bg_plate = background_plate(canvas, alpha)
                near = cv2.GaussianBlur(alpha, (0, 0), max(4, Wc * 0.006)) if alive else None
                crowd = False
        except Exception as e:  # the cut-out is a bonus; the old camera still works
            log(f"  ! character layer skipped ({str(e)[:100]})")
            alpha, layer_kind, bg_plate = None, "none", None
    eye_top = {}
    if eyes:  # where each eye samples its lid from when it shuts
        lid = np.zeros_like(eye_mask)
        for cx_, cy_, ew, eh in eyes:
            cv2.ellipse(lid, (int(cx_), int(cy_)), (int(ew / 2), int(eh / 2)), 0, 0, 360, float(eh * 0.9), -1)
        eye_top["lift"] = cv2.GaussianBlur(lid, (0, 0), max(1.5, eyes[0][2] * 0.08))
    fx = [f for f in (fx or []) if f in FX_NAMES]
    intel_m = mc.get("_intel")
    fm = fire_mask(canvas, _intel_boxes(intel_m, "fire", "light"), faces) if "fire" in fx else None
    if fm is not None and fm.mean() < 0.001:
        fm = None  # tagged fire but none visible: keep embers/flicker only
    wm = water_mask(canvas, depth, _intel_boxes(intel_m, "water"), faces) if "water" in fx else None
    if wm is not None and wm.mean() < 0.002:
        wm = None
    glow_c = cv2.GaussianBlur(fm, (0, 0), 25) if fm is not None else None

    n = max(2, int(round(seconds * fps)))
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = Wc / 2, Hc / 2
    par = min(1.2, max(0.0, float(mc.get("parallax_strength", 0.8))))
    move_scale = float(mc.get("move_scale", 0.85))
    if layer_kind == "closeup":
        par = 0.0  # the face fills the picture: move the whole frame as one, nothing can stretch
    elif layer_kind in ("crowd", "none") and layered:
        par *= float(mc.get("fallback_parallax", 0.6))  # no clear character: gentler per-pixel depth
    if layer_kind != "off":
        log(f"  3D: {layer_kind}")
    phase = 0.045 * ys + 2.0 * np.sin(0.021 * xs)
    gs = float(mc.get("grain", 5.0))
    grain = []
    for _ in range(4):  # uint8 grain centred on 128, added with cv2 (fast, multithreaded)
        g = cv2.resize(rng.normal(0, 1, (H // 2, W // 2)).astype(np.float32), (W, H))
        grain.append(cv2.merge([np.clip(128 + g * 40, 0, 255).astype(np.uint8)] * 3))
    vig = 1 - 0.28 * np.clip(((xs - W / 2) / (W * 0.75)) ** 2 + ((ys - H / 2) / (H * 0.75)) ** 2, 0, 1)
    vig = cv2.merge([np.clip(vig * 255, 0, 255).astype(np.uint8)] * 3)
    need_float = bool(fm is not None or "fog" in fx or "smoke" in fx or "flicker" in fx or "fire" in fx
                      or any(k in fx for k in ("embers", "sparks", "dust", "rain")))

    fog = None
    hw, hh = W // 2, H // 2  # fog/smoke are computed at half resolution (they are soft anyway)
    if "fog" in fx or "smoke" in fx:
        fog = _fractal_noise(hh * 2, hw * 2, rng)
        ramp_smoke = np.linspace(0.75, 0.15, hh, dtype=np.float32)[:, None]
        ramp_fog = np.linspace(0.2, 0.65, hh, dtype=np.float32)[:, None]
    parts = []
    if "fire" in fx or "embers" in fx or "sparks" in fx:
        parts.append(Particles(rng, W, H, 90 if "fire" in fx else 140, "embers"))
    if "dust" in fx:
        parts.append(Particles(rng, W, H, 110, "dust"))
    if "rain" in fx:
        parts.append(Particles(rng, W, H, 420, "rain"))
    flicker = "fire" in fx or "flicker" in fx

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", *enc, "-pix_fmt", "yuv420p", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    dt = 1.0 / fps
    try:
        for f in range(n):
            t = f / (n - 1)
            tsec = f * dt
            z, ox, oy = _camera(motion, t, opening, move_scale)
            mx_margin = (Wc - W / z) / 2
            my_margin = (Hc - H / z) / 2
            offx, offy = ox * mx_margin * 0.8, oy * my_margin * 0.8
            # base map (no parallax) to sample depth where each output pixel lands
            bx = cx + offx + (xs - W / 2) / z
            by = cy + offy + (ys - H / 2) / z
            d = cv2.remap(depth, bx, by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT) - 0.5
            # near pixels (d>0) move more with the camera and grow faster on push-ins
            k = 0.5 * par
            if alpha is not None:
                # v5.2: two rigid layers. The character (near) and the background (far) each move as one
                # piece; only their speeds differ, so the 3D depth stays and nothing stretches.
                zf = z ** (1 + 0.8 * par * 0.3) if z != 1 else 1.0
                zb = z ** (1 - 0.8 * par * 0.2) if z != 1 else 1.0
                mx = cx + offx * (1 + k * 0.3) + (xs - W / 2) / zf
                my = cy + offy * (1 + k * 0.3) + (ys - H / 2) / zf
                mxb = cx + offx * (1 - k * 0.2) + (xs - W / 2) / zb
                myb = cy + offy * (1 - k * 0.2) + (ys - H / 2) / zb
                bx, by = mx, my
            else:
                zz = z ** (1 + 0.8 * par * d) if z != 1 else 1.0
                mx = cx + offx * (1 + k * d) + (xs - W / 2) / zz
                my = cy + offy * (1 + k * d) + (ys - H / 2) / zz
            if near is not None:  # v5.0: breathing and a slow sway on the people in front
                nv = cv2.remap(near, bx, by, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                if crowd:
                    bob = np.sin(2 * math.pi * tsec / 0.9 + bx * (6.0 / Wc)) * (Hc * 0.0035)
                    my = my + bob * nv
                    mx = mx - (Wc * 0.0025) * math.sin(2 * math.pi * tsec / 3.0) * nv
                else:
                    breath = math.sin(2 * math.pi * tsec / 3.6 + seed % 5)
                    my = my + breath * 0.0035 * (Hc * 0.95 - by) * nv
                    sway = math.sin(2 * math.pi * tsec / 5.3 + seed % 3)
                    mx = mx + sway * (Wc * 0.0035) * nv * np.clip((Hc - by) / Hc, 0, 1)
            if eye_top:
                bl = blink_amount(tsec, seed)
                if bl > 0:
                    lift = cv2.remap(eye_top["lift"], bx, by, cv2.INTER_LINEAR)
                    my = my - bl * lift
            if fm is not None:
                fo = cv2.remap(fm, bx, by, cv2.INTER_LINEAR)
                haze = np.sin(phase + tsec * 9.0) * 2.2 * fo
                mx = mx + haze * 0.6
                my = my + haze
                if alpha is not None:
                    fob = cv2.remap(fm, mxb, myb, cv2.INTER_LINEAR)
                    hb = np.sin(phase + tsec * 9.0) * 2.2 * fob
                    mxb, myb = mxb + hb * 0.6, myb + hb
            if wm is not None:
                wo = cv2.remap(wm, bx, by, cv2.INTER_LINEAR)
                mx = mx + np.sin(0.09 * ys + tsec * 5.0) * 2.0 * wo
                if alpha is not None:
                    wob = cv2.remap(wm, mxb, myb, cv2.INTER_LINEAR)
                    mxb = mxb + np.sin(0.09 * ys + tsec * 5.0) * 2.0 * wob
            frame = cv2.remap(canvas, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            if alpha is not None:
                back = cv2.remap(bg_plate, mxb, myb, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
                a = cv2.remap(alpha, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
                frame = cv2.blendLinear(frame, back, a, 1.0 - a)
            if need_float:
                frame = frame.astype(np.float32)

            if fm is not None:
                fl = 0.18 + 0.14 * _smooth_noise(tsec, seed, 1.3)
                glow = cv2.remap(glow_c, bx, by, cv2.INTER_LINEAR)[..., None]
                frame += glow * fl * np.array([60, 140, 255], np.float32)
            if flicker:
                frame *= 1.0 + 0.035 * _smooth_noise(tsec, seed + 5, 0.9)
            if fog is not None:
                off1 = int((tsec * 20) % hh)
                off2 = int((tsec * 9) % hw)
                layer = fog[off1:off1 + hh, off2:off2 + hw]
                o3 = hh - off1 // 2
                layer2 = fog[o3:o3 + hh, hw // 3:hw // 3 + hw]
                a = 0.5 * layer + 0.5 * layer2
                if "smoke" in fx:
                    a = np.clip((a - 0.45) * 1.6, 0, 1) * ramp_smoke * 0.55
                    col = 70.0
                else:
                    a = np.clip((a - 0.35) * 1.3, 0, 1) * ramp_fog * 0.45
                    col = 215.0
                a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)[..., None]
                frame = frame * (1 - a) + a * col
            if parts:
                layer = np.zeros((H, W, 3), np.float32)
                srcpts = None
                if fm is not None:
                    small = cv2.resize(fo, (W // 4, H // 4))
                    srcpts = np.nonzero(small > 0.5)
                for pa in parts:
                    pa.step(dt, srcpts)
                    pa.draw(layer)
                small = cv2.resize(layer, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
                frame += cv2.resize(cv2.GaussianBlur(small, (0, 0), 1.2), (W, H)) * 1.4 + layer * 0.6
            if need_float:
                frame = np.clip(frame, 0, 255).astype(np.uint8)
            frame = cv2.multiply(frame, vig, scale=1 / 255)
            if gs > 0:
                frame = cv2.addWeighted(frame, 1.0, grain[f % 4], gs / 40, -128 * gs / 40)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace")
        if proc.wait():
            raise RuntimeError("FFmpeg (motion) failed: " + err[-1500:])
    finally:
        if proc.poll() is None:
            proc.kill()
    return fx


# ---------------------------------------------------------------- optional real AI video (ComfyUI)
def comfy_image_to_video(cfg: dict, img: Path, prompt: str, out: Path, log=print) -> Path | None:
    """Optional: animate a hero shot with a real image-to-video model running in your own ComfyUI
    (e.g. LTX-Video or Wan 2.x). Needs a strong GPU to be practical; on 4 GB VRAM expect many minutes
    per clip. The workflow (API format) must contain "%IMAGE%", "%PROMPT%" and "%SEED%" placeholders."""
    import json
    import random
    import time
    import uuid

    import requests

    mc = cfg.get("motion", {})
    url = cfg["images"].get("comfyui_url", "http://127.0.0.1:8188").rstrip("/")
    wf_path = ROOT / mc.get("i2v_workflow", "workflows/comfyui_i2v_workflow.json")
    if not wf_path.exists():
        return None
    try:
        requests.get(url + "/system_stats", timeout=3).raise_for_status()
        with open(img, "rb") as fh:
            up = requests.post(url + "/upload/image", files={"image": (img.name, fh, "image/png")},
                               data={"overwrite": "true"}, timeout=60).json()
        raw = wf_path.read_text(encoding="utf-8")
        raw = (raw.replace("%IMAGE%", up["name"]).replace("%PROMPT%", json.dumps(prompt)[1:-1])
                  .replace('"%SEED%"', str(random.randint(1, 2**31 - 1))))
        pid = requests.post(url + "/prompt", json={"prompt": json.loads(raw), "client_id": uuid.uuid4().hex},
                            timeout=30).json()["prompt_id"]
        deadline = time.time() + float(mc.get("i2v_timeout_seconds", 900))
        while time.time() < deadline:
            time.sleep(3)
            hist = requests.get(f"{url}/history/{pid}", timeout=30).json()
            if pid in hist:
                for node in hist[pid].get("outputs", {}).values():
                    for key in ("gifs", "videos", "images"):
                        for item in node.get(key, []):
                            if str(item.get("filename", "")).lower().endswith((".mp4", ".webm", ".gif", ".webp")):
                                data = requests.get(url + "/view", params=item, timeout=120).content
                                tmp = out.with_suffix(Path(item["filename"]).suffix)
                                tmp.write_bytes(data)
                                return tmp
                return None
        log("  ! ComfyUI image-to-video timed out")
    except Exception as e:
        log(f"  ! ComfyUI image-to-video failed: {str(e)[:150]}")
    return None
