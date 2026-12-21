"""Finds the games installed in your Steam libraries.

Steam keeps one small file per installed game (steamapps/appmanifest_<id>.acf)
and lists every library folder (you may have several drives) in
steamapps/libraryfolders.vdf. Both use Valve's text format, so we parse that
here with a tiny parser instead of adding a dependency.
"""
from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

# Steam installs helper packages that show up as "games". Hide them.
IGNORED_NAME_PARTS = ("steamworks common redistributables", "steam linux runtime", "proton")

DEFAULT_STEAM_PATHS = (
    r"C:\Program Files (x86)\Steam",
    r"C:\Program Files\Steam",
)


# ---------------------------------------------------------------- VDF parsing
def parse_vdf(text: str) -> dict:
    """Parse Valve's key/value text format into nested dicts (keys lowercased)."""
    raw = re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', text)
    tokens = [("brace", b) if b else ("str", re.sub(r"\\(.)", r"\1", s)) for s, b in raw]

    def parse_block(i: int) -> tuple[dict, int]:
        result: dict = {}
        while i < len(tokens):
            kind, value = tokens[i]
            if kind == "brace":
                if value == "}":
                    return result, i + 1
                i += 1  # stray "{": skip it
                continue
            key = value.lower()
            i += 1
            if i >= len(tokens):
                break
            next_kind, next_value = tokens[i]
            if next_kind == "brace" and next_value == "{":
                child, i = parse_block(i + 1)
                result[key] = child
            elif next_kind == "str":
                result[key] = next_value
                i += 1
        return result, i

    parsed, _ = parse_block(0)
    return parsed


# ------------------------------------------------------------ finding Steam
def find_steam_root(configured: str | None = None) -> Path | None:
    """Locate the Steam folder: config setting, env var, Windows registry, then defaults."""
    candidates: list[str] = []
    if configured:
        candidates.append(configured)
    if os.environ.get("LION_STEAM_PATH"):
        candidates.append(os.environ["LION_STEAM_PATH"])
    try:  # Windows only
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            candidates.append(winreg.QueryValueEx(key, "SteamPath")[0])
    except (ImportError, OSError):
        pass
    candidates.extend(DEFAULT_STEAM_PATHS)

    for candidate in candidates:
        path = Path(candidate)
        if (path / "steamapps").is_dir():
            return path
    return None


def library_folders(steam_root: Path) -> list[Path]:
    """The Steam folder plus every extra library listed in libraryfolders.vdf."""
    folders = [steam_root]
    vdf_path = steam_root / "steamapps" / "libraryfolders.vdf"
    try:
        data = parse_vdf(vdf_path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return folders

    for key, entry in data.get("libraryfolders", {}).items():
        if not key.isdigit():
            continue
        # New format: "0" { "path" "D:\\Games" ... }.  Old format: "1" "D:\\Games"
        path_text = entry.get("path") if isinstance(entry, dict) else entry
        if not path_text:
            continue
        path = Path(path_text)
        if (path / "steamapps").is_dir() and path not in folders:
            folders.append(path)
    return folders


# ----------------------------------------------------------------- scanning
def normalize_name(name: str) -> str:
    """Lowercase, drop trademark symbols and apostrophes, turn punctuation into spaces."""
    name = name.lower()
    for symbol in ("\u2122", "\u00ae", "\u00a9"):
        name = name.replace(symbol, "")
    name = re.sub(r"['\u2019`]", "", name)
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


def scan_steam_library(steam_path: str | None = None) -> dict[str, int]:
    """Return {normalized game name: app id} for every installed Steam game."""
    root = find_steam_root(steam_path)
    if root is None:
        return {}
    games: dict[str, int] = {}
    for folder in library_folders(root):
        for manifest in (folder / "steamapps").glob("appmanifest_*.acf"):
            try:
                state = parse_vdf(manifest.read_text(encoding="utf-8", errors="replace")).get("appstate", {})
                name, app_id = state.get("name", ""), int(state.get("appid", ""))
            except (OSError, ValueError):
                continue
            if not name or any(part in name.lower() for part in IGNORED_NAME_PARTS):
                continue
            games[normalize_name(name)] = app_id
    return games


# ----------------------------------------------------------------- matching
@dataclass
class Match:
    status: str                      # "found", "ambiguous", or "none"
    name: str = ""
    app_id: int = 0
    options: list[str] = field(default_factory=list)


def find_game(target: str, library: dict[str, int]) -> Match:
    """Match what you said ("spider-man", "war frame") to an installed game."""
    wanted = normalize_name(target)
    if not wanted or not library:
        return Match("none")
    if wanted in library:
        return Match("found", wanted, library[wanted])

    # Every word you said appears in the game's title (any order).
    wanted_words = set(wanted.split())
    candidates = sorted((n for n in library if wanted_words <= set(n.split())), key=len)
    if len(candidates) == 1:
        return Match("found", candidates[0], library[candidates[0]])
    if len(candidates) > 1:
        return Match("ambiguous", options=candidates[:5])

    # Close spelling, ignoring spaces: handles "war frame" vs "warframe" and small mishearings.
    squished = {name.replace(" ", ""): name for name in library}
    close = difflib.get_close_matches(wanted.replace(" ", ""), list(squished), n=1, cutoff=0.85)
    if close:
        name = squished[close[0]]
        return Match("found", name, library[name])
    return Match("none")
