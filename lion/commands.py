"""Runs a Command. Each action is its own small function.

`opener` is injected so tests can check what would have been opened
without actually launching anything. Default: webbrowser.open, which on
Windows also handles steam:// links.
"""
from __future__ import annotations

import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus

from .config import ROOT, Shortcuts
from .router import Command, parse
from .steam_scan import find_game, normalize_name, scan_steam_library

Opener = Callable[[str], object]
UNKNOWN_LOG = ROOT / "logs" / "unknown_commands.log"


def open_site(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    url = shortcuts.sites.get(cmd.target)
    if not url:
        return f"I don't have a shortcut called '{cmd.target}'. Add it under [sites] in config/shortcuts.toml."
    opener(url)
    return f"Opening {cmd.target}."


def open_steam_game(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    wanted = normalize_name(cmd.target)

    # 1) Your own shortcuts.toml entries always win (handy for nicknames like "cs2").
    manual = {normalize_name(name): app_id for name, app_id in shortcuts.steam.items()}
    if wanted in manual:
        opener(f"steam://rungameid/{manual[wanted]}")
        return f"Launching {cmd.target} on Steam."

    # 2) Otherwise look through the games found on this PC.
    match = find_game(cmd.target, shortcuts.steam_library)
    if match.status == "found":
        opener(f"steam://rungameid/{match.app_id}")
        return f"Launching {match.name} on Steam."
    if match.status == "ambiguous":
        return f"Which one did you mean? {', '.join(match.options)}. Try saying more of the name."
    return (f"I couldn't find '{cmd.target}' in your Steam library. If it's installed, say 'rescan games'. "
            "You can also add a nickname under [steam] in config/shortcuts.toml.")


def rescan_games(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    shortcuts.steam_library = scan_steam_library(shortcuts.steam_path)
    count = len(shortcuts.steam_library)
    if count == 0:
        return ("I couldn't find any Steam games. Is Steam installed? "
                "You can set steam_path under [settings] in config/shortcuts.toml.")
    return f"Found {count} Steam games."


def web_search(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    template = shortcuts.search.get(cmd.target)
    if not template:
        return f"I can't search '{cmd.target}' yet. Add a URL template under [search] in config/shortcuts.toml."
    opener(template.format(query=quote_plus(cmd.query)))
    return f"Searching {cmd.target} for {cmd.query}."


HANDLERS = {"scan": rescan_games, "steam": open_steam_game, "search": web_search, "open": open_site}


def log_unknown(text: str, log_path: Path = UNKNOWN_LOG) -> None:
    """Remember what Lion couldn't do, so you can teach it next time."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{text}\n")


def handle(text: str, shortcuts: Shortcuts, opener: Opener = webbrowser.open,
           log_path: Path = UNKNOWN_LOG) -> str:
    cmd = parse(text)
    if cmd is None:
        log_unknown(text, log_path)
        return "Sorry, I don't know how to do that yet. I saved it so you can teach me."
    return HANDLERS[cmd.kind](cmd, shortcuts, opener)
