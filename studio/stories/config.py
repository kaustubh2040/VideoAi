"""Paths and settings of the young adult stories section. Shares only .env keys, the quota counter and the LLM order."""
from __future__ import annotations

import copy
import tomllib

from ..config import ROOT, load_config

HOME = ROOT / "stories"
OUTPUT = HOME / "output"
DATA = HOME / "data"
HISTORY = DATA / "history.json"
TOPICS = HOME / "topics.txt"
EXAMPLE = ROOT / "stories.example.toml"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load(base: dict | None = None) -> dict:
    """Defaults from stories.example.toml, overridden by stories/config.toml if present. [llm] and [images]
    provider settings come from the main config so the same keys and models are used."""
    base = base or load_config()
    with open(EXAMPLE, "rb") as f:
        cfg = tomllib.load(f)
    user = HOME / "config.toml"
    if user.exists():
        with open(user, "rb") as f:
            cfg = _merge(cfg, tomllib.load(f))
    cfg["llm"] = _merge(base.get("llm", {}), cfg.get("llm", {}) or {})
    img = copy.deepcopy(base.get("images", {}))
    pc = cfg.get("pictures", {})
    img.update({"width": pc.get("width", 768), "height": pc.get("height", 1344), "vision_check": False})
    cfg["images"] = img
    # v5.0: the depth camera uses the history section's motion settings unless stories/config.toml sets its own
    cfg["motion"] = _merge(copy.deepcopy(base.get("motion", {}) or {}), cfg.get("motion", {}) or {})
    over = base.get("_stories_overrides") or {}
    if over.get("genre") in cfg["channel"].get("genres", []):
        cfg["channel"]["genres"] = [over["genre"]]
    for p in (OUTPUT, DATA):
        p.mkdir(parents=True, exist_ok=True)
    return cfg
