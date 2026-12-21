"""Start Lion automatically when you sign in to Windows, by adding or removing a shortcut in the Startup folder."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

from .config import ROOT

SHORTCUT_NAME = "Lion.lnk"

_SCRIPT = (
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LION_LINK); "
    "$s.TargetPath = $env:LION_TARGET; $s.Arguments = $env:LION_ARGS; "
    "$s.WorkingDirectory = $env:LION_DIR; $s.WindowStyle = 7; $s.Description = 'Lion voice assistant'; $s.Save()"
)


def startup_folder() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def background_python(python: str | None = None) -> Path:
    """pythonw.exe is Python without a console window. Use it when it sits next to the current Python."""
    exe = Path(python or sys.executable)
    windowless = exe.with_name("pythonw.exe")
    return windowless if windowless.exists() else exe


def _default_runner(env: dict[str, str]) -> None:
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
                   env={**os.environ, **env}, timeout=30, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def install(folder: Path | None = None, runner: Callable[[dict], None] | None = None,
            python: str | None = None) -> str:
    folder = folder or startup_folder()
    link = folder / SHORTCUT_NAME
    folder.mkdir(parents=True, exist_ok=True)
    env = {
        "LION_LINK": str(link),
        "LION_TARGET": str(background_python(python)),
        "LION_ARGS": f'"{ROOT / "main.py"}" --tray',
        "LION_DIR": str(ROOT),
    }
    try:
        (runner or _default_runner)(env)
    except (OSError, subprocess.SubprocessError) as error:
        return f"I couldn't set up auto-start: {error}"
    return f"Lion will now start in the background when you sign in. ({link})"


def remove(folder: Path | None = None) -> str:
    link = (folder or startup_folder()) / SHORTCUT_NAME
    if not link.exists():
        return "Lion wasn't set to start automatically."
    link.unlink()
    return "Lion will no longer start automatically."
