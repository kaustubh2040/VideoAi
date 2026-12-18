"""v3.8 Scene intelligence: WHAT is in each picture and WHERE.

For every prepared scene image this finds
  * subject  - the thing the narration line is talking about (box)
  * focus    - up to two more details worth a close-up (face, weapon, letter, fire...)
  * faces    - boxes to protect from warping and from text
  * motion   - areas that would really move (fire, water, clouds, smoke, flag, lamp, leaves)
  * text_zone- where on screen explanatory graphics can sit without covering the subject

AI path (free): ONE Gemini Flash-Lite vision request per image (free tier ~500/day,
a 10-scene Short uses 10). Boxes come back as box_2d [ymin, xmin, ymax, xmax] on 0-1000.
Local path (no key, quota used up, or any error): OpenCV face detection + a spectral
saliency map. Always returns a usable result, never raises.

Results are cached next to the image (scene_NN.intel.json) keyed by the image hash, so
re-renders cost nothing.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
from pathlib import Path

import numpy as np

try:
    import cv2
except ImportError:  # pragma: no cover - cv2 is in requirements
    cv2 = None

from .config import secret

MOTION_EFFECTS = ("fire", "water", "clouds", "smoke", "flag", "light", "foliage")
VERSION = 2

VISION_PROMPT = """You are the shot director of a history documentary. This picture illustrates the
narration line below. Look at the picture and mark regions precisely.

Narration ({lang}): {narration}
Picture description: {prompt}

