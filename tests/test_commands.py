from lion.commands import handle
from lion.config import Shortcuts

SHORTCUTS = Shortcuts(
    sites={"youtube": "https://www.youtube.com"},
    search={"amazon": "https://www.amazon.com/s?k={query}"},
    steam={"warframe": 230410},
)


class FakeOpener:
    def __init__(self):
        self.opened = []

    def __call__(self, url):
        self.opened.append(url)


def run(text, tmp_path):
    opener = FakeOpener()
    reply = handle(text, SHORTCUTS, opener=opener, log_path=tmp_path / "unknown.log")
    return reply, opener.opened


def test_steam_game_opens_steam_link(tmp_path):
    reply, opened = run("open warframe on steam", tmp_path)
    assert opened == ["steam://rungameid/230410"]
    assert "Warframe" in reply or "warframe" in reply


def test_search_url_encodes_the_query(tmp_path):
    _, opened = run("pull up hand warmers on amazon", tmp_path)
    assert opened == ["https://www.amazon.com/s?k=hand+warmers"]


def test_search_encodes_special_characters(tmp_path):
    _, opened = run("search for salt & pepper on amazon", tmp_path)
    assert "salt" in opened[0] and "&" not in opened[0].split("k=")[1]


def test_open_site(tmp_path):
    _, opened = run("open youtube", tmp_path)
    assert opened == ["https://www.youtube.com"]


def test_missing_steam_game_gives_helpful_message_and_opens_nothing(tmp_path):
    reply, opened = run("open halo on steam", tmp_path)
    assert opened == []
    assert "shortcuts.toml" in reply


def test_missing_site_gives_helpful_message(tmp_path):
    reply, opened = run("open netflix", tmp_path)
    assert opened == []
    assert "netflix" in reply


def test_unknown_command_is_logged(tmp_path):
    reply, opened = run("do a backflip", tmp_path)
    assert opened == []
    log = (tmp_path / "unknown.log").read_text()
    assert "do a backflip" in log
    assert "saved" in reply


# ------------------------------------------------------------ v0.4.0: apps, help, logging
def apps_shortcuts():
    return Shortcuts(
        sites={"youtube": "https://www.youtube.com"},
        apps={"vs code": r"C:\Code\Code.exe", "minecraft": "mc-launcher"},
        steam_library={"hades": 1145360, "portal 2": 620, "portal": 400},
    )


def run_open(text, tmp_path, shortcuts=None, launcher=None):
    opened, launched = [], []
    reply = handle(text, shortcuts or apps_shortcuts(), opener=opened.append,
                   log_path=tmp_path / "unknown.log", launcher=launcher or launched.append)
    return reply, opened, launched


def test_open_app_launches_the_program(tmp_path):
    reply, opened, launched = run_open("open vs code", tmp_path)
    assert launched == [r"C:\Code\Code.exe"] and opened == []
    assert reply == "Opening vs code."


def test_app_names_match_loosely(tmp_path):
    for phrase in ("hey jarvis, open VSCode.", "launch vs-code", "open VS Code"):
        _, _, launched = run_open(phrase, tmp_path)
        assert launched == [r"C:\Code\Code.exe"], phrase


def test_apps_win_over_sites(tmp_path):
    shortcuts = Shortcuts(sites={"music": "https://x.test"}, apps={"music": "spotify"})
    _, opened, launched = run_open("open music", tmp_path, shortcuts)
    assert launched == ["spotify"] and opened == []


def test_open_falls_back_to_a_site(tmp_path):
    _, opened, launched = run_open("open youtube", tmp_path)
    assert opened == ["https://www.youtube.com"] and launched == []


def test_open_falls_back_to_a_steam_game_without_saying_steam(tmp_path):
    reply, opened, launched = run_open("launch hades", tmp_path)
    assert opened == ["steam://rungameid/1145360"] and launched == []
    assert "Hades" in reply or "hades" in reply


def test_open_ambiguous_game_asks_which_one(tmp_path):
    reply, opened, launched = run_open("open portal", tmp_path, Shortcuts(steam_library={"portal 2": 620, "portal 2 beta": 621}))
    assert "Which one" in reply and opened == [] and launched == []


def test_unknown_open_is_logged_so_you_can_teach_it(tmp_path):
    reply, opened, launched = run_open("open photoshop", tmp_path)
    assert "[apps]" in reply and opened == [] and launched == []
    assert "open photoshop" in (tmp_path / "unknown.log").read_text()


