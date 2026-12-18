"""Pluggable image providers with fallback, plus per-image quality checks.

Free: Cloudflare Workers AI FLUX.2 [klein] (10,000 free neurons/day, roughly 45 images at 896x1600),
      ComfyUI on your own PC (FLUX/SDXL; needs an NVIDIA GPU, see README).
Paid, optional: OpenAI image models.
"""
import base64
import io
import json
import random
import time
import uuid
from pathlib import Path

import requests
from PIL import Image, ImageFilter, ImageStat

from . import youtube_ready
from .config import ROOT, secret


class ImageError(RuntimeError):
    pass


class ImagesUsedUp(ImageError):
    """Cloudflare's free picture allowance for today is used up (it resets at 00:00 UTC, 5:30 AM in India)."""


USED_UP_MSG = ("Cloudflare's free picture allowance for today is used up. It resets at 5:30 AM India time "
               "(00:00 UTC). Nothing else was spent: press AUTO again after that")


def _used_up_file() -> Path:
    from .config import DATA
    return DATA / "images_used_up.txt"


def _utc_day() -> str:
    import datetime as dt
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def mark_used_up():
    try:
        _used_up_file().parent.mkdir(exist_ok=True)
        _used_up_file().write_text(_utc_day(), encoding="utf-8")
    except OSError:
        pass


def used_up_today() -> bool:
    try:
        return _used_up_file().read_text(encoding="utf-8").strip() == _utc_day()
    except OSError:
        return False


def preflight(cfg, log=print):
    """v4.4.2: before any AI call is spent on a script, make sure today's pictures can still be made.
    Costs one tiny 256x256 picture (a few of the 10,000 daily neurons). Raises ImagesUsedUp."""
    order = cfg["images"].get("order", list(PROVIDERS))
    if not order or order[0] != "cloudflare" or not cfg["images"].get("preflight", True):
        return
    if used_up_today() and len(order) == 1:
        raise ImagesUsedUp(USED_UP_MSG)
    try:
        if _cloudflare(cfg, "a small clay pot on a wooden table, soft daylight", 256, 256, 7, None) is not None:
            log("  pictures: Cloudflare is available")
    except ImagesUsedUp:
        if len(order) == 1:
            raise
        log("  ! Cloudflare pictures used up today; the next picture provider will be used")
    except Exception as exc:  # a network blip is not a reason to stop; the real run will retry
        log(f"  ! picture check skipped: {str(exc)[:120]}")


def _bytes_from_response(r: requests.Response) -> bytes:
    ctype = r.headers.get("content-type", "")
    if ctype.startswith("image/"):
        return r.content
    data = r.json()
    if not data.get("success", True):
        raise ImageError(str(data.get("errors"))[:300])
    res = data.get("result", data)
    b64 = res.get("image") if isinstance(res, dict) else None
    if not b64:
        raise ImageError(f"No image in response: {str(data)[:300]}")
    return base64.b64decode(b64)


def _cloudflare(cfg, prompt, w, h, seed, ref: Path | None):
    acct, token = secret("CLOUDFLARE_ACCOUNT_ID"), secret("CLOUDFLARE_API_TOKEN")
    if not (acct and token):
        return None
    model = cfg["images"].get("cloudflare_model", "@cf/black-forest-labs/flux-2-klein-4b")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"
    headers = {"Authorization": f"Bearer {token}"}
    if "flux-2" in model:
        fields = {"prompt": (None, prompt), "width": (None, str(w)), "height": (None, str(h)),
                  "seed": (None, str(seed))}
        refs = [r for r in (ref if isinstance(ref, (list, tuple)) else [ref]) if r and Path(r).exists()]
        for n, r in enumerate(refs[:3]):  # v5.2: one reference per person (main character, famous faces)
            im = Image.open(r).convert("RGB")
            im.thumbnail((500, 500))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=92)
            fields[f"input_image_{n}"] = (f"ref{n}.jpg", buf.getvalue(), "image/jpeg")
        r = requests.post(url, headers=headers, files=fields, timeout=180)
    else:  # flux-1-schnell and other JSON models (square output)
        r = requests.post(url, headers=headers, json={"prompt": prompt, "steps": 8, "seed": seed}, timeout=180)
    if r.status_code == 429:
        mark_used_up()
        raise ImagesUsedUp("Cloudflare daily free neurons used up (429)")
    if r.status_code >= 400:
        raise ImageError(f"Cloudflare HTTP {r.status_code}: {r.text[:300]}")
    return _bytes_from_response(r)


