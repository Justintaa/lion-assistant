from datetime import datetime
from pathlib import Path

import pytest

from lion.commands import handle
from lion.config import Shortcuts
from lion.router import Command, parse
from lion.system import (STEP_PERCENT, VK_LWIN, VK_D, VK_MEDIA_NEXT, VK_MEDIA_PLAY_PAUSE, VK_MEDIA_PREV,
                         VK_VOLUME_DOWN, VK_VOLUME_MUTE, VK_VOLUME_UP, SystemControl)

NOW = datetime(2026, 12, 5, 21, 7)   # a Saturday


class Recorder:
    def __init__(self):
        self.presses, self.holds, self.locked, self.shots = [], [], 0, []

    def keys(self, keys, hold=False):
        (self.holds if hold else self.presses).extend(keys if not hold else [tuple(keys)])

    def lock(self):
        self.locked += 1

    def screenshot(self, path):
        self.shots.append(path)


def make(tmp_path=None):
    rec = Recorder()
    system = SystemControl(key_sender=rec.keys, screenshot=rec.screenshot, locker=rec.lock,
                           now=lambda: NOW, screenshot_dir=Path("/pics"))
    return system, rec


# ------------------------------------------------------------------ router
@pytest.mark.parametrize("phrase,action", [
    ("volume up", "volume_up"), ("hey jarvis, turn the volume up.", "volume_up"), ("louder", "volume_up"),
    ("volume down", "volume_down"), ("turn it down", "volume_down"), ("lower the volume", "volume_down"),
    ("mute", "toggle_mute"), ("unmute", "toggle_mute"), ("mute the sound", "toggle_mute"),
    ("pause", "play_pause"), ("play", "play_pause"), ("resume the music", "play_pause"),
    ("next song", "next_track"), ("skip", "next_track"), ("previous track", "previous_track"),
    ("lock the computer", "lock"), ("lock my pc", "lock"), ("lock", "lock"),
    ("take a screenshot", "screenshot"), ("screenshot", "screenshot"), ("capture my screen", "screenshot"),
    ("show desktop", "show_desktop"), ("minimize everything", "show_desktop"),
    ("what time is it", "time_now"), ("what's the time?", "time_now"),
    ("what's the date", "date_today"), ("what day is it", "date_today"),
])
def test_system_phrases(phrase, action):
    cmd = parse(phrase)
    assert cmd is not None and cmd.kind == "system" and cmd.target == action, phrase


@pytest.mark.parametrize("phrase,number", [("set volume to 40", "40"), ("hey jarvis, set the volume to 75%.", "75"),
                                           ("volume 20", "20"), ("turn the volume to 5 percent", "5")])
def test_set_volume_phrases(phrase, number):
    assert parse(phrase) == Command(kind="system", target="set_volume", query=number)


def test_existing_commands_are_not_hijacked():
    assert parse("play warframe on steam").kind == "steam"
    assert parse("open vs code").kind == "open"
    assert parse("search skip on amazon").kind == "search"
    assert parse("open the volume mixer").kind == "open"


# ------------------------------------------------------------------ actions
def test_volume_up_and_down_use_the_volume_keys():
    system, rec = make()
    assert system.volume_up() == "Volume up."
    assert rec.presses == [VK_VOLUME_UP] * (STEP_PERCENT // 2)
    rec.presses.clear()
    system.volume_down()
    assert rec.presses == [VK_VOLUME_DOWN] * (STEP_PERCENT // 2)


def test_set_volume_goes_to_zero_then_up():
    system, rec = make()
    assert system.set_volume(40) == "Volume set to 40 percent."
    assert rec.presses == [VK_VOLUME_DOWN] * 50 + [VK_VOLUME_UP] * 20


def test_set_volume_is_clamped():
    system, rec = make()
    assert system.set_volume(250) == "Volume set to 100 percent."
    assert rec.presses.count(VK_VOLUME_UP) == 50
    rec.presses.clear()
    system.set_volume(0)
    assert VK_VOLUME_UP not in rec.presses


def test_media_keys():
    system, rec = make()
    system.toggle_mute(); system.play_pause(); system.next_track(); system.previous_track()
    assert rec.presses == [VK_VOLUME_MUTE, VK_MEDIA_PLAY_PAUSE, VK_MEDIA_NEXT, VK_MEDIA_PREV]


def test_show_desktop_holds_win_and_d_together():
    system, rec = make()
    assert system.show_desktop() == "Showing the desktop."
    assert rec.holds == [(VK_LWIN, VK_D)]


def test_lock_and_screenshot():
    system, rec = make()
    assert system.lock() == "Locking the computer." and rec.locked == 1
    assert "Pictures" in system.screenshot()
    assert rec.shots == [Path("/pics/Lion-20261205-210700.png")]


def test_time_and_date_are_spoken_naturally():
    system, _ = make()
    assert system.time_now() == "It's 9:07 PM."
    assert system.date_today() == "It's Saturday, December 5."


# ------------------------------------------------------------ through handle()
def run(text, system):
    return handle(text, Shortcuts(), opener=lambda u: None, system=system, log_path=Path("/nonexistent/x.log"))


def test_handle_routes_system_commands():
    system, rec = make()
    assert run("hey jarvis, set volume to 30", system) == "Volume set to 30 percent."
    assert run("what time is it", system) == "It's 9:07 PM."
    assert run("lock the computer", system) == "Locking the computer." and rec.locked == 1


def test_not_windows_gives_a_clear_message():
    def no_windows(keys, hold=False):
        raise AttributeError("module 'ctypes' has no attribute 'windll'")

    system = SystemControl(key_sender=no_windows)
    assert run("volume up", system) == "I can only do that on Windows."
    assert run("show desktop", system) == "I can only do that on Windows."


def test_an_unexpected_failure_is_reported_not_raised():
    def boom(path):
        raise RuntimeError("disk full")

    system = SystemControl(screenshot=boom, now=lambda: NOW)
    assert run("take a screenshot", system) == "That didn't work: disk full"


def test_help_mentions_the_new_commands():
    reply = run("what can you do", make()[0])
    assert "volume" in reply and "screenshot" in reply
