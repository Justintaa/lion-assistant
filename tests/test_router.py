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
    assert parse("what is the weather like") is None
    assert parse("") is None


def test_scan_commands():
    assert parse("rescan games") == Command("scan", "")
    assert parse("Hey Lion, scan my steam games") == Command("scan", "")
    assert parse("refresh library") == Command("scan", "")


def test_help_commands():
    for phrase in ("help", "what can you do", "hey jarvis, what can you do?", "list my apps"):
        assert parse(phrase).kind == "help", phrase
