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

Opener = Callable[[str], object]
UNKNOWN_LOG = ROOT / "logs" / "unknown_commands.log"


def open_site(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    url = shortcuts.sites.get(cmd.target)
    if not url:
        return f"I don't have a shortcut called '{cmd.target}'. Add it under [sites] in config/shortcuts.toml."
    opener(url)
    return f"Opening {cmd.target}."


def open_steam_game(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    app_id = shortcuts.steam.get(cmd.target)
    if app_id is None:
        return f"I don't know the Steam game '{cmd.target}'. Add its app id under [steam] in config/shortcuts.toml."
    opener(f"steam://rungameid/{app_id}")
    return f"Launching {cmd.target} on Steam."


def web_search(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    template = shortcuts.search.get(cmd.target)
    if not template:
        return f"I can't search '{cmd.target}' yet. Add a URL template under [search] in config/shortcuts.toml."
    opener(template.format(query=quote_plus(cmd.query)))
    return f"Searching {cmd.target} for {cmd.query}."


HANDLERS = {"steam": open_steam_game, "search": web_search, "open": open_site}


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
