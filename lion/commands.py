"""Runs a Command. Each action is its own small function.

`opener` is injected so tests can check what would have been opened
without actually launching anything. Default: webbrowser.open, which on
Windows also handles steam:// links.
"""
from __future__ import annotations

import os
import random
import re
import subprocess
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import quote_plus

from .folders import LATEST_IN, find_folder, newest_file
from .system import BROWSERS
from .closing import Confirmation, REFUSED_WORDS, close_process, exe_for_app, full, is_safe_exe
from .config import ROOT, Shortcuts
from .router import Command, normalize, parse, web_address
from .weather import WeatherClient, WeatherError
from .spotify import NotConnected, SpotifyClient, SpotifyError
from .timers import handle_timer
from .steam_scan import find_game, normalize_name, scan_steam_library
from .system import SystemControl

Opener = Callable[[str], object]
UNKNOWN_LOG = ROOT / "logs" / "unknown_commands.log"


def _quoted(text: str) -> str:
    return f'"{text}"' if " " in text and not text.startswith('"') else text


def launch_app(command: str, args: str | None = None) -> None:
    """Start a program on this PC. `command` and `args` come from your own shortcuts file, never from speech."""
    if args and '"' in args:
        raise ValueError("arguments can't contain quotation marks")
    if hasattr(os, "startfile"):
        try:
            options = {"cwd": os.path.dirname(command)} if os.path.isfile(command) else {}
            if args:
                os.startfile(command, arguments=args, **options)
            elif options:
                # Start from the program's own folder: some apps (OBS, for one) fail to find their files otherwise.
                os.startfile(command, **options)
            else:
                os.startfile(command)   # links like ms-settings:, folders, and programs on PATH
            return
        except OSError:
            pass
    # Last resort, e.g. command-line launchers like `code`. Output is discarded so a program's
    # startup chatter doesn't fill Lion's window.
    line = _quoted(command) + (f" {_quoted(args)}" if args else "")
    subprocess.Popen(line, shell=True, stdin=subprocess.DEVNULL,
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

    key, path = find_folder(cmd.target, shortcuts.folders)
    if path:
        try:
            launcher(path)
        except Exception as error:
            return f"I couldn't open the {key} folder: {error}"
        return f"Opening {key}."

    address = web_address(cmd.target)
    if address:                                                # a web address Lion has no shortcut for: Google it
        opener(_google_url(shortcuts, address))
        return f"Searching Google for {address}."

    app = find_game(cmd.target, shortcuts.app_library)

    if app.status == "found":
        launcher("shell:AppsFolder\\" + app.app_id) 
        return f"Opening {app.name}."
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

    if cmd.target.startswith(("the ", "my ")):
        shorter = cmd.target[cmd.target.index(" ") + 1:]
        return open_target(Command("open", shorter), shortcuts, opener, launcher, log_path)
    
    log_unknown(f"open {cmd.target}", log_path)
    return (f"I don't have a shortcut called '{cmd.target}'. Add it under [apps] or [sites] in "
            "config/shortcuts.toml. I saved it so you can teach me.")


def _google_url(shortcuts: Shortcuts, query: str) -> str:
    template = shortcuts.search.get("google") or "https://www.google.com/search?q={query}"
    return template.format(query=quote_plus(query))


def _is_browser(key: str, command: str) -> bool:
    exe = (exe_for_app(command) or "").lower()
    return exe in BROWSERS or any(name in key for name in ("opera", "chrome", "edge", "firefox", "brave", "vivaldi"))


def _private_flag(key: str, command: str) -> str:
    name = f"{key} {exe_for_app(command) or command}".lower()
    if "opera" in name:
        return "--private"
    if "edge" in name:
        return "--inprivate"
    if "firefox" in name:
        return "-private-window"
    return "--incognito"               # Chrome, Brave, Vivaldi


_FILE_MANAGERS = {"explorer", "explorer.exe"}
_FILE_MANAGER_NAMES = {"my files", "file explorer", "files", "explorer", "windows explorer"}


def open_in(cmd: Command, shortcuts: Shortcuts, opener: Opener,
            launcher: Callable = launch_app, log_path: Path = UNKNOWN_LOG) -> str:
    """"open gmail on opera", "open my screenshots from my files", "open a new tab on opera"."""
    app_name = re.sub(r"^(?:my|the)\s+", "", cmd.query.strip())
    app_key, app_command = _lookup(shortcuts.apps, cmd.query)
    if not app_command:
        app_key, app_command = _lookup(shortcuts.apps, app_name)
    if not app_command and app_name.lower() == "google":       # "open example.tv on google"
        site_key, url = _lookup(shortcuts.sites, cmd.target)
        if url:
            opener(url)
            return f"Opening {site_key}."
        shown = web_address(cmd.target) or cmd.target
        opener(_google_url(shortcuts, shown))
        return f"Searching Google for {shown}."
    if not app_command:
        log_unknown(f"open {cmd.target} in {cmd.query}", log_path)
        return f"I don't have an app called {app_name}. Add it under [apps] in config/shortcuts.toml."

    try:
        if re.fullmatch(r"(?:an? )?(?:new )?(?:private|incognito|in private)(?: (?:tab|window))?", cmd.target.strip()):
            if not _is_browser(app_key, app_command):
                return f"{app_key} doesn't have private windows."
            launcher(app_command, _private_flag(app_key, app_command))
            return f"Opening a private window in {app_key}."
        if re.fullmatch(r"(?:an? )?new (?:tab|window)", cmd.target.strip()):
            launcher(app_command)
            return f"Opening a new window in {app_key}."

        manager = app_command.lower() in _FILE_MANAGERS or app_key in _FILE_MANAGER_NAMES
        if manager:
            folder_key, path = find_folder(cmd.target, shortcuts.folders)
            if path:
                launcher(path)
                return f"Opening {folder_key} in {app_key}."
            log_unknown(f"open {cmd.target} in {cmd.query}", log_path)
            return f"I don't know a folder called {cmd.target}. Add it under [folders] in config/shortcuts.toml."

        site_key, url = _lookup(shortcuts.sites, cmd.target)
        if url and url.startswith(("http://", "https://")):
            launcher(app_command, url)
            return f"Opening {site_key} in {app_key}."
        if _is_browser(app_key, app_command):                 # don't know the site: let Google find it
            shown = web_address(cmd.target) or cmd.target
            launcher(app_command, _google_url(shortcuts, shown))
            return f"Searching Google for {shown} in {app_key}."
    except Exception as error:
        return f"I couldn't do that in {app_key}: {error}"
    log_unknown(f"open {cmd.target} in {cmd.query}", log_path)
    return f"I don't have a site called {cmd.target}. Add it under [sites] in config/shortcuts.toml."


def open_latest(cmd: Command, shortcuts: Shortcuts, opener: Opener, launcher: Callable = launch_app,
                newest: Callable[[str], str | None] = newest_file) -> str:
    """"open my latest screenshot": the newest file in the matching folder, in its normal program."""
    word = cmd.target.strip().lower()
    noun = word[:-1] if word.endswith("s") and word[:-1] in LATEST_IN else word
    noun = re.sub(r"^(?:my|the)\s+", "", noun)
    folder_name = LATEST_IN.get(noun)
    if not folder_name:
        return f"I don't know what your latest {cmd.target} would be. Try screenshot, download, picture or video."
    key, folder = find_folder(folder_name, shortcuts.folders)
    if not folder:
        return f"I couldn't find your {folder_name} folder. Add it under [folders] in config/shortcuts.toml."
    path = newest(folder)
    if not path:
        return f"There's nothing in your {key} folder yet."
    try:
        launcher(path)
    except Exception as error:
        return f"I couldn't open it: {error}"
    return f"Opening your latest {noun}."


def run_routine(cmd: Command, shortcuts: Shortcuts, run_step: Callable[[str], str]) -> str:
    """"run my gaming routine": every step is just a normal command, one after another."""
    squished = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())            # noqa: E731
    name = next((n for n in shortcuts.routines if squished(n) == squished(cmd.target)), None)
    if name is None:
        known = ", ".join(sorted(shortcuts.routines)) or "none yet"
        return f"I don't have a routine called {cmd.target}. Routines: {known}. Add them under [routines] in config/shortcuts.toml."
    results = [run_step(step) for step in shortcuts.routines[name]]
    return f"Starting your {name} routine. " + " ".join(results)


