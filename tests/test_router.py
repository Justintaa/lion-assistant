from lion.router import Command, normalize, parse


def test_normalize_strips_wake_word_and_punctuation():
    assert normalize("Hey Lion, open Warframe on Steam!") == "open warframe on steam"


def test_normalize_accepts_jarvis_wake_word():
    assert normalize("hey jarvis open youtube") == "open youtube"


def test_steam_command():
    assert parse("open warframe on steam") == Command("steam", "warframe")


def test_steam_command_with_wake_word():
    assert parse("Hey Jarvis, open Warframe on Steam") == Command("steam", "warframe")


def test_search_command():
    assert parse("pull up hand warmers on amazon") == Command("search", "amazon", "hand warmers")


def test_search_phrasing_variants():
    assert parse("look up lifting straps on amazon") == Command("search", "amazon", "lifting straps")
    assert parse("search for space documentaries on youtube") == Command("search", "youtube", "space documentaries")


def test_open_site_command():
    assert parse("open youtube") == Command("open", "youtube")
    assert parse("go to github") == Command("open", "github")


def test_steam_wins_over_generic_open():
    assert parse("open warframe on steam").kind == "steam"


def test_unknown_sentence_returns_none():
    assert parse("do a backflip") is None and parse("tell me a joke") is None
    assert parse("") is None


def test_scan_commands():
    assert parse("rescan games") == Command("scan", "")
    assert parse("Hey Lion, scan my steam games") == Command("scan", "")
    assert parse("refresh library") == Command("scan", "")


def test_help_commands():
    for phrase in ("help", "what can you do", "hey jarvis, what can you do?", "list my apps"):
        assert parse(phrase).kind == "help", phrase


import pytest


@pytest.mark.parametrize("verb", ["open", "start", "launch", "run", "load", "fire up", "boot up", "bring up", "go to", "pull up"])
def test_every_opening_verb_means_the_same_thing(verb):
    assert parse(f"{verb} vs code") == Command(kind="open", target="vs code")
    assert parse(f"hey lion, {verb} Discord!") == Command(kind="open", target="discord")


@pytest.mark.parametrize("verb", ["open", "start", "launch", "run", "play"])
def test_games_on_steam_accept_the_same_verbs(verb):
    assert parse(f"{verb} warframe on steam") == Command(kind="steam", target="warframe")


def test_new_verbs_do_not_break_other_commands():
    assert parse("start") is None and parse("run") is None      # a verb with nothing to open is not a command
    assert parse("search start on amazon").kind == "search"
    assert parse("play").kind == "system"                          # still play/pause


@pytest.mark.parametrize("said,expected", [
    ("can you check the date?", Command("system", "date_today")),
    ("Could you please tell me the time", Command("system", "time_now")),
    ("hey lion, please open discord", Command("open", "discord")),
    ("open spotify for me", Command("open", "spotify")),
    ("would you start vs code please", Command("open", "vs code")),
    ("locked computer", Command("system", "lock")),
    ("lock my computer please", Command("system", "lock")),
])
def test_polite_phrasing_and_common_mishearings(said, expected):
    assert parse(said) == expected
