"""Paths and settings of the Kids section. Shares only .env keys, the quota counter and the LLM order."""
from __future__ import annotations

import copy
import tomllib
from pathlib import Path

from ..config import ROOT, load_config

KIDS = ROOT / "kids"
OUTPUT = KIDS / "output"
DATA = KIDS / "data"
CAST = KIDS / "cast"
HISTORY = DATA / "history.json"
TOPICS = KIDS / "topics.txt"
EXAMPLE = ROOT / "kids.example.toml"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load(base: dict | None = None) -> dict:
    """Kids settings = defaults from kids.example.toml, overridden by kids/config.toml if present.
    [llm] and [images] provider settings come from the main config so the same keys and models are used."""
    base = base or load_config()
    with open(EXAMPLE, "rb") as f:
        cfg = tomllib.load(f)
    user = KIDS / "config.toml"
    if user.exists():
        with open(user, "rb") as f:
            cfg = _merge(cfg, tomllib.load(f))
    llm = _merge(base.get("llm", {}), cfg.get("llm", {}) or {})
    cfg["llm"] = llm
    img = copy.deepcopy(base.get("images", {}))
    art = cfg.get("art", {})
    img.update({"width": art.get("background_width", 768), "height": art.get("background_height", 1344),
                "vision_check": False})
    cfg["images"] = img
    cfg.setdefault("quality", {})
    over = base.get("_kids_overrides") or {}
    if over.get("age_band") in ("3-5", "4-8", "7-12"):
        cfg["channel"]["age_band"] = over["age_band"]
    if over.get("format") in ("fable", "clever", "adventure", "why", "habit", "bedtime", "mystery", "magic", "journey"):
        cfg["channel"]["formats"] = [over["format"]]
    for p in (OUTPUT, DATA, CAST):
        p.mkdir(parents=True, exist_ok=True)
    return cfg


# v4.7 style: a quiz question with a pause, a "सीख:" line, 10 scenes of 35-80 s. Pure stories are the default now.
CLASSIC = {"quiz": True, "lesson_line": True, "scenes": 10, "target_seconds": 55, "min_seconds": 35, "max_seconds": 80}


def classic(cfg: dict) -> dict:
    """The same settings with the v4.7 quiz-and-lesson story shape (kids/config.toml can set the same keys)."""
    out = copy.deepcopy(cfg)
    out.setdefault("story", {}).update(CLASSIC)
    return out
