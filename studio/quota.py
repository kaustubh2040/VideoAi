"""Keeps the pipeline inside free-tier limits instead of hammering an API until it refuses.

- Counts requests per model per day (reset at midnight Pacific, like Google's quota) in data/quota.json.
- Spaces requests to respect requests-per-minute.
- When a provider says "daily limit reached", the model is marked exhausted until reset, so later calls
  skip it instantly instead of waiting and retrying.
"""
import datetime as dt
import json
import re
import threading
import time

from .config import DATA

_lock = threading.Lock()
_last_call: dict[str, float] = {}
PATH = DATA / "quota.json"

# Free-tier limits measured in late 2026 (Google no longer publishes them; check AI Studio > Rate limits).
DEFAULT_LIMITS = {
    "gemini-flash-latest": (5, 20),
    "gemini-flash-lite-latest": (15, 500),
    "gemini-3.8-flash-tts": (3, 10),
    "groq": (30, 1000),
    "cloudflare": (300, 100000),
}


def _today() -> str:
    # Google resets free quotas at midnight Pacific time (UTC-8; an hour off during US summer time is fine).
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8)).strftime("%Y-%m-%d")


def _load() -> dict:
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if data.get("day") != _today():
        data = {"day": _today(), "count": {}, "exhausted": []}
    return data


def _save(data: dict):
    PATH.parent.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(data, indent=1), encoding="utf-8")


def limits(cfg: dict, model: str) -> tuple[int, int]:
    custom = (cfg.get("llm", {}).get("limits") or {}).get(model)
    if custom:
        return int(custom[0]), int(custom[1])
    for k, v in DEFAULT_LIMITS.items():
        if k == model:
            return v
    if "lite" in model:
        return 15, 500
    if "tts" in model:
        return 3, 10
    if model.startswith("gemini"):
        return 5, 20
    return 30, 1000


def available(cfg: dict, model: str) -> bool:
    with _lock:
        data = _load()
        rpm, rpd = limits(cfg, model)
        return model not in data["exhausted"] and data["count"].get(model, 0) < rpd


def acquire(cfg: dict, model: str) -> bool:
    """Waits for the per-minute slot and counts the request. False if today's budget is used up."""
    rpm, rpd = limits(cfg, model)
    gap = 60.0 / max(1, rpm) + 0.5
    with _lock:
        data = _load()
        if model in data["exhausted"] or data["count"].get(model, 0) >= rpd:
            return False
        wait = _last_call.get(model, 0) + gap - time.time()
        _last_call[model] = max(time.time(), _last_call.get(model, 0) + gap)
        data["count"][model] = data["count"].get(model, 0) + 1
        _save(data)
    if wait > 0:
        time.sleep(wait)
    return True


def mark_exhausted(model: str):
    with _lock:
        data = _load()
        if model not in data["exhausted"]:
            data["exhausted"].append(model)
        _save(data)


def classify_429(body: str) -> tuple[str, float]:
    """Returns ('day' | 'minute', seconds_to_wait) from a 429 response body."""
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body or "")
    delay = float(m.group(1)) if m else 20.0
    if re.search(r"PerDay|per day|daily|RPD|quota exceeded for metric.*day", body or "", re.I):
        return "day", delay
    return "minute", delay


def summary() -> dict:
    with _lock:
        return _load()
