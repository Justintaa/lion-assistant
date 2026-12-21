"""Runs a Command. Each action is its own small function.

`opener` is injected so tests can check what would have been opened
without actually launching anything. Default: webbrowser.open, which on
Windows also handles steam:// links.
"""
from __future__ import annotations

import os
import re
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus

from .closing import Confirmation, close_process, exe_for_app, is_safe_exe, REFUSED_WORDS
from .config import ROOT, Shortcuts
from .router import Command, parse
from .spotify import NotConnected, SpotifyClient, SpotifyError
from .timers import handle_timer
from .steam_scan import find_game, normalize_name, scan_steam_library
from .system import SystemControl

Opener = Callable[[str], object]
UNKNOWN_LOG = ROOT / "logs" / "unknown_commands.log"


def launch_app(command: str) -> None:
    """Start a program on this PC. `command` always comes from your own shortcuts file, never from speech."""
    if hasattr(os, "startfile"):
        try:
            if os.path.isfile(command):
                # Start from the program's own folder: some apps (OBS, for one) fail to find their files otherwise.
                os.startfile(command, cwd=os.path.dirname(command))
            else:
                os.startfile(command)   # links like ms-settings:, and programs on PATH
            return
        except OSError:
            pass
    # Last resort, e.g. command-line launchers like `code`. Output is discarded so a program's
    # startup chatter doesn't fill Lion's window.
    subprocess.Popen(command, shell=True, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _lookup(table: dict, name: str):
    """Find `name` in a shortcuts table, ignoring case, spaces and punctuation ("vscode" matches "vs code")."""
    squished = normalize_name(name).replace(" ", "")
    for key, value in table.items():
        if normalize_name(key).replace(" ", "") == squished:
            return key, value
    return None, None


def open_target(cmd: Command, shortcuts: Shortcuts, opener: Opener,
                launcher: Callable[[str], object] = launch_app, log_path: Path = UNKNOWN_LOG) -> str:
    """"open X": a program from [apps], then a website from [sites], then an installed Steam game."""
    key, command = _lookup(shortcuts.apps, cmd.target)
    if command:
        try:
            launcher(command)
        except Exception as error:
            return f"I couldn't start {key}: {error}. Check its path under [apps] in config/shortcuts.toml."
        return f"Opening {key}."

    key, url = _lookup(shortcuts.sites, cmd.target)
    if url:
        opener(url)
        return f"Opening {key}."

    match = find_game(cmd.target, shortcuts.steam_library)
    if match.status == "found":
        opener(f"steam://rungameid/{match.app_id}")
        return f"Launching {match.name} on Steam."
    if match.status == "ambiguous":
        return f"Which one did you mean? {', '.join(match.options)}. Try saying more of the name."

    # "open my downloads and my files": try each part on its own (only after the whole name failed,
    # so a game called "Plants and Zombies" still works).
    parts = [part.strip() for part in re.split(r"\s+and\s+", cmd.target) if part.strip()]
    if len(parts) > 1:
        return " ".join(open_target(Command("open", part), shortcuts, opener, launcher, log_path) for part in parts)

    log_unknown(f"open {cmd.target}", log_path)
    return (f"I don't have a shortcut called '{cmd.target}'. Add it under [apps] or [sites] in "
            "config/shortcuts.toml. I saved it so you can teach me.")


def open_site(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    """Kept for compatibility; open_target is what "open X" uses now."""
    return open_target(cmd, shortcuts, opener)


def run_system(cmd: Command, system: SystemControl) -> str:
    try:
        if cmd.target == "set_volume":
            return system.set_volume(int(cmd.query))
        return getattr(system, cmd.target)()
    except OSError:
        return "I can only do that on Windows."
    except Exception as error:
        return f"That didn't work: {error}"


def play_on_spotify(cmd: Command, shortcuts: Shortcuts, opener: Opener, spotify=None) -> str:
    """"play X on Spotify" plays it if Spotify is connected; otherwise (and for "search X") it opens Spotify's search."""
    def search_page() -> None:
        opener(f"spotify:search:{quote_plus(cmd.query)}")

    if cmd.target != "play" or not (spotify or shortcuts.spotify_client_id):
        search_page()
        return f"Searching Spotify for {cmd.query}. Press play when it opens."
    client = spotify or SpotifyClient(shortcuts.spotify_client_id)
    try:
        return client.play(cmd.query, opener)
    except NotConnected:
        search_page()
        return f"Spotify isn't connected yet, so I searched for {cmd.query} instead. Run the Spotify login once to fix that."
    except SpotifyError as error:
        return str(error)


def close_app(cmd: Command, shortcuts: Shortcuts, confirm: Confirmation, closer=close_process) -> str:
    name = cmd.target.strip()
    bare = re.sub(r"^(?:the|my)\s+", "", name)               # "close my files" can mean an app called "my files"
    if name in REFUSED_WORDS or bare in REFUSED_WORDS:
        return "I won't close that by voice. Tell me one app by name."
    key, command = _lookup(shortcuts.apps, name)
    if not key:
        key, command = _lookup(shortcuts.apps, bare)
    if not key:
        return f"I only close apps from your shortcuts list, and I don't have one called {bare}."
    exe = exe_for_app(command)
    if not exe or not is_safe_exe(exe):
        return f"I'm not sure how to close {key} safely, so I won't."
    return confirm.ask(f"Close {key}?", on_yes=lambda: closer(exe, key), on_no=f"Okay, leaving {key} open.")


def show_help(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    def names(table) -> str:
        return ", ".join(sorted(table)) or "none yet"

    return (f"Apps: {names(shortcuts.apps)}. Sites: {names(shortcuts.sites)}. "
            f"Search on: {names(shortcuts.search)}. Steam games found: {len(shortcuts.steam_library)}. "
            "Say 'open <name>', 'search <thing> on <site>', 'open <game> on steam', 'volume up', "
            "'set volume to 40', 'mute', 'pause', 'next song', 'lock the computer', 'take a screenshot', "
            "'show desktop', 'what time is it', 'set a timer for 5 minutes', 'wake me up at 7 AM', "
            "'remind me to call mom at 5 PM', 'what timers do I have', 'play <song> on Spotify', 'close <app>', or just ask a question and I'll Google it.")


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


def google_search(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    """Anything Lion doesn't have a command for but that sounds like a question: show it in Google."""
    template = shortcuts.search.get("google") or "https://www.google.com/search?q={query}"
    opener(template.format(query=quote_plus(cmd.query)))
    return f"Searching Google for {cmd.query}."


DEFAULT_CONFIRM = Confirmation()
HANDLERS = {"google": google_search, "help": show_help, "scan": rescan_games, "steam": open_steam_game, "search": web_search, "open": open_target}


def log_unknown(text: str, log_path: Path = UNKNOWN_LOG) -> None:
    """Remember what Lion couldn't do, so you can teach it next time."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{text}\n")


def handle(text: str, shortcuts: Shortcuts, opener: Opener = webbrowser.open,
           log_path: Path = UNKNOWN_LOG, launcher: Callable[[str], object] = launch_app,
           system: SystemControl | None = None, scheduler=None, confirm: Confirmation | None = None,
           closer=close_process, spotify=None) -> str:
    confirm = confirm or DEFAULT_CONFIRM
    answer = confirm.answer(text)          # a waiting "Close Spotify?" gets first look at what you said
    if answer is not None:
        return answer
    cmd = parse(text)
    if cmd is None:
        log_unknown(text, log_path)
        return "Sorry, I don't know how to do that yet. I saved it so you can teach me."
    if cmd.kind == "system":
        return run_system(cmd, system or SystemControl())
    if cmd.kind == "timer":
        from .timers import default_scheduler
        return handle_timer(cmd, scheduler or default_scheduler())
    if cmd.kind == "spotify":
        return play_on_spotify(cmd, shortcuts, opener, spotify)
    if cmd.kind == "close":
        return close_app(cmd, shortcuts, confirm, closer)
    if cmd.kind == "open":
        return open_target(cmd, shortcuts, opener, launcher, log_path)
    return HANDLERS[cmd.kind](cmd, shortcuts, opener)
