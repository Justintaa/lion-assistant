"""Finding your folders ("my screenshots", "downloads") and the newest file in one."""
from __future__ import annotations

import os
import re
from typing import Callable

_STANDARD = [("downloads", "Downloads"), ("documents", "Documents"), ("desktop", "Desktop"),
             ("pictures", "Pictures"), ("videos", "Videos"), ("music", "Music")]
_PARTIAL = (".crdownload", ".part", ".tmp", ".download", ".opdownload")

# "open my latest <word>" looks in this folder
LATEST_IN = {"screenshot": "screenshots", "download": "downloads", "picture": "pictures", "photo": "pictures",
             "image": "pictures", "video": "videos", "recording": "videos", "clip": "videos",
             "document": "documents", "file": "downloads", "song": "music"}


def default_folders(home: str | None = None, isdir: Callable[[str], bool] = os.path.isdir) -> dict[str, str]:
    """The usual Windows folders that exist on this PC (including ones OneDrive has moved)."""
    home = home or os.path.expanduser("~")
    found: dict[str, str] = {}
    for name, leaf in _STANDARD:
        for base in (home, os.path.join(home, "OneDrive")):
            path = os.path.join(base, leaf)
            if isdir(path):
                found[name] = path
                break
    candidates = [os.path.join(p, "Screenshots") for p in (found.get("pictures"),) if p]
    candidates += [os.path.join(home, "Pictures", "Screenshots"), os.path.join(home, "OneDrive", "Pictures", "Screenshots")]
    for path in candidates:
        if isdir(path):
            found["screenshots"] = path
            break
    return found


def _squish(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_folder(name: str, folders: dict[str, str]) -> tuple[str | None, str | None]:
    """Match "my downloads", "the downloads folder", "screenshot" to a folder. Returns (name, path) or (None, None)."""
    words = re.sub(r"^(?:my|the)\s+", "", name.strip().lower())
    words = re.sub(r"\s+(?:folder|folders|directory)$", "", words)
    wanted = {_squish(words), _squish(words) + "s", _squish(words).rstrip("s")}
    for key, path in folders.items():
        if _squish(key) in wanted:
            return key, path
    return None, None


def newest_file(folder: str, scandir: Callable = os.scandir) -> str | None:
    """The most recently changed file directly inside `folder` (ignores hidden files and unfinished downloads)."""
    try:
        with scandir(folder) as entries:
            files = [e for e in entries if e.is_file() and not e.name.startswith(".")
                     and not e.name.lower().endswith(_PARTIAL)]
            return max(files, key=lambda e: e.stat().st_mtime).path if files else None
    except OSError:
        return None
