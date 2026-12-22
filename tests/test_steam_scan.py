from pathlib import Path

import pytest

from lion.commands import handle
from lion.config import Shortcuts
from lion.steam_scan import (
    find_game,
    library_folders,
    normalize_name,
    parse_vdf,
    scan_steam_library,
)

MODERN_LIBRARYFOLDERS = '''"libraryfolders"
{
    "0"
    {
        "path"      "{main}"
        "label"     ""
    }
    "1"
    {
        "path"      "{second}"
    }
}
'''

def vdf_path(path):
    """Write a path the way Steam does in .vdf files: backslashes doubled."""
    return str(path).replace("\\", "\\\\")


def manifest(app_id, name, flags=4):
    return f'''"AppState"
{{
    "appid"     "{app_id}"
    "name"      "{name}"
    "StateFlags"        "{flags}"
}}
'''


@pytest.fixture
def steam(tmp_path):
    """A fake Steam install with two libraries (like a C: drive and a D: drive)."""
    main, second = tmp_path / "Steam", tmp_path / "SteamLibrary"
    for root in (main, second):
        (root / "steamapps").mkdir(parents=True)
    (main / "steamapps" / "libraryfolders.vdf").write_text(
        MODERN_LIBRARYFOLDERS.replace("{main}", vdf_path(main)).replace("{second}", vdf_path(second)), encoding="utf-8"
    )
    games = {
        main: [(230410, "Warframe"), (228980, "Steamworks Common Redistributables"),
               (1245620, "ELDEN RING")],
        second: [(1817070, "Marvel\u2019s Spider-Man Remastered"), (730, "Counter-Strike 2"),
                 (1091500, "Cyberpunk 2077\u00ae")],
    }
    for root, items in games.items():
        for app_id, name in items:
            (root / "steamapps" / f"appmanifest_{app_id}.acf").write_text(manifest(app_id, name), encoding="utf-8")
    return main


# ------------------------------------------------------------------ parsing
def test_parse_vdf_nested_and_case_insensitive_keys():
    data = parse_vdf('"AppState" { "AppID" "42" "name" "A Game" "Inner" { "x" "y" } }')
    assert data["appstate"]["appid"] == "42"
    assert data["appstate"]["inner"] == {"x": "y"}


def test_parse_vdf_unescapes_windows_paths():
    data = parse_vdf(r'"path" "D:\\Games\\Steam"')
    assert data["path"] == r"D:\Games\Steam"


def test_parse_vdf_ignores_garbage():
    assert parse_vdf("") == {}
    assert parse_vdf("not vdf at all") == {}


# --------------------------------------------------------------- libraries
def test_library_folders_reads_every_drive(steam, tmp_path):
    assert library_folders(steam) == [steam, tmp_path / "SteamLibrary"]


def test_library_folders_supports_old_format(tmp_path):
    main, other = tmp_path / "Steam", tmp_path / "Other"
    for root in (main, other):
        (root / "steamapps").mkdir(parents=True)
    (main / "steamapps" / "libraryfolders.vdf").write_text(f'"LibraryFolders" {{ "TimeNextStatsReport" "1" "1" "{vdf_path(other)}" }}', encoding="utf-8")
    assert library_folders(main) == [main, other]


def test_library_folders_without_vdf_returns_just_the_root(tmp_path):
    (tmp_path / "steamapps").mkdir()
    assert library_folders(tmp_path) == [tmp_path]


# ----------------------------------------------------------------- scanning
def test_scan_finds_games_on_all_drives(steam):
    library = scan_steam_library(str(steam))
    assert library["warframe"] == 230410
    assert library["marvels spider man remastered"] == 1817070
    assert library["cyberpunk 2077"] == 1091500


def test_scan_skips_steam_helper_packages(steam):
    assert not any("redistributables" in name for name in scan_steam_library(str(steam)))