def open_site(cmd: Command, shortcuts: Shortcuts, opener: Opener) -> str:
    """Kept for compatibility; open_target is what "open X" uses now."""
    return open_target(cmd, shortcuts, opener)


def run_system(cmd: Command, system: SystemControl) -> str:
    try:
        if cmd.target == "set_volume":
            return system.set_volume(int(cmd.query))
        if cmd.target in ("volume_up_by", "volume_down_by"):
            return system.change_volume(int(cmd.query) * (1 if cmd.target == "volume_up_by" else -1))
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


class LastReply:
    """What Lion said last, for "say that again"."""

    def __init__(self):
        self.value: str | None = None


DEFAULT_LAST = LastReply()


def weather_report(cmd: Command, shortcuts: Shortcuts, opener: Opener, weather=None) -> str:
    """Spoken weather if a city is set (and the service answers); otherwise Google's weather page."""
    def google(note: str) -> str:
        template = shortcuts.search.get("google") or "https://www.google.com/search?q={query}"
        opener(template.format(query=quote_plus("weather " + (shortcuts.weather_city or ""))))
        return note

    if not (weather or shortcuts.weather_city):
        return google("Opening the weather on Google. Set weather_city in your settings and I'll say it out loud instead.")
    client = weather or WeatherClient(shortcuts.weather_city, shortcuts.weather_region, shortcuts.weather_units)
    try:
        return full(client.report(cmd.target, cmd.query or "rain"))
    except WeatherError as error:
        return google(f"{error} I opened Google's weather instead.")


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
            "'remind me to call mom at 5 PM', 'what timers do I have', 'play <song> on Spotify', 'close <app>', 'open gmail on opera', 'open my screenshots from my files', 'open my latest download', 'run my gaming routine', 'what's the weather', 'next tab', 'say that again', or just ask a question and I'll Google it.")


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