def _comfyui(cfg, prompt, w, h, seed, ref):
    url = cfg["images"].get("comfyui_url", "http://127.0.0.1:8188").rstrip("/")
    wf_path = ROOT / cfg["images"].get("comfyui_workflow", "workflows/comfyui_api_workflow.json")
    if not wf_path.exists():
        return None
    try:
        requests.get(url + "/system_stats", timeout=3).raise_for_status()
    except Exception:
        return None
    raw = wf_path.read_text(encoding="utf-8")
    raw = (raw.replace("%PROMPT%", json.dumps(prompt)[1:-1]).replace('"%SEED%"', str(seed))
              .replace('"%WIDTH%"', str(w)).replace('"%HEIGHT%"', str(h)))
    wf = json.loads(raw)
    client_id = uuid.uuid4().hex
    pid = requests.post(url + "/prompt", json={"prompt": wf, "client_id": client_id}, timeout=30).json()["prompt_id"]
    for _ in range(900):  # up to 15 minutes on slow GPUs
        time.sleep(1)
        hist = requests.get(f"{url}/history/{pid}", timeout=30).json()
        if pid in hist:
            for node in hist[pid].get("outputs", {}).values():
                for img in node.get("images", []):
                    return requests.get(url + "/view", params=img, timeout=60).content
            raise ImageError("ComfyUI finished without an image output")
    raise ImageError("ComfyUI timed out")


def _openai(cfg, prompt, w, h, seed, ref):
    key = secret("OPENAI_API_KEY")
    if not key:
        return None
    r = requests.post("https://api.openai.com/v1/images/generations",
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": cfg["images"].get("openai_model", "gpt-image-1"), "prompt": prompt,
                            "size": "1024x1536", "quality": "high", "n": 1}, timeout=300)
    if r.status_code >= 400:
        raise ImageError(f"OpenAI HTTP {r.status_code}: {r.text[:300]}")
    return base64.b64decode(r.json()["data"][0]["b64_json"])


PROVIDERS = {"cloudflare": _cloudflare, "comfyui": _comfyui, "openai": _openai}


# ---------------------------------------------------------------- quality
def average_hash(im: Image.Image) -> int:
    g = im.convert("L").resize((8, 8), Image.LANCZOS)
    px = list(g.getdata())
    avg = sum(px) / 64
    return sum(1 << i for i, p in enumerate(px) if p > avg)


MARK_ADDON = """

ALSO, in the same JSON, mark the picture for the shot director (it illustrates this narration line:
{narration}). Boxes as box_2d [ymin, xmin, ymax, xmax] normalised 0-1000. Add these keys:
"subject": {{"label": "2-4 English words", "box_2d": [..]}}, "focus": [{{"label": "...", "box_2d": [..]}}] (at most
2 details worth a close-up, never the whole picture), "faces": [[..]], "motion": [{{"effect":
"fire|water|clouds|smoke|flag|light|foliage", "box_2d": [..]}}] (only things that physically move; never people,
horses, hands or weapons; [] when none), "text_zone": "top|middle|bottom" (band with the least important
content), "mood": "calm|tense|dramatic|somber|triumphant"."""


def vision_issues(cfg, path: Path, prompt: str, narration: str = "") -> list[str]:
    """Free Gemini vision check: modern objects in a historical scene, text, deformities, wrong content.
    v4.4: with the narration line, the same request also marks subject, faces, close-up details and moving
    parts for the shot director, so scene_intel needs no second vision call for this image."""
    if not cfg["images"].get("vision_check", True):
        return ["vision-unverified: checker disabled"]
    if not secret("GEMINI_API_KEY"):
        return ["vision-unverified: Gemini credential missing"]
    try:
        im = Image.open(path).convert("RGB")
        im.thumbnail((640, 640))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        q = ("You are a strict photo editor for a history documentary. The image was generated for this description:\n"
             f"{prompt[:1200]}\n\nCheck for: (1) anachronisms or modern objects (phones, screens, phone frames, cars, "
             "plastic, modern clothing, glasses, wristwatches, motor boats, steamships or white modern hulls before 1800, "
             "uniforms, wigs or flags from a different century or country than described) when the scene is historical; "
             "(1b) wrong geography (ocean surf when the description says river, snow in a desert); "
             "(1c) a statue, idol, bronze relief or garlanded murti when the description is about a living person; "
             "(1d) headgear, helmets or armour from another army or region (e.g. East-Asian conical straw hats on "
             "Indian or British soldiers), modern multi-storey concrete buildings, power lines or modern artillery; "
             "(2) any text, letters, "
             "logos, watermarks or UI elements, especially smartphone screenshots or chat bubbles; "
             "(3) deformed faces, hands, extra limbs or broken anatomy; (4) fantasy castles, "
             "physically implausible buildings, fake stone inscriptions, or modern architecture; "
             "(5) major mismatch to the described period and scene; " + youtube_ready.IMAGE_CHECK +
             " Be strict on obvious violations. "
             'Return JSON only: {"ok": true/false, "problems": ["short description"]}')
        mark = bool(narration) and cfg.get("intel", {}).get("ai_vision", True) and \
            cfg.get("intel", {}).get("merge_vision", True)
        if mark:
            q += MARK_ADDON.format(narration=narration[:400])
        from . import quota
        model = cfg["llm"].get("gemini_lite_model", "gemini-flash-lite-latest")  # 500/day: keep Flash for writing
        if not quota.acquire(cfg, model):
            return ["vision-unverified: free quota exhausted"]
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
            return [f"vision-unverified: HTTP {r.status_code}"]
        cand = (r.json().get("candidates") or [{}])[0]
        text = "".join(p_.get("text", "") for p_ in cand.get("content", {}).get("parts", []))
        data = json.loads(text[text.find("{"):text.rfind("}") + 1])
        if mark and data.get("ok", True) and isinstance(data.get("subject"), dict):
            try:
                from . import scene_intel
                scene_intel.store_ai(path, data)
            except Exception:
                pass
        return [] if data.get("ok", True) else [f"vision: {p_}" for p_ in data.get("problems", [])][:3] or ["vision: rejected"]
    except Exception as exc:
        return [f"vision-unverified: {type(exc).__name__}"]


