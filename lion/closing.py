"""Closing apps by voice, safely.

Rules: only apps that are in YOUR `[apps]` list can be closed, Lion always asks "Close X?" first and
waits for a yes, and it asks Windows to close the app politely (no force). Windows itself is protected.
"""
from __future__ import annotations

import re
import subprocess
import time
from typing import Callable

from .router import normalize

PROTECTED = {"explorer.exe", "svchost.exe", "winlogon.exe", "csrss.exe", "lsass.exe", "dwm.exe",
             "services.exe", "wininit.exe", "system", "taskmgr.exe", "cmd.exe", "conhost.exe"}
REFUSED_WORDS = {"everything", "all", "all apps", "all windows", "all programs", "computer", "pc", "windows",
                 "the computer", "my computer", "my pc", "this", "it", "that"}

# Programs whose process name isn't just the shortcut name.
KNOWN_EXES = {"wt": "WindowsTerminal.exe", "calc": "CalculatorApp.exe", "code": "Code.exe"}
KNOWN_SCHEMES = {"spotify:": "Spotify.exe", "discord:": "Discord.exe", "steam:": "steam.exe",
                 "minecraft:": "MinecraftLauncher.exe", "x-github-client:": "GitHubDesktop.exe"}

YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "correct", "affirmative", "definitely"}
NO = {"no", "nope", "nah", "cancel", "dont", "don't", "stop", "never", "negative"}


class Reply(str):
    """A normal reply, except Lion should listen for an answer straight away (a yes or no)."""
    expects_answer = False
    speak_in_full = False        # say the whole thing, not just the first sentence (weather, repeats)


def asking(text: str) -> Reply:
    reply = Reply(text)
    reply.expects_answer = True
    return reply


def full(text: str) -> Reply:
    reply = Reply(text)
    reply.speak_in_full = True
    return reply


class Confirmation:
    """Remembers one question for a short while: "Close Spotify?" and what to do on yes."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, ttl: float = 30.0):
        self._clock = clock
        self._ttl = ttl
        self._pending: tuple[float, Callable[[], str], str] | None = None

    def ask(self, prompt: str, on_yes: Callable[[], str], on_no: str) -> Reply:
        self._pending = (self._clock() + self._ttl, on_yes, on_no)
        return asking(prompt)

    def answer(self, text: str) -> str | None:
        """If a question is waiting and `text` answers it, return the reply. Otherwise None (and the question is dropped)."""
        if self._pending is None:
            return None
        expires, on_yes, on_no = self._pending
        self._pending = None
        if self._clock() > expires:
            return None
        words = normalize(text).split()
        first = words[0] if words else ""
        if first in YES:
            return on_yes()
        if first in NO or words[:2] in (["never", "mind"], ["forget", "it"]) or first == "nevermind":
            return on_no
        return None


def exe_for_app(command: str) -> str | None:
    """Work out the program name to close from the launch command in your shortcuts. None if unsure."""
    low = command.strip().strip("'\"").lower()
    if not low:
        return None
    for scheme, exe in KNOWN_SCHEMES.items():
        if low.startswith(scheme):
            return exe
    if low in KNOWN_EXES:
        return KNOWN_EXES[low]
    found = re.search(r"([^\\/'\"]+\.exe)\b", command, re.IGNORECASE)
    if found:
        return found.group(1)
    if re.fullmatch(r"[a-z0-9_-]+", low):
        return low + ".exe"
    return None


def is_safe_exe(exe: str) -> bool:
    return bool(re.fullmatch(r"[\w .+-]+\.exe", exe, re.IGNORECASE)) and exe.lower() not in PROTECTED


def close_process(exe: str, name: str, runner: Callable = subprocess.run) -> str:
    """Politely ask Windows to close every window of this program. Never forces it."""
    try:
        done = runner(["taskkill", "/IM", exe], capture_output=True, text=True, timeout=15)
    except OSError:
        return "I can only do that on Windows."
    except subprocess.TimeoutExpired:
        return f"{name} didn't answer, so I left it alone."
    output = f"{done.stdout} {done.stderr}".lower()
    if done.returncode == 0:
        return f"Closed {name}."
    if done.returncode == 128 or "not found" in output:
        return f"{name} isn't running."
    return f"{name} wouldn't close politely, so I left it alone."
