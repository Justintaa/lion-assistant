"""Controls for the PC itself: volume, media keys, lock, screenshot, show desktop.

No extra packages: volume and media use the same keys your keyboard sends. Everything here is
harmless on purpose (nothing that shuts down, closes programs, or deletes). Windows only; on
anything else each action raises OSError and Lion says so.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF
VK_MEDIA_NEXT, VK_MEDIA_PREV, VK_MEDIA_PLAY_PAUSE = 0xB0, 0xB1, 0xB3
VK_LWIN, VK_D = 0x5B, 0x44
KEYEVENTF_KEYUP = 0x0002

VOLUME_PER_PRESS = 2          # Windows changes the volume by 2% per key press
STEP_PERCENT = 10             # "volume up" = 10%

SCREENSHOT_DIR = Path.home() / "Pictures" / "Screenshots"

_SCREENSHOT_SCRIPT = (
    "Add-Type -AssemblyName System.Windows.Forms, System.Drawing; "
    "Add-Type -TypeDefinition 'using System.Runtime.InteropServices; "
    "public class LionDpi { [DllImport(\"user32.dll\")] public static extern bool SetProcessDPIAware(); }'; "
    "[LionDpi]::SetProcessDPIAware() | Out-Null; "
    "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
    "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
    "$g = [System.Drawing.Graphics]::FromImage($bmp); "
    "$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size); "
    "$bmp.Save($env:LION_SHOT, [System.Drawing.Imaging.ImageFormat]::Png)"
)


def _default_key_sender(keys: list[int], hold: bool = False) -> None:
    """Press each key. With hold=True, keys are held together (like Win+D) and released in reverse."""
    user32 = ctypes.windll.user32            # AttributeError off Windows is turned into OSError by the caller
    if hold:
        for key in keys:
            user32.keybd_event(key, 0, 0, 0)
        for key in reversed(keys):
            user32.keybd_event(key, 0, KEYEVENTF_KEYUP, 0)
    else:
        for key in keys:
            user32.keybd_event(key, 0, 0, 0)
            user32.keybd_event(key, 0, KEYEVENTF_KEYUP, 0)


def _default_screenshot(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCREENSHOT_SCRIPT],
                   env={**os.environ, "LION_SHOT": str(path)}, timeout=30, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _default_locker() -> None:
    if not ctypes.windll.user32.LockWorkStation():
        raise OSError("Windows refused to lock the screen")


class SystemControl:
    """Each method does one thing and returns the sentence Lion should say."""

    def __init__(self, key_sender: Callable | None = None, screenshot: Callable[[Path], None] | None = None,
                 locker: Callable[[], None] | None = None, now: Callable[[], datetime] = datetime.now,
                 screenshot_dir: Path = SCREENSHOT_DIR):
        self._keys = key_sender or _default_key_sender
        self._screenshot = screenshot or _default_screenshot
        self._lock = locker or _default_locker
        self._now = now
        self.screenshot_dir = Path(screenshot_dir)

    def _press(self, key: int, times: int = 1) -> None:
        try:
            for _ in range(times):
                self._keys([key])
                time.sleep(0.004)            # keep fast key presses from being dropped
        except AttributeError as error:      # no ctypes.windll: not Windows
            raise OSError("not Windows") from error

    def volume_up(self) -> str:
        self._press(VK_VOLUME_UP, STEP_PERCENT // VOLUME_PER_PRESS)
        return "Volume up."

    def volume_down(self) -> str:
        self._press(VK_VOLUME_DOWN, STEP_PERCENT // VOLUME_PER_PRESS)
        return "Volume down."

    def set_volume(self, percent: int) -> str:
        percent = max(0, min(100, percent))
        self._press(VK_VOLUME_DOWN, 100 // VOLUME_PER_PRESS)          # all the way down, then back up
        self._press(VK_VOLUME_UP, round(percent / VOLUME_PER_PRESS))
        return f"Volume set to {percent} percent."

    def toggle_mute(self) -> str:
        self._press(VK_VOLUME_MUTE)
        return "Toggled mute."

    def play_pause(self) -> str:
        self._press(VK_MEDIA_PLAY_PAUSE)
        return "Toggled play and pause."

    def next_track(self) -> str:
        self._press(VK_MEDIA_NEXT)
        return "Next track."

    def previous_track(self) -> str:
        self._press(VK_MEDIA_PREV)
        return "Previous track."

    def show_desktop(self) -> str:
        try:
            self._keys([VK_LWIN, VK_D], hold=True)
        except AttributeError as error:
            raise OSError("not Windows") from error
        return "Showing the desktop."

    def lock(self) -> str:
        try:
            self._lock()
        except AttributeError as error:
            raise OSError("not Windows") from error
        return "Locking the computer."

    def screenshot(self) -> str:
        path = self.screenshot_dir / f"Lion-{self._now():%Y%m%d-%H%M%S}.png"
        self._screenshot(path)
        return "Screenshot saved to your Pictures folder."

    def time_now(self) -> str:
        return "It's " + self._now().strftime("%I:%M %p").lstrip("0") + "."

    def date_today(self) -> str:
        now = self._now()
        return f"It's {now:%A}, {now:%B} {now.day}."
