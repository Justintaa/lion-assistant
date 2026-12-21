"""Spoken replies using the voice built into Windows. No extra install, works offline.

The reply text is sent to PowerShell on stdin (never pasted into a command), so odd characters
in a reply can't turn into commands.
"""
from __future__ import annotations

import re
import subprocess
from typing import Callable

MAX_SPOKEN_CHARS = 160

_SCRIPT = (
    "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.Rate = {rate}; "
    "$s.Speak([Console]::In.ReadToEnd())"
)


def spoken_version(reply: str) -> str:
    """Shorten a written reply for speaking: long how-to hints are better read than heard."""
    reply = re.sub(r"\[[^\]]*\]", "", reply)          # config section names like [apps] sound odd aloud
    reply = re.sub(r"\s+", " ", reply).strip()
    if not reply.startswith("Which one"):
        reply = re.split(r"(?<=[.!?])\s", reply, maxsplit=1)[0]
    if len(reply) > MAX_SPOKEN_CHARS:
        reply = reply[:MAX_SPOKEN_CHARS].rsplit(" ", 1)[0] + "."
    return reply


def _powershell_runner(text: str, rate: int) -> None:
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT.format(rate=rate)],
        input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=30, check=True,
    )


class Speaker:
    """Say things out loud. Blocks until finished, so the microphone never hears Lion talking."""

    def __init__(self, enabled: bool = True, rate: int = 1, runner: Callable[[str, int], None] | None = None):
        self.enabled = enabled
        self.rate = max(-10, min(10, int(rate)))        # -10 slowest ... 10 fastest
        self._runner = runner or _powershell_runner

    def say(self, reply: str) -> bool:
        """Speak a reply. Returns False (and turns itself off) if speaking isn't possible on this PC."""
        text = spoken_version(reply)
        if not self.enabled or not text:
            return False
        try:
            self._runner(text, self.rate)
            return True
        except (OSError, subprocess.SubprocessError):
            self.enabled = False                       # e.g. not Windows: stop trying, keep working silently
            return False