Return JSON only, boxes as box_2d [ymin, xmin, ymax, xmax] normalised 0-1000:
{{
 "subject": {{"label": "2-4 English words: what the narration is about, as seen here", "box_2d": [..]}},
 "focus": [{{"label": "...", "box_2d": [..]}}],
 "faces": [[..]],
 "motion": [{{"effect": "fire|water|clouds|smoke|flag|light|foliage", "box_2d": [..]}}],
 "text_zone": "top|middle|bottom",
 "mood": "calm|tense|dramatic|somber|triumphant"
}}
Rules: focus = at most 2 other meaningful details worth a close-up cut (a face, a sword, a letter,
a fire, a seal) and never the whole picture. motion = only things that physically move in real
life and are clearly visible: flames, a lamp or torch flame (light), river/sea water, clouds in the
sky, smoke plumes, a cloth flag or banner, tree leaves. NEVER mark people, faces, bodies, horses,
hands or weapons as motion. Use [] when nothing qualifies. text_zone = the band of the picture with
the least important content (usually sky or plain ground)."""


# ------------------------------------------------------------------ helpers
def _clamp_box(b) -> list[float] | None:
    """box_2d 0-1000 [ymin,xmin,ymax,xmax] -> normalised [x0,y0,x1,y1] in 0..1."""
    try:
        y0, x0, y1, x1 = (float(v) for v in list(b)[:4])
    except (TypeError, ValueError):
        return None
    x0, x1 = sorted((max(0.0, min(1000.0, x0)), max(0.0, min(1000.0, x1))))
    y0, y1 = sorted((max(0.0, min(1000.0, y0)), max(0.0, min(1000.0, y1))))
    if x1 - x0 < 15 or y1 - y0 < 15:
        return None
    return [round(x0 / 1000, 4), round(y0 / 1000, 4), round(x1 / 1000, 4), round(y1 / 1000, 4)]


def _image_hash(path: Path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()[:16]


def cache_path(image: Path) -> Path:
    return Path(image).with_suffix(".intel.json")


def _load_bgr(path: Path, W: int = 576, H: int = 1024):
    im = cv2.imread(str(path)) if cv2 is not None else None
    if im is None:
        return None
    h, w = im.shape[:2]
    s = max(W / w, H / h)
    nw, nh = max(W, round(w * s)), max(H, round(h * s))
    im = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_AREA)
    l, t = (nw - W) // 2, (nh - H) // 2
    return np.ascontiguousarray(im[t:t + H, l:l + W])


# ------------------------------------------------------------------ local analysis
YUNET = Path(__file__).resolve().parents[1] / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
FACES_V = 3  # v4.2: YuNet faces (much better than Haar on painted/AI pictures)


def detect_faces_yunet(bgr, threshold: float = 0.75) -> list[list[float]] | None:
    """YuNet (OpenCV Zoo, MIT). None when the model or OpenCV support is missing."""
    if cv2 is None or bgr is None or not YUNET.is_file() or not hasattr(cv2, "FaceDetectorYN"):
        return None
    try:
        H, W = bgr.shape[:2]
        s = 640.0 / max(H, W)
        small = cv2.resize(bgr, (max(1, int(W * s)), max(1, int(H * s))))
        det = cv2.FaceDetectorYN.create(str(YUNET), "", (small.shape[1], small.shape[0]), threshold, 0.3, 50)
        _, found = det.detect(small)
    except Exception:
        return None
    out = []
    for f in (found if found is not None else []):
        x, y, w, h = (float(v) / s for v in f[:4])
        if w < W * .03:
            continue
        out.append([max(0.0, x / W), max(0.0, y / H), min(1.0, (x + w) / W), min(1.0, (y + h) / H)])
    out.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    return [[round(v, 4) for v in b] for b in out[:6]]


def detect_faces(bgr) -> list[list[float]]:
    if cv2 is None or bgr is None:
        return []
    yn = detect_faces_yunet(bgr)
    if yn is not None:
        return yn
    H, W = bgr.shape[:2]
    gray = cv2.equalizeHist(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY))
    try:
        # alt2 gives far fewer false faces in swords/flames/horses than the default cascade
        casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml")
        found = casc.detectMultiScale(gray, scaleFactor=1.06, minNeighbors=4, minSize=(int(W * .045), int(W * .045)))
    except Exception:
        found = []
    out = []
    try:
        eyes = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
    except Exception:
        eyes = None
    ycc = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
    skin = (ycc[..., 1] >= 133) & (ycc[..., 1] <= 180) & (ycc[..., 2] >= 77) & (ycc[..., 2] <= 135)
    for x, y, w, h in found:
        # reject faces in swords, flames and horse heads: real faces show skin AND an eye
        if float(skin[y:y + h, x:x + w].mean()) < 0.25:
            continue
        if eyes is not None and not eyes.empty() and w >= 70:  # eyes only resolve on larger faces
            roi = gray[y:y + int(h * 0.62), x:x + w]
            if not len(eyes.detectMultiScale(roi, 1.1, 3, minSize=(max(6, w // 9), max(6, w // 9)))):
                continue
        out.append([x / W, y / H, (x + w) / W, (y + h) / H])
    out.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    return [[round(v, 4) for v in b] for b in out[:4]]


def saliency_map(bgr) -> np.ndarray:
    """Spectral-residual saliency (Hou & Zhang 2007) blended with a centre prior. 0..1, 64x?"""
    small = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (64, 114)).astype(np.float32)
    f = np.fft.fft2(small)
    log_amp = np.log(np.abs(f) + 1e-6)
    phase = np.angle(f)
    resid = log_amp - cv2.blur(log_amp, (3, 3))
    sal = np.abs(np.fft.ifft2(np.exp(resid + 1j * phase))) ** 2
    sal = cv2.GaussianBlur(sal.astype(np.float32), (0, 0), 3)
    # colour contrast adds what the luminance spectrum misses (red sari on brown ground)
    lab = cv2.cvtColor(cv2.resize(bgr, (64, 114)), cv2.COLOR_BGR2LAB).astype(np.float32)
    contrast = np.linalg.norm(lab - lab.reshape(-1, 3).mean(0), axis=2)
    contrast = cv2.GaussianBlur(contrast, (0, 0), 3)
    yy, xx = np.mgrid[0:114, 0:64].astype(np.float32)
    centre = np.exp(-(((xx - 32) / 30) ** 2 + ((yy - 50) / 52) ** 2))
    def norm(a):
        return (a - a.min()) / (a.max() - a.min() + 1e-6)
    return norm(0.45 * norm(sal) + 0.35 * norm(contrast) + 0.20 * centre)


def salient_box(bgr, faces: list[list[float]]) -> list[float]:
    sal = saliency_map(bgr)
    thr = np.quantile(sal, 0.82)
    ys, xs = np.where(sal >= thr)
    if not len(xs):
        return [0.25, 0.2, 0.75, 0.7]
    h, w = sal.shape
    box = [np.quantile(xs, .05) / w, np.quantile(ys, .05) / h, np.quantile(xs, .95) / w, np.quantile(ys, .95) / h]
    if faces:  # a person in the picture is almost always the subject; include the main face
        f = faces[0]
        box = [min(box[0], f[0]), min(box[1], f[1]), max(box[2], f[2]), max(box[3], f[3])]
    # keep it a sensible size
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    bw, bh = max(.22, min(.85, box[2] - box[0])), max(.16, min(.8, box[3] - box[1]))
    return [round(max(0, cx - bw / 2), 4), round(max(0, cy - bh / 2), 4),
            round(min(1, cx + bw / 2), 4), round(min(1, cy + bh / 2), 4)]


def text_zone_for(bgr, avoid: list[list[float]]) -> str:
    """Least busy band among top/middle (bottom belongs to captions)."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 70, 150) > 0
    H = gray.shape[0]
    bands = {"top": (.08, .30), "middle": (.32, .52)}
    best, score_best = "top", 9e9
    for name, (a, b) in bands.items():
        score = float(edges[int(a * H):int(b * H)].mean()) * 3
        for x0, y0, x1, y1 in avoid:
            overlap = max(0.0, min(b, y1) - max(a, y0)) / (b - a) * max(0.0, x1 - x0)
            score += overlap * 2.5
        if name == "middle":
            score += .05
        if score < score_best:
            best, score_best = name, score
    return best


