"""v5.2: one folder per Windows user that lives OUTSIDE the app folder.

A new zip from GitHub is a fresh app folder, so anything kept inside it (the YouTube sign-in, the face
library) was lost on every update. This folder is kept across updates and is never inside the git repo, so no
key or token can ever be pushed by mistake.

Windows: %LOCALAPPDATA%\\LocalShortsStudio   macOS: ~/Library/Application Support/LocalShortsStudio
Linux: ~/.local/share/LocalShortsStudio       Override: set LSS_USER_DATA to any folder.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def root() -> Path:
    env = os.environ.get("LSS_USER_DATA", "").strip()
    if env:
        base = Path(env)
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "LocalShortsStudio"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "LocalShortsStudio"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "LocalShortsStudio"
    return base


def folder(name: str) -> Path:
    p = root() / name
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return p


def keep(old: Path, new: Path) -> Path:
    """Copy a file that only exists in the old (inside-the-app) place to the kept place. The old file stays,
    so an older version of the app still works. Returns the path to use: the kept one when it exists."""
    try:
        if old.exists() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, new)
    except OSError:
        return old if old.exists() else new
    return new if new.exists() else old
