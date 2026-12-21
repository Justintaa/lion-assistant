"""Spoken replies using the voice built into Windows. No extra install, works offline.

The reply text is sent to PowerShell on stdin (never pasted into a command), so odd characters
in a reply can't turn into commands.
"""
from __future__ import annotations

import os
import re
import subprocess
from typing import Callable

MAX_SPOKEN_CHARS = 160

_SCRIPT = (
    "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.Rate = {rate}; "
    "if ($env:LION_VOICE) { try { $s.SelectVoice($env:LION_VOICE) } catch { } }; "
    "$s.Speak([Console]::In.ReadToEnd())"
)

_LIST_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() "
    "| ForEach-Object { $_.VoiceInfo.Name }"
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


def make_powershell_runner(voice: str | None = None) -> Callable[[str, int], None]:
    """A runner that speaks with PowerShell. The voice name goes in an environment variable, not the command."""
    env = {**os.environ, "LION_VOICE": voice or ""}

    def run(text: str, rate: int) -> None:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT.replace("{rate}", str(rate))],
            input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=30, check=True, env=env,
        )

    return run


def list_voices(runner: Callable | None = None) -> list[str]:
    """Names of the voices installed on this PC (empty if they can't be listed)."""
    try:
        if runner is None:
            result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _LIST_SCRIPT],
                                    capture_output=True, text=True, timeout=30, check=True)
            output = result.stdout
        else:
            output = runner()
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in output.splitlines() if line.strip()]


class FallbackRunner:
    """Try the nicer voice first. If it ever fails, switch to the backup for good and say so once."""

    def __init__(self, primary: Callable[[str, int], None], backup: Callable[[str, int], None],
                 print_fn: Callable[[str], None] = print):
        self._primary = primary
        self._backup = backup
        self._print = print_fn
        self.using_backup = False

    def warm(self, phrases, rate: int) -> None:
        """Get the natural voice ready for these phrases. A failure here is not fatal: they just play slower."""
        if not self.using_backup and hasattr(self._primary, "warm"):
            try:
                self._primary.warm(phrases, rate)
            except Exception as error:
                self._print(f"Couldn't prepare the voice ahead of time ({error}).")

    def __call__(self, text: str, rate: int) -> None:
        if not self.using_backup:
            try:
                self._primary(text, rate)
                return
            except Exception as error:               # any failure: keep Lion talking with the backup voice
                self.using_backup = True
                self._print(f"The natural voice failed ({error}). Using the Windows voice instead.")
        self._backup(text, rate)


class Speaker:
    """Say things out loud. Blocks until finished, so the microphone never hears Lion talking."""

    def __init__(self, enabled: bool = True, rate: int = 1, runner: Callable[[str, int], None] | None = None,
                 voice: str | None = None):
        self.enabled = enabled
        self.rate = max(-10, min(10, int(rate)))        # -10 slowest ... 10 fastest
        self._runner = runner or make_powershell_runner(voice)

    def warm(self, phrases) -> None:
        """Ask the voice to prepare short phrases in advance, if it can."""
        warm = getattr(self._runner, "warm", None)
        if self.enabled and warm:
            warm(list(phrases), self.rate)

    def say(self, reply: str, shorten: bool = True) -> bool:
        """Speak a reply. Returns False (and turns itself off) if speaking isn't possible on this PC."""
        text = spoken_version(reply) if shorten else re.sub(r"\s+", " ", reply).strip()
        if not self.enabled or not text:
            return False
        try:
            self._runner(text, self.rate)
            return True
        except (OSError, subprocess.SubprocessError):
            self.enabled = False                       # e.g. not Windows: stop trying, keep working silently
            return False
