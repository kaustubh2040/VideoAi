"""Loads config.toml (falls back to config.example.toml) and secrets from .env / environment."""
import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
DATA = ROOT / "data"


def load_env(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if v and not os.environ.get(k):
            os.environ[k] = v


def load_config() -> dict:
    load_env()
    path = ROOT / "config.toml"
    if not path.exists():
        path = ROOT / "config.example.toml"
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    OUTPUT.mkdir(exist_ok=True)
    DATA.mkdir(exist_ok=True)
    return apply_v5(apply_script(cfg))


def apply_v5(cfg: dict) -> dict:
    """v5.0: "live" was the old default shot pace; an older config.toml gets the newer pace unless
    [shots] upgrade_pace = false says to keep it (v5.2: the calm pace, where pictures hold longer)."""
    sh = cfg.get("shots")
    if isinstance(sh, dict) and str(sh.get("pace", "")).lower() == "live" and sh.get("upgrade_pace", True):
        sh["pace"] = "calm"
    mo = cfg.get("motion")  # the old default depth strength (0.55) was too gentle to notice
    if isinstance(mo, dict) and float(mo.get("parallax_strength", 0.8) or 0) == 0.55 and mo.get("upgrade_parallax", True):
        mo["parallax_strength"] = 0.8
    return cfg


def apply_script(cfg: dict) -> dict:
    """v4.9: [script] sets the length of history videos (50-60 s by default) and the scene count, over the older
    [quality] and [images] values, so a config.toml from an earlier version gets the new length too."""
    sc = cfg.get("script") or {}
    if (cfg.get("llm", {}).get("order") or [""])[0] == "mock":
        return cfg  # practice mode has a short built-in script; its length rules stay as they were
    q = cfg.setdefault("quality", {})
    for key in ("target_seconds", "min_seconds", "max_seconds"):
        if sc.get(key):
            q[key] = sc[key]
    if sc.get("scenes"):
        cfg.setdefault("images", {})["scenes"] = int(sc["scenes"])
    return cfg


def secret(name: str) -> str:
    return os.environ.get(name, "").strip()