DISMISS_REPLIES = ("Okay.", "Alright.", "No problem.", "Sure thing.", "Got it.")


def dismiss(cmd: Command, shortcuts: Shortcuts, opener: Opener, chooser: Callable = random.choice) -> str:
    """"Never mind" / "forget it": a short, friendly okay. Lion then goes back to waiting for its name."""
    return chooser(DISMISS_REPLIES)


DEFAULT_CONFIRM = Confirmation()
HANDLERS = {"dismiss": dismiss, "google": google_search, "help": show_help, "scan": rescan_games, "steam": open_steam_game, "search": web_search, "open": open_target}


def log_unknown(text: str, log_path: Path = UNKNOWN_LOG) -> None:
    """Remember what Lion couldn't do, so you can teach it next time."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{text}\n")


def _handle(text: str, shortcuts: Shortcuts, opener: Opener = webbrowser.open,
           log_path: Path = UNKNOWN_LOG, launcher: Callable[[str], object] = launch_app,
           system: SystemControl | None = None, scheduler=None, confirm: Confirmation | None = None,
           closer=close_process, spotify=None, _in_routine: bool = False, weather=None) -> str:
    confirm = confirm or DEFAULT_CONFIRM
    answer = confirm.answer(text)          # a waiting "Close Spotify?" gets first look at what you said
    if answer is not None:
        return answer
    cmd = parse(text)
    if cmd is None and not _in_routine and normalize(text) in {normalize(n) for n in shortcuts.routines}:
        cmd = Command("routine", normalize(text))      # saying just the routine's name ("gaming mode") also works
    if cmd is None:
        log_unknown(text, log_path)
        return "Sorry, I don't know how to do that yet. I saved it so you can teach me."
    if cmd.kind == "dismiss":
        return dismiss(cmd, shortcuts, opener)
    if cmd.kind == "system":
        return run_system(cmd, system or SystemControl())
    if cmd.kind == "timer":
        from .timers import default_scheduler
        return handle_timer(cmd, scheduler or default_scheduler())
    if cmd.kind == "spotify":
        return play_on_spotify(cmd, shortcuts, opener, spotify)
    if cmd.kind == "close":
        return close_app(cmd, shortcuts, confirm, closer)
    if cmd.kind == "weather":
        return weather_report(cmd, shortcuts, opener, weather)
    if cmd.kind == "routine":
        if _in_routine:
            return "A routine can't start another routine."
        return run_routine(cmd, shortcuts, lambda step: handle(
            step, shortcuts, opener, log_path, launcher, system, scheduler, confirm, closer, spotify,
            _in_routine=True, weather=weather))
    if cmd.kind == "open_in":
        return open_in(cmd, shortcuts, opener, launcher, log_path)
    if cmd.kind == "latest":
        return open_latest(cmd, shortcuts, opener, launcher)
    if cmd.kind == "open":
        return open_target(cmd, shortcuts, opener, launcher, log_path)
    return HANDLERS[cmd.kind](cmd, shortcuts, opener)


def handle(text: str, shortcuts: Shortcuts, *args, last: LastReply | None = None, **kwargs) -> str:
    """Run one spoken or typed command and return Lion's reply. Also remembers it for "say that again"."""
    memory = last or DEFAULT_LAST
    nested = kwargs.get("_in_routine", False)
    cmd = None if nested else parse(text)
    if cmd is not None and cmd.kind == "repeat":
        return full(memory.value) if memory.value else "I haven't said anything yet."
    reply = _handle(text, shortcuts, *args, **kwargs)
    if not nested and not getattr(reply, "expects_answer", False) and not (cmd and cmd.kind == "dismiss"):
        memory.value = str(reply)
    return reply