def test_launch_failure_is_reported_not_raised(tmp_path):
    def broken(command):
        raise FileNotFoundError("not found")

    reply, _, _ = run_open("open vs code", tmp_path, launcher=broken)
    assert "couldn't start" in reply and "[apps]" in reply


def test_help_lists_what_lion_knows(tmp_path):
    reply, _, launched = run_open("what can you do", tmp_path)
    assert "vs code" in reply and "youtube" in reply and "3" in reply and launched == []


def test_open_two_things_at_once(tmp_path):
    reply, opened, launched = run_open("open vs code and youtube", tmp_path)
    assert launched == [r"C:\Code\Code.exe"] and opened == ["https://www.youtube.com"]
    assert "vs code" in reply and "youtube" in reply


def test_a_whole_name_containing_and_is_not_split(tmp_path):
    shortcuts = Shortcuts(steam_library={"plants and zombies": 3590})
    _, opened, launched = run_open("open plants and zombies", tmp_path, shortcuts)
    assert opened == ["steam://rungameid/3590"] and launched == []


def test_unknown_part_of_a_pair_is_logged_but_the_known_part_still_opens(tmp_path):
    _, _, launched = run_open("open vs code and photoshop", tmp_path)
    assert launched == [r"C:\Code\Code.exe"]
    assert "open photoshop" in (tmp_path / "unknown.log").read_text()


def test_launch_app_hides_program_output(monkeypatch):
    import subprocess

    import lion.commands as commands

    calls = {}
    monkeypatch.delattr(commands.os, "startfile", raising=False)
    monkeypatch.setattr(commands.subprocess, "Popen", lambda cmd, **kw: calls.update(cmd=cmd, **kw))
    commands.launch_app("code")
    assert calls["cmd"] == "code" and calls["stdout"] == subprocess.DEVNULL and calls["stderr"] == subprocess.DEVNULL


def test_launch_app_starts_programs_from_their_own_folder(monkeypatch, tmp_path):
    import lion.commands as commands

    exe = tmp_path / "obs64.exe"
    exe.write_text("")
    calls = []
    monkeypatch.setattr(commands.os, "startfile", lambda *a, **kw: calls.append((a, kw)), raising=False)
    commands.launch_app(str(exe))
    assert calls == [((str(exe),), {"cwd": str(tmp_path)})]


def test_launch_app_passes_links_and_names_straight_through(monkeypatch):
    import lion.commands as commands

    calls = []
    monkeypatch.setattr(commands.os, "startfile", lambda *a, **kw: calls.append((a, kw)), raising=False)
    commands.launch_app("ms-settings:")
    assert calls == [(("ms-settings:",), {})]


# ------------------------------------------------------------ questions fall back to Google
import pytest as _pytest


@_pytest.mark.parametrize("said,query", [
    ("how big is america?", "how big is america"),
    ("hey lion, what's the tallest mountain in the world", "what's the tallest mountain in the world"),
    ("who won the super bowl in 2020", "who won the super bowl in 2020"),
    ("is it going to rain tomorrow", "is it going to rain tomorrow"),
    ("google best pizza near me", "best pizza near me"),
    ("search for hiking boots", "hiking boots"),
    ("look up the capital of france", "the capital of france"),
])
def test_questions_and_google_go_to_google(said, query, tmp_path):
    opened = []
    reply = handle(said, SHORTCUTS, opener=opened.append, log_path=tmp_path / "u.log")
    assert opened == [f"https://www.google.com/search?q={query.replace(' ', '+').replace(chr(39), '%27')}"]
    assert reply == f"Searching Google for {query}."
    assert not (tmp_path / "u.log").exists()


def test_a_google_line_in_your_shortcuts_is_used(tmp_path):
    opened = []
    mine = Shortcuts(search={"google": "https://duckduckgo.com/?q={query}"})
    handle("how big is america", mine, opener=opened.append, log_path=tmp_path / "u.log")
    assert opened == ["https://duckduckgo.com/?q=how+big+is+america"]


@_pytest.mark.parametrize("said", ["what time is it", "what can you do", "what's the date", "how much time is left",
                                   "what timers do i have", "search shoes on amazon", "open the door",
                                   "color is the sky", "what", "how are", "do it", "do a backflip", "tell me a joke"])
def test_real_commands_and_short_noise_are_not_hijacked(said, tmp_path):
    opened = []
    handle(said, SHORTCUTS, opener=opened.append, log_path=tmp_path / "u.log", system=SimpleNamespaceSystem())
    assert not any("google.com" in u for u in opened)


class SimpleNamespaceSystem:
    def __getattr__(self, name):
        return lambda *a, **k: "ok"
