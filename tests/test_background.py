import sys

import pytest

from lion import background
from lion.background import Controller, already_running, listen_forever, redirect_output_to_log
from lion.listener import FRAME_SAMPLES, run_wake_loop

import numpy as np


# --------------------------------------------------------------- controller
def test_toggle_mute_flips_and_notifies():
    controller, changes = Controller(), []
    controller.on_change = lambda: changes.append(controller.muted)
    assert controller.toggle_mute() is True
    assert controller.toggle_mute() is False
    assert changes == [True, False]


def test_should_stop_when_muted_or_quitting():
    controller = Controller()
    assert controller.should_stop() is False
    controller.toggle_mute()
    assert controller.should_stop() is True
    controller.toggle_mute()
    controller.request_quit()
    assert controller.should_stop() is True


# ------------------------------------------------------------- listen_forever
class FakeMic:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        self.log.append("open")
        return self

    def __exit__(self, *exc):
        self.log.append("close")


def test_muting_closes_the_microphone_and_unmuting_reopens_it():
    controller, log = Controller(), []
    runs = {"n": 0}

    def run_once(frames):
        runs["n"] += 1
        log.append(f"run{runs['n']}")
        if runs["n"] == 1:
            controller.toggle_mute()          # user mutes while listening: the loop returns
        elif runs["n"] == 2:
            controller.request_quit()

    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            controller.toggle_mute()          # user unmutes after a moment

    listen_forever(controller, lambda: FakeMic(log), run_once, print_fn=lambda _: None, sleep=sleep)
    assert log == ["open", "run1", "close", "open", "run2", "close"]
    assert len(sleeps) == 2                   # waited while muted, mic closed the whole time


def test_microphone_errors_are_retried_not_fatal():
    controller, printed, attempts = Controller(), [], {"n": 0}

    def open_frames():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise OSError("no microphone")
        controller.request_quit()
        return FakeMic([])

    listen_forever(controller, open_frames, lambda frames: None, print_fn=printed.append, sleep=lambda s: None)
    assert attempts["n"] == 2
    assert any("no microphone" in line for line in printed)


def test_quit_during_the_retry_wait_exits_promptly():
    controller = Controller()
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        controller.request_quit()

    def broken():
        raise OSError("gone")

    listen_forever(controller, broken, lambda frames: None, print_fn=lambda _: None, sleep=sleep)
    assert len(sleeps) == 1


# ------------------------------------------------- the wake loop honours should_stop
class Frames:
    def __init__(self, n):
        self._it = iter([np.zeros(FRAME_SAMPLES, dtype=np.int16)] * n)
        self.seen = 0

    def __iter__(self):
        return self

    def __next__(self):
        self.seen += 1
        return next(self._it)

    def drain(self):
        pass


class Quiet:
    label = "hey jarvis"

    def process(self, frame):
        return False

    def reset(self):
        pass


class Loaded:
    def load(self):
        pass


def test_wake_loop_returns_when_asked_to_stop():
    frames, stop_after = Frames(100), {"n": 3}

    def should_stop():
        stop_after["n"] -= 1
        return stop_after["n"] < 0

    run_wake_loop(frames, Quiet(), Loaded(), lambda t: "", get_prompt=lambda: "", print_fn=lambda _: None,
                  should_stop=should_stop)
    assert frames.seen == 4                    # three frames processed, stopped on the fourth


# ------------------------------------------------------------------ log file
def test_output_goes_to_a_log_file(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    path = redirect_output_to_log(tmp_path / "logs" / "lion.log")
    print("hello from lion")
    sys.stdout.flush()
    text = path.read_text(encoding="utf-8")
    assert "hello from lion" in text and "Lion started" in text


def test_a_huge_log_is_cleared_at_startup(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stdout", sys.stdout)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    path = tmp_path / "lion.log"
    path.write_text("x" * 5000, encoding="utf-8")
    redirect_output_to_log(path, max_bytes=1000)
    assert "xxxx" not in path.read_text(encoding="utf-8")


# ------------------------------------------------------------- one copy at a time
def test_second_copy_is_detected():
    assert already_running(lambda name: (object(), background.ERROR_ALREADY_EXISTS)) is True
    assert already_running(lambda name: (object(), 0)) is False


def test_not_windows_means_not_already_running():
    def no_windows(name):
        raise AttributeError("no windll")

    assert already_running(no_windows) is False
