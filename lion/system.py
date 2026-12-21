"""Controls for the PC itself: volume, media keys, lock, screenshot, show desktop, browser tabs.

No extra packages: these use the same keys your keyboard sends. Nothing here shuts down, restarts or
deletes. Browser keys (next tab, close tab, refresh...) are only sent when a web browser is the window
in front, so "close tab" can't hit some other program. Windows only; on anything else each action
raises OSError and Lion says so.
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
VK_CONTROL, VK_SHIFT, VK_ALT, VK_TAB = 0x11, 0x10, 0x12, 0x09
VK_T, VK_W, VK_F5, VK_F11 = 0x54, 0x57, 0x74, 0x7A
VK_N, VK_P = 0x4E, 0x50
VK_LEFT, VK_RIGHT, VK_PAGE_UP, VK_PAGE_DOWN = 0x25, 0x27, 0x21, 0x22
VK_PLUS, VK_MINUS = 0xBB, 0xBD
KEYEVENTF_KEYUP = 0x0002

BROWSERS = {"chrome.exe", "opera.exe", "opera_gx.exe", "msedge.exe", "firefox.exe", "brave.exe", "vivaldi.exe",
            "arc.exe", "duckduckgo.exe"}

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


def _default_foreground() -> str | None:
    """The program name of the window in front, like "opera.exe". None if it can't be told."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)       # query-limited-information
    if not handle:
        return None
    try:
        size = ctypes.c_ulong(520)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return os.path.basename(buffer.value).lower()
        return None
    finally:
        kernel32.CloseHandle(handle)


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
                 screenshot_dir: Path = SCREENSHOT_DIR, foreground: Callable[[], str | None] | None = None):
        self._keys = key_sender or _default_key_sender
        self._screenshot = screenshot or _default_screenshot
        self._lock = locker or _default_locker
        self._now = now
        self.screenshot_dir = Path(screenshot_dir)
        self._foreground = foreground or _default_foreground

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

    def change_volume(self, delta: int) -> str:
        """Raise (positive) or lower (negative) the volume by roughly that many percent."""
        amount = max(0, min(100, abs(delta)))
        self._press(VK_VOLUME_UP if delta > 0 else VK_VOLUME_DOWN, round(amount / VOLUME_PER_PRESS))
        return f"Volume {'up' if delta > 0 else 'down'} {amount} percent."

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

    def _in_browser(self, keys: list[int], done: str, hold: bool = True) -> str:
        """Send keys to the browser in front. Does nothing, and says so, if something else is in front."""
        try:
            app = (self._foreground() or "").lower()
            if app not in BROWSERS:
                return "Your browser isn't in front, so I didn't press anything."
            self._keys(keys, hold=hold)
        except AttributeError as error:
            raise OSError("not Windows") from error
        return done

    def tab_next(self) -> str:
        return self._in_browser([VK_CONTROL, VK_TAB], "Next tab.")

    def tab_prev(self) -> str:
        return self._in_browser([VK_CONTROL, VK_SHIFT, VK_TAB], "Previous tab.")

    def tab_close(self) -> str:
        return self._in_browser([VK_CONTROL, VK_W], "Closed the tab.")

    def tab_new(self) -> str:
        return self._in_browser([VK_CONTROL, VK_T], "New tab.")

    def private_tab(self) -> str:
        """A private window in whichever browser is in front. Ctrl+Shift+N everywhere except Firefox (Ctrl+Shift+P)."""
        try:
            app = (self._foreground() or "").lower()
            if app not in BROWSERS:
                return "Tell me which browser, like 'open a private tab in Opera'."
            self._keys([VK_CONTROL, VK_SHIFT, VK_P if app == "firefox.exe" else VK_N], hold=True)
        except AttributeError as error:
            raise OSError("not Windows") from error
        return "Opening a private window."

    def tab_reopen(self) -> str:
        return self._in_browser([VK_CONTROL, VK_SHIFT, VK_T], "Reopened the closed tab.")

    def page_refresh(self) -> str:
        return self._in_browser([VK_F5], "Refreshing.", hold=False)

    def page_back(self) -> str:
        return self._in_browser([VK_ALT, VK_LEFT], "Going back.")

    def page_forward(self) -> str:
        return self._in_browser([VK_ALT, VK_RIGHT], "Going forward.")

    def scroll_down(self) -> str:
        return self._in_browser([VK_PAGE_DOWN], "Scrolling down.", hold=False)

    def scroll_up(self) -> str:
        return self._in_browser([VK_PAGE_UP], "Scrolling up.", hold=False)

    def zoom_in(self) -> str:
        return self._in_browser([VK_CONTROL, VK_PLUS], "Zooming in.")

    def zoom_out(self) -> str:
        return self._in_browser([VK_CONTROL, VK_MINUS], "Zooming out.")

    def fullscreen(self) -> str:
        return self._in_browser([VK_F11], "Toggled full screen.", hold=False)

    def time_now(self) -> str:
        return "It's " + self._now().strftime("%I:%M %p").lstrip("0") + "."

    def date_today(self) -> str:
        now = self._now()
        return f"It's {now:%A}, {now:%B} {now.day}."
