import subprocess
from types import SimpleNamespace

import pytest

from lion.closing import Confirmation, close_process, exe_for_app, is_safe_exe
from lion.commands import handle
from lion.config import Shortcuts
from lion.router import Command, parse


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


SHORTCUTS = Shortcuts(apps={
    "spotify": "spotify:", "discord": "discord://", "vs code": "code", "my files": "explorer", "terminal": "wt",
    "obs": r"C:\Program Files\obs-studio\bin\64bit\obs64.exe", "downloads": "shell:Downloads",
    "premiere": r"E:\Editing\Adobe Premiere Pro 2026\Adobe Premiere Pro.exe", "calculator": "calc",
})


def run(text, confirm, closed, **kw):
    return handle(text, SHORTCUTS, opener=lambda u: None, log_path=kw.pop("log", None) or "unused",
                  confirm=confirm, closer=lambda exe, name: closed.append(exe) or f"Closed {name}.", **kw)


@pytest.fixture
def log(tmp_path):
    return tmp_path / "unknown.log"


@pytest.mark.parametrize("command,exe", [
    ("spotify:", "Spotify.exe"), ("discord://", "Discord.exe"), ("steam://open/main", "steam.exe"),
    ("x-github-client://", "GitHubDesktop.exe"), ("code", "Code.exe"), ("wt", "WindowsTerminal.exe"), ("calc", "CalculatorApp.exe"),
    ("opera", "opera.exe"), ("notepad", "notepad.exe"),
    (r"C:\Program Files\obs-studio\bin\64bit\obs64.exe", "obs64.exe"),
    (r"'E:\Editing\Adobe Premiere Pro 2026\Adobe Premiere Pro.exe'", "Adobe Premiere Pro.exe"),
    ("shell:Downloads", None), ("ms-settings:", None), ("", None),
])
def test_exe_for_app(command, exe):
    assert exe_for_app(command) == exe


def test_windows_itself_is_protected():
    assert not is_safe_exe("explorer.exe")
    assert not is_safe_exe("svchost.exe")
    assert not is_safe_exe("x.exe && del")
    assert is_safe_exe("Adobe Premiere Pro.exe")


def test_closing_asks_first_and_only_closes_on_yes(log):
    confirm, closed = Confirmation(Clock()), []
    reply = run("close spotify", confirm, closed, log=log)
    assert reply == "Close spotify?" and reply.expects_answer
    assert closed == []                                   # nothing happens until you say yes
    assert run("yes", confirm, closed, log=log) == "Closed spotify."
    assert closed == ["Spotify.exe"]


@pytest.mark.parametrize("answer", ["no", "No.", "nope", "never mind", "cancel", "stop"])
def test_no_leaves_it_open(answer, log):
    confirm, closed = Confirmation(Clock()), []
    run("close discord", confirm, closed, log=log)
    assert run(answer, confirm, closed, log=log) == "Okay, leaving discord open."
    assert closed == []


def test_an_answer_only_counts_once(log):
    confirm, closed = Confirmation(Clock()), []
    run("close spotify", confirm, closed, log=log)
    run("yes", confirm, closed, log=log)
    run("yes", confirm, closed, log=log)                  # a stray second "yes" closes nothing
    assert closed == ["Spotify.exe"]


def test_a_stale_question_expires(log):
    clock = Clock()
    confirm, closed = Confirmation(clock, ttl=30), []
    run("close spotify", confirm, closed, log=log)
    clock.t = 31
    run("yes", confirm, closed, log=log)
    assert closed == []


def test_a_different_command_drops_the_question(log):
    confirm, closed = Confirmation(Clock()), []
    run("close spotify", confirm, closed, log=log)
    assert "It's" in run("what time is it", confirm, closed, log=log, system=SimpleNamespace(time_now=lambda: "It's noon."))
    run("yes", confirm, closed, log=log)
    assert closed == []


def test_yes_with_nothing_to_confirm_does_nothing(log):
    confirm, closed = Confirmation(Clock()), []
    assert "don't know" in run("yes", confirm, closed, log=log)
    assert closed == []


@pytest.mark.parametrize("said", ["close everything", "close all", "close the computer", "close my pc", "close it"])
def test_wide_requests_are_refused(said, log):
    confirm, closed = Confirmation(Clock()), []
    reply = run(said, confirm, closed, log=log)
    assert "won't" in reply and not getattr(reply, "expects_answer", False)


def test_only_apps_in_your_list_can_be_closed(log):
    confirm, closed = Confirmation(Clock()), []
    assert "don't have one called chrome" in run("close chrome", confirm, closed, log=log)
    assert "won't" in run("close my files", confirm, closed, log=log)         # explorer is protected
    assert "not sure how to close" in run("close downloads", confirm, closed, log=log)
    assert closed == []


def test_names_are_matched_loosely(log):
    confirm, closed = Confirmation(Clock()), []
    assert run("close vscode", confirm, closed, log=log) == "Close vs code?"
    run("yeah", confirm, closed, log=log)
    assert closed == ["Code.exe"]


def test_router_close_and_spotify():
    assert parse("close the terminal") == Command("close", "the terminal")
    assert parse("quit obs") == Command("close", "obs")
    assert parse("play bruno mars on spotify") == Command("spotify", "play", "bruno mars")
    assert parse("play warframe on steam").kind == "steam"
    assert parse("shut down the computer") is None            # still deliberately unsupported


# ------------------------------------------------------------------ taskkill
def fake(code, out="", err=""):
    return lambda cmd, **kw: SimpleNamespace(returncode=code, stdout=out, stderr=err)


def test_close_process_results():
    assert close_process("Spotify.exe", "Spotify", fake(0)) == "Closed Spotify."
    assert close_process("Spotify.exe", "Spotify", fake(128, err="not found")) == "Spotify isn't running."
    assert "wouldn't close politely" in close_process("Spotify.exe", "Spotify", fake(1, err="can only be terminated forcefully"))


def test_close_process_never_forces_and_uses_no_shell():
    seen = {}

    def runner(cmd, **kw):
        seen["cmd"], seen["kw"] = cmd, kw
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    close_process("Spotify.exe", "Spotify", runner)
    assert seen["cmd"] == ["taskkill", "/IM", "Spotify.exe"]       # no /F
    assert not seen["kw"].get("shell")


def test_close_process_off_windows_and_timeouts():
    def missing(cmd, **kw):
        raise FileNotFoundError

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 15)

    assert close_process("a.exe", "A", missing) == "I can only do that on Windows."
    assert "left it alone" in close_process("a.exe", "A", slow)


@pytest.mark.parametrize("said", ["search bruno mars on spotify", "search for bruno mars on spotify", "look up bruno mars on spotify",
                                  "find bruno mars on spotify", "play bruno mars on spotify", "hey lion, play Bruno Mars on Spotify."])
def test_every_spotify_phrasing_searches_spotify(said, log):
    opened = []
    reply = handle(said, SHORTCUTS, opener=opened.append, log_path=log)
    assert opened == ["spotify:search:bruno+mars"]
    assert "Bruno Mars" in reply or "bruno mars" in reply


def test_other_searches_are_not_taken_over(log):
    assert parse("search shoes on amazon").kind == "search"
    assert parse("play warframe on steam").kind == "steam"