def image_issues(path: Path, seen_hashes: list[int], dup_threshold: int = 8) -> list[str]:
    im = Image.open(path).convert("RGB")
    issues = []
    if min(im.size) < 512:
        issues.append(f"too small {im.size}")
    stat = ImageStat.Stat(im.convert("L"))
    if stat.stddev[0] < 12:
        issues.append("flat or blank image")
    if stat.mean[0] < 12:
        issues.append("almost black")
    edges = ImageStat.Stat(im.convert("L").resize((512, int(512 * im.height / im.width))).filter(ImageFilter.FIND_EDGES))
    if edges.mean[0] < 3:
        issues.append("very blurry / no detail")
    h = average_hash(im)
    if any(bin(h ^ s_).count("1") <= dup_threshold for s_ in seen_hashes):
        issues.append("near-duplicate of another scene")
    else:
        seen_hashes.append(h)
    return issues


def generate(cfg, prompt: str, out: Path, ref: Path | None = None, seen_hashes=None, log=print,
             seed: int | None = None, narration: str = "") -> dict:
    """Generate one image with fallback and retries. Returns metadata.
    v4.0: a fixed `seed` is used for the first try, so the main character keeps one face across scenes
    (same character sheet + same seed); retries use fresh seeds."""
    seen_hashes = seen_hashes if seen_hashes is not None else []
    w, h = int(cfg["images"].get("width", 896)), int(cfg["images"].get("height", 1600))
    errors = []
    for name in cfg["images"].get("order", list(PROVIDERS)):
        if name == "mock":
            from . import mock
            mock.image(prompt, out, w, h)
            seen_hashes.append(average_hash(Image.open(out)))
            return {"provider": "mock", "issues": []}
        fn = PROVIDERS.get(name)
        if not fn:
            continue
        for attempt in range(3):
            try_seed = seed if (seed and attempt == 0) else random.randint(1, 2**31 - 1)
            try:
                one_ref = ref[0] if isinstance(ref, (list, tuple)) and ref else (None if isinstance(ref, (list, tuple)) else ref)
                data = fn(cfg, prompt, w, h, try_seed, ref if name == "cloudflare" else one_ref)
                if data is None:
                    break
                Image.open(io.BytesIO(data)).convert("RGB").save(out, "PNG")
                issues = image_issues(out, seen_hashes, int(cfg["images"].get("duplicate_threshold", 8)))
                if not issues:
                    issues = vision_issues(cfg, out, prompt, narration)
                if not issues or all(i.startswith("vision-unverified:") for i in issues):
                    return {"provider": name, "seed": try_seed, "issues": issues}
                if attempt == 2:
                    return {"provider": name, "seed": try_seed, "issues": issues}  # flagged for mandatory review
                log(f"  ! image rejected ({'; '.join(issues)[:200]}), regenerating")
                errors.append(f"{name}: {issues}")
                if any("duplicate" in i for i in issues):
                    ref = None  # the reference image was being copied: try without it
            except Exception as e:
                errors.append(f"{name}: {e}")
                log(f"  ! {name} image failed: {str(e)[:160]}")
                if "used up" in str(e):
                    break
                time.sleep(3)
    if out.exists():
        return {"provider": "best-effort", "issues": errors[-1:]}
    if errors and all("used up" in e for e in errors):
        raise ImagesUsedUp(USED_UP_MSG.replace("Nothing else was spent: press AUTO again after that",
                                               "The script and finished pictures are kept: resume this topic then"))
    raise ImageError("No image provider worked. Add Cloudflare keys in .env or start ComfyUI.\n" + "\n".join(errors[-6:]))