def test_scan_skips_corrupt_manifests(steam):
    (steam / "steamapps" / "appmanifest_999.acf").write_text('"AppState" { "appid" "oops" "name" "Broken" }', encoding="utf-8")
    assert "broken" not in scan_steam_library(str(steam))


def test_scan_with_no_steam_returns_empty(monkeypatch):
    monkeypatch.setattr("lion.steam_scan.find_steam_root", lambda configured=None: None)
    assert scan_steam_library() == {}


def test_env_var_can_point_to_steam(steam, monkeypatch):
    monkeypatch.setenv("LION_STEAM_PATH", str(steam))
    assert scan_steam_library()["warframe"] == 230410


# ------------------------------------------------------------- name matching
def test_normalize_name():
    assert normalize_name("Marvel\u2019s Spider-Man\u2122 Remastered") == "marvels spider man remastered"


LIBRARY = {
    "warframe": 230410,
    "marvels spider man remastered": 1817070,
    "counter strike 2": 730,
    "halo infinite": 1,
    "halo the master chief collection": 2,
}


def test_exact_match():
    assert find_game("Warframe", LIBRARY).app_id == 230410


def test_partial_name_matches_the_only_candidate():
    match = find_game("spider-man", LIBRARY)
    assert (match.status, match.app_id) == ("found", 1817070)


def test_words_in_any_order_match():
    assert find_game("remastered spider man", LIBRARY).app_id == 1817070


def test_spoken_spacing_matches():
    assert find_game("war frame", LIBRARY).app_id == 230410
    assert find_game("counter strike 2", LIBRARY).app_id == 730


def test_small_misspelling_matches():
    assert find_game("warfrme", LIBRARY).app_id == 230410


def test_several_candidates_are_ambiguous():
    match = find_game("halo", LIBRARY)
    assert match.status == "ambiguous"
    assert match.options == ["halo infinite", "halo the master chief collection"]


def test_no_match():
    assert find_game("minecraft", LIBRARY).status == "none"
    assert find_game("anything", {}).status == "none"
    assert find_game("", LIBRARY).status == "none"


# ------------------------------------------------- end to end through handle()
class FakeOpener:
    def __init__(self):
        self.opened = []

    def __call__(self, url):
        self.opened.append(url)


def run(text, shortcuts, tmp_path):
    opener = FakeOpener()
    reply = handle(text, shortcuts, opener=opener, log_path=tmp_path / "unknown.log")
    return reply, opener.opened


def test_open_scanned_game_by_partial_name(steam, tmp_path):
    shortcuts = Shortcuts(steam_library=scan_steam_library(str(steam)))
    reply, opened = run("open spider man on steam", shortcuts, tmp_path)
    assert opened == ["steam://rungameid/1817070"]
    assert "spider man" in reply


def test_manual_nickname_beats_scanned_library(tmp_path):
    shortcuts = Shortcuts(steam={"cs2": 730}, steam_library={"cs2 beta": 999})
    _, opened = run("open cs2 on steam", shortcuts, tmp_path)
    assert opened == ["steam://rungameid/730"]


def test_ambiguous_game_asks_which_one_and_opens_nothing(tmp_path):
    shortcuts = Shortcuts(steam_library=LIBRARY)
    reply, opened = run("open halo on steam", shortcuts, tmp_path)
    assert opened == []
    assert "halo infinite" in reply


def test_unknown_game_suggests_rescan(tmp_path):
    reply, opened = run("open minecraft on steam", Shortcuts(steam_library=LIBRARY), tmp_path)
    assert opened == []
    assert "rescan games" in reply


def test_rescan_command_refreshes_the_library(steam, tmp_path):
    shortcuts = Shortcuts(steam_path=str(steam))
    reply, _ = run("rescan games", shortcuts, tmp_path)
    assert reply == "Found 5 Steam games."
    assert shortcuts.steam_library["elden ring"] == 1245620


def test_rescan_without_steam_explains_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setattr("lion.commands.scan_steam_library", lambda path: {})
    reply, _ = run("scan games", Shortcuts(), tmp_path)
    assert "steam_path" in reply