def local_analysis(image: Path) -> dict:
    bgr = _load_bgr(image)
    if bgr is None:
        return {"source": "none", "subject": {"label": "", "box": [0.2, 0.2, 0.8, 0.7]}, "focus": [],
                "faces": [], "motion": [], "text_zone": "top", "mood": ""}
    faces = detect_faces(bgr)
    subj = salient_box(bgr, faces)
    focus = [{"label": "face", "box": f} for f in faces[:2]
             if (f[2] - f[0]) < 0.45]  # a face that already fills the frame is not a close-up target
    return {"source": "local", "subject": {"label": "", "box": subj}, "focus": focus, "faces": faces,
            "motion": [], "text_zone": text_zone_for(bgr, faces + [subj]), "mood": ""}


# ------------------------------------------------------------------ AI analysis
def _gemini_vision(cfg, image: Path, narration: str, prompt: str) -> dict | None:
    if not secret("GEMINI_API_KEY") or not cfg.get("intel", {}).get("ai_vision", True):
        return None
    import requests
    from PIL import Image
    from . import quota
    model = cfg["llm"].get("gemini_lite_model", "gemini-flash-lite-latest")
    if not quota.acquire(cfg, model):
        return None
    im = Image.open(image).convert("RGB")
    im.thumbnail((768, 768))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86)
    q = VISION_PROMPT.format(lang=cfg["channel"].get("language", "Hindi"), narration=narration[:400],
                             prompt=prompt[:700])
    try:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          headers={"x-goog-api-key": secret("GEMINI_API_KEY")}, timeout=90, json={
                              "contents": [{"role": "user", "parts": [
                                  {"inline_data": {"mime_type": "image/jpeg",
                                                   "data": base64.b64encode(buf.getvalue()).decode()}},
                                  {"text": q}]}],
                              "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1}})
        if r.status_code == 429 and quota.classify_429(r.text)[0] == "day":
            quota.mark_exhausted(model)
        if r.status_code >= 400:
            return None
        cand = (r.json().get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
        return json.loads(text[text.find("{"):text.rfind("}") + 1])
    except Exception:
        return None


def parse_ai(raw: dict, fallback: dict) -> dict:
    """Validate a model answer; anything unusable falls back to the local result field by field."""
    out = dict(fallback)
    if not isinstance(raw, dict):
        return out
    subj = raw.get("subject") if isinstance(raw.get("subject"), dict) else {}
    box = _clamp_box(subj.get("box_2d"))
    if box:
        out["subject"] = {"label": re.sub(r"[^\w\s'-]", "", str(subj.get("label", "")))[:40], "box": box}
    focus = []
    for f in raw.get("focus") or []:
        if isinstance(f, dict) and (b := _clamp_box(f.get("box_2d"))):
            area = (b[2] - b[0]) * (b[3] - b[1])
            if 0.006 <= area <= 0.45:
                focus.append({"label": re.sub(r"[^\w\s'-]", "", str(f.get("label", "")))[:40], "box": b})
    if focus or raw.get("focus") == []:
        out["focus"] = focus[:2]
    faces = [b for b in (_clamp_box(f) for f in (raw.get("faces") or [])) if b]
    out["faces"] = sorted({tuple(b) for b in faces + fallback.get("faces", [])},
                          key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))[:5]
    out["faces"] = [list(b) for b in out["faces"]]
    motion = []
    for m in raw.get("motion") or []:
        if not isinstance(m, dict):
            continue
        eff = str(m.get("effect", "")).lower().strip()
        b = _clamp_box(m.get("box_2d"))
        if eff in MOTION_EFFECTS and b and (b[2] - b[0]) * (b[3] - b[1]) <= 0.6:
            motion.append({"effect": eff, "box": b})
    out["motion"] = motion[:3]
    if raw.get("text_zone") in ("top", "middle", "bottom"):
        out["text_zone"] = "top" if raw["text_zone"] == "bottom" else raw["text_zone"]  # bottom = captions
    if isinstance(raw.get("mood"), str):
        out["mood"] = raw["mood"][:20]
    out["source"] = "gemini-vision"
    return out


def store_ai(image: Path, raw: dict) -> dict:
    """v4.4: save marks that came with the image check (one vision request per image instead of two)."""
    image = Path(image)
    result = parse_ai(raw, local_analysis(image))
    result.update({"hash": _image_hash(image), "version": VERSION, "faces_v": FACES_V, "merged_check": True})
    cache_path(image).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def analyze(cfg, image: Path, scene: dict | None = None, *, use_ai: bool = True) -> dict:
    """Cached per image. Never raises."""
    image = Path(image)
    scene = scene or {}
    try:
        digest = _image_hash(image)
    except OSError:
        return local_analysis(image)
    cp = cache_path(image)
    if cp.is_file():
        try:
            data = json.loads(cp.read_text(encoding="utf-8"))
            if data.get("hash") == digest and data.get("version") == VERSION and \
                    (data.get("source") == "gemini-vision" or not use_ai or not secret("GEMINI_API_KEY")):
                if data.get("faces_v") != FACES_V:  # v4.2: add the better local faces, no new AI request
                    try:
                        found = detect_faces(_load_bgr(image))
                        merged = {tuple(b) for b in (data.get("faces") or [])} | {tuple(b) for b in found}
                        data["faces"] = [list(b) for b in sorted(merged, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))][:6]
                        data["faces_v"] = FACES_V
                        cp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
                    except Exception:
                        pass
                return data
        except (OSError, ValueError):
            pass
    try:
        result = local_analysis(image)
    except Exception as exc:  # never block a render on analysis
        result = {"source": "none", "subject": {"label": "", "box": [0.2, 0.2, 0.8, 0.7]}, "focus": [],
                  "faces": [], "motion": [], "text_zone": "top", "mood": "", "error": str(exc)[:120]}
    if use_ai:
        raw = _gemini_vision(cfg, image, scene.get("narration", ""), scene.get("image_prompt", ""))
        if raw:
            result = parse_ai(raw, result)
    result.update({"hash": digest, "version": VERSION, "faces_v": FACES_V})
    try:
        cp.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return result


