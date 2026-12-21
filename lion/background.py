"""Running Lion quietly in the background: mute control, a log file instead of a console, one copy at a time."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Callable

from .config import ROOT

LOG_PATH = ROOT / "logs" / "lion.log"
MAX_LOG_BYTES = 1_000_000
MUTEX_NAME = "Local\\LionAssistantTray"
ERROR_ALREADY_EXISTS = 183


class Controller:
    """The few switches the tray menu flips. Safe to read from the listening thread."""

    def __init__(self):
        self.muted = False
        self.quit = False
        self.on_change: Callable[[], None] = lambda: None

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        self.on_change()
        return self.muted

    def request_quit(self) -> None:
        self.quit = True

    def should_stop(self) -> bool:
        """True when the listening loop should hand the microphone back."""
        return self.muted or self.quit


def listen_forever(controller: Controller, open_frames: Callable, run_once: Callable,
                   print_fn: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
                   retry_seconds: float = 5.0) -> None:
    """Listen until quit. While muted the microphone is closed completely, not just ignored."""
    while not controller.quit:
        if controller.muted:
            sleep(0.2)
            continue
        try:
            with open_frames() as frames:
                run_once(frames)
        except Exception as error:                  # e.g. microphone unplugged: wait, then try again
            print_fn(f"Microphone problem: {error}. Trying again in a few seconds.")
            waited = 0.0
            while waited < retry_seconds and not controller.quit:
                sleep(0.2)
                waited += 0.2


def redirect_output_to_log(path: Path = LOG_PATH, max_bytes: int = MAX_LOG_BYTES) -> Path:
    """With no console window there is nowhere to print, so send output to a log file instead."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > max_bytes:
        path.write_text("", encoding="utf-8")        # keep the log from growing forever
    stream = open(path, "a", encoding="utf-8", buffering=1)
    stream.write(f"\n--- Lion started {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    sys.stdout = stream
    sys.stderr = stream
    return path


def _default_mutex_factory(name: str) -> tuple[object, int]:
    import ctypes

    handle = ctypes.windll.kernel32.CreateMutexW(None, False, name)
    return handle, ctypes.windll.kernel32.GetLastError()


_mutex_handles: list = []     # kept alive for as long as the program runs


def already_running(mutex_factory: Callable[[str], tuple[object, int]] | None = None) -> bool:
    """True if another Lion tray is already running, so two copies don't both answer you."""
    try:
        handle, error = (mutex_factory or _default_mutex_factory)(MUTEX_NAME)
    except (AttributeError, OSError):                # not Windows: can't tell, assume not
        return False
    _mutex_handles.append(handle)
    return error == ERROR_ALREADY_EXISTS