def analyze_story(cfg, folder: Path, plan: dict, *, use_ai: bool = True, log=print) -> list[dict]:
    from concurrent.futures import ThreadPoolExecutor
    scenes = plan.get("scenes", [])
    imgs = [Path(folder) / "images" / f"scene_{i:02d}.png" for i in range(1, len(scenes) + 1)]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda a: analyze(cfg, a[0], a[1], use_ai=use_ai), zip(imgs, scenes)))
    ai = sum(r.get("source") == "gemini-vision" for r in res)
    log(f"  scene intelligence: {ai}/{len(res)} scenes marked by free AI vision, rest by local detectors")
    return res


# ------------------------------------------------------------------ AI-marked motion -> masks
def _warm_light(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return ((h <= 35) | (h >= 170)) & (v >= 165) & (s >= 60)


def region_mask(bgr, effect: str, box: list[float], faces: list[list[float]]) -> np.ndarray | None:
    """Refine an AI box to the real pixels with GrabCut + a per-effect appearance gate."""
    H, W = bgr.shape[:2]
    x0, y0, x1, y1 = int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    mask = np.zeros((H, W), np.uint8)
    if effect in ("clouds", "water", "foliage", "smoke"):
        # large textured areas: GrabCut tends to eat them; use the box with an appearance gate
        mask[y0:y1, x0:x1] = 1
    else:
        gc = np.zeros((H, W), np.uint8)
        rect = (max(1, x0), max(1, y0), max(2, min(W - 2, x1) - max(1, x0)), max(2, min(H - 2, y1) - max(1, y0)))
        try:
            bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
            cv2.grabCut(bgr, gc, rect, bgd, fgd, 3, cv2.GC_INIT_WITH_RECT)
            mask = ((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD)).astype(np.uint8)
        except cv2.error:
            mask[y0:y1, x0:x1] = 1
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    s, v = hsv[..., 1], hsv[..., 2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    texture = cv2.GaussianBlur(np.abs(cv2.Laplacian(gray, cv2.CV_32F)), (0, 0), 3)
    local = v.astype(np.int16) - cv2.GaussianBlur(v, (0, 0), 15).astype(np.int16)
    yy = np.arange(H)[:, None]
    soft = texture < np.percentile(texture, 55)
    gate = {
        # v5.2: a flame glows above what is around it; a lamp is a small bright spot with a halo
        "fire": _warm_light(bgr) & (local > 6),
        "light": _warm_light(bgr) & (v >= 205) & (local > 18),
        # clouds and smoke are soft (little fine detail), clouds sit in the upper picture
        "clouds": (s < 90) & (v > 140) & soft & (yy < H * 0.7),
        "smoke": (s < 80) & (v > 70) & (v < 245) & soft,
        "water": soft | ((hsv[..., 0] >= 78) & (hsv[..., 0] <= 132)),
        "foliage": (hsv[..., 0] >= 30) & (hsv[..., 0] <= 95) & (s > 45),
        "flag": np.ones_like(s, bool),
    }[effect]
    if effect == "fire":
        gate = cv2.dilate(gate.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    elif effect == "light":
        gate = cv2.dilate(gate.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0
    mask = (mask > 0) & gate
    for fx0, fy0, fx1, fy1 in faces:  # never warp a face (or, for big areas, the body under it)
        pw, ph = (fx1 - fx0) * .35, (fy1 - fy0) * .45
        below = (fy1 - fy0) * (3.5 if effect in ("water", "smoke", "clouds") else .45)
        mask[max(0, int((fy0 - ph) * H)):int((fy1 + below) * H), max(0, int((fx0 - pw) * W)):int((fx1 + pw) * W)] = False
    mask = cv2.morphologyEx(mask.astype(np.uint8) * 255, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    # keep the real thing, not crumbs: components that hold most of the area inside the AI box
    n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), 8)
    if n > 2:
        min_area = max(20, 0.04 * max(stats[1:, cv2.CC_STAT_AREA]))
        keep = np.isin(labels, [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_area])
        mask = (keep * 255).astype(np.uint8)
    cov = np.count_nonzero(mask) / mask.size
    if cov < 0.002 or cov > 0.45:
        return None
    return mask


def apply_motion_masks(images: list[Path], intel: list[dict], *, max_scenes: int = 5, log=print) -> int:
    """Turn AI-marked motion regions into living-motion masks (source=auto, weaker than painted)."""
    from . import living
    saved, used = 0, set()
    priority = {"fire": 0, "light": 1, "water": 2, "flag": 3, "smoke": 4, "clouds": 5, "foliage": 6}
    order = sorted(range(len(images)), key=lambda i: min([priority[m["effect"]] for m in intel[i].get("motion", [])]
                                                         or [99]))
    for i in order:
        if saved >= max_scenes:
            break
        img, info = images[i], intel[i]
        if not info.get("motion") or living.has_masks(img):
            continue
        bgr = _load_bgr(img, 288, 512)
        if bgr is None:
            continue
        wrote = False
        for m in sorted(info["motion"], key=lambda m: priority[m["effect"]])[:2]:
            mask = region_mask(bgr, m["effect"], m["box"], info.get("faces", []))
            if mask is None:
                continue
            try:
                living.write_mask(img, m["effect"], mask, source="auto")
                wrote = True
            except (OSError, ValueError):
                continue
        if wrote:
            saved += 1
            used.add(i)
    if saved:
        log(f"  AI-marked living motion saved for {saved} scene(s): "
            + ", ".join(f"{i + 1}" for i in sorted(used)))
    return saved
