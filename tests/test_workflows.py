import os
import time

import pytest

from lion import commands
from lion.commands import handle, launch_app
from lion.config import Shortcuts
from lion.folders import default_folders, find_folder, newest_file
from lion.router import Command, parse

FOLDERS = {"screenshots": r"C:\Users\me\Pictures\Screenshots", "downloads": r"C:\Users\me\Downloads",
           "documents": r"C:\Users\me\Documents", "pictures": r"C:\Users\me\Pictures"}
APPS = {"opera": "opera", "my files": "explorer", "steam": "steam://open/main", "discord": "discord://",
        "vs code": "code", "premiere": r"E:\Editing\Adobe Premiere Pro.exe"}
SITES = {"gmail": "https://mail.google.com", "youtube": "https://www.youtube.com", "github": "https://github.com",
         "broken": "javascript:alert(1)"}


def shortcuts(**kw):
    base = dict(apps=APPS, sites=SITES, folders=FOLDERS, steam_library={"warframe": 230410})
    base.update(kw)
    return Shortcuts(**base)


class Rig:
    def __init__(self, tmp_path, **kw):
        self.launched, self.opened = [], []
        self.log = tmp_path / "unknown.log"
        self.shortcuts = shortcuts(**kw)

    def say(self, text):
        return handle(text, self.shortcuts, opener=self.opened.append, log_path=self.log,
                      launcher=lambda *a: self.launched.append(a))

    def logged(self):
        return self.log.read_text() if self.log.exists() else ""


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


# ------------------------------------------------------------------ routing
@pytest.mark.parametrize("said,expected", [
    ("open gmail on opera", Command("open_in", "gmail", "opera")),
    ("open gmail in opera", Command("open_in", "gmail", "opera")),
    ("start youtube with opera", Command("open_in", "youtube", "opera")),
    ("open my screenshots from my files", Command("open_in", "my screenshots", "my files")),
    ("open a new tab on opera", Command("open_in", "a new tab", "opera")),
    ("open my latest screenshot", Command("latest", "screenshot")),
    ("show me my last download", Command("latest", "download")),
    ("open the most recent video", Command("latest", "video")),
    ("run my gaming routine", Command("routine", "gaming")),
    ("start the morning routine", Command("routine", "morning")),
    ("warframe on steam", None),
])
def test_routing(said, expected):
    assert parse(said) == expected


def test_older_commands_keep_working():
    assert parse("open warframe on steam").kind == "steam"
    assert parse("search shoes on amazon").kind == "search"
    assert parse("open the volume mixer") == Command("open", "the volume mixer")
    assert parse("how do i build a workout routine").kind == "google"


# ------------------------------------------------------------------ folders
def test_find_folder_is_forgiving():
    for said in ["my downloads", "downloads", "the downloads folder", "Downloads Folder", "my download"]:
        assert find_folder(said, FOLDERS)[0] == "downloads", said
    assert find_folder("screenshot", FOLDERS)[0] == "screenshots"
    assert find_folder("recipes", FOLDERS) == (None, None)


def test_default_folders_only_lists_ones_that_exist():
    existing = {os.path.join("H", "Downloads"), os.path.join("H", "OneDrive", "Desktop"), os.path.join("H", "Pictures"),
                os.path.join("H", "Pictures", "Screenshots")}
    found = default_folders("H", isdir=lambda p: p in existing)
    assert found == {"downloads": os.path.join("H", "Downloads"), "desktop": os.path.join("H", "OneDrive", "Desktop"),
                     "pictures": os.path.join("H", "Pictures"), "screenshots": os.path.join("H", "Pictures", "Screenshots")}


def test_newest_file_ignores_hidden_and_unfinished(tmp_path):
    def make(name, age):
        f = tmp_path / name
        f.write_text("x")
        t = time.time() - age
        os.utime(f, (t, t))

    make("old.png", 500)
    make("new.png", 10)
    make("half.crdownload", 1)
    make(".hidden", 1)
    (tmp_path / "subfolder").mkdir()
    assert os.path.basename(newest_file(str(tmp_path))) == "new.png"
    assert newest_file(str(tmp_path / "missing")) is None
    empty = tmp_path / "empty"
    empty.mkdir()
    assert newest_file(str(empty)) is None


def test_open_a_folder_directly(rig):
    assert rig.say("open my screenshots") == "Opening screenshots."
    assert rig.launched == [(FOLDERS["screenshots"],)]


def test_open_a_folder_from_my_files(rig):
    assert rig.say("open my screenshots from my files") == "Opening screenshots in my files."
    assert rig.say("open my downloads from my files") == "Opening downloads in my files."
    assert rig.launched == [(FOLDERS["screenshots"],), (FOLDERS["downloads"],)]


def test_unknown_folder_in_files_is_explained_and_logged(rig):
    assert "don't know a folder called recipes" in rig.say("open recipes in my files")
    assert "recipes" in rig.logged() and rig.launched == []


# ------------------------------------------------------------------ site in a chosen app
def test_open_a_site_in_a_chosen_browser(rig):
    assert rig.say("open gmail on opera") == "Opening gmail in opera."
    assert rig.launched == [("opera", "https://mail.google.com")]
    assert rig.opened == []                                     # not the default browser


def test_new_tab_on_a_browser(rig):
    assert rig.say("open a new tab on opera") == "Opening a new window in opera."
    assert rig.launched == [("opera",)]


def test_open_in_problems_are_explained(rig):
    assert "don't have an app called firefox" in rig.say("open gmail on firefox")
    assert "don't have a site called reddit" in rig.say("open reddit on vs code")      # only browsers fall back to Google
    assert rig.launched == []
    assert "firefox" in rig.logged() and "reddit" in rig.logged()


def test_only_web_links_are_ever_passed_to_a_browser(rig):
    """A saved link that isn't http(s) is never handed to a browser; Lion searches Google for the name instead."""
    assert rig.say("open broken on opera") == "Searching Google for broken in opera."
    assert rig.launched == [("opera", "https://www.google.com/search?q=broken")]


def test_open_in_survives_a_launch_error(tmp_path):
    def boom(*a):
        raise OSError("nope")

    reply = handle("open gmail on opera", shortcuts(), opener=lambda u: None, log_path=tmp_path / "u.log", launcher=boom)
    assert "couldn't do that in opera" in reply


def test_the_old_open_paths_still_work(rig):
    assert rig.say("open my downloads and my files") .count("Opening") == 2
    assert rig.say("open youtube") == "Opening youtube." and rig.opened == ["https://www.youtube.com"]
    assert "Launching" in rig.say("open warframe") and rig.opened[-1] == "steam://rungameid/230410"
    assert rig.say("open vs code") == "Opening vs code."


# ------------------------------------------------------------------ latest file
def test_open_latest_screenshot(tmp_path):
    asked = []
    r = Rig(tmp_path)
    reply = commands.open_latest(Command("latest", "screenshot"), r.shortcuts, lambda u: None,
                                 launcher=lambda *a: r.launched.append(a),
                                 newest=lambda folder: asked.append(folder) or folder + r"\Screenshot 12.png")
    assert reply == "Opening your latest screenshot."
    assert asked == [FOLDERS["screenshots"]] and r.launched == [(FOLDERS["screenshots"] + r"\Screenshot 12.png",)]


@pytest.mark.parametrize("noun,folder", [("screenshots", "screenshots"), ("download", "downloads"), ("photo", "pictures"),
                                         ("file", "downloads"), ("document", "documents")])
def test_latest_nouns_map_to_folders(tmp_path, noun, folder):
    asked = []
    r = Rig(tmp_path)
    commands.open_latest(Command("latest", noun), r.shortcuts, lambda u: None, launcher=lambda *a: None,
                         newest=lambda f: asked.append(f) or f + "\\x")
    assert asked == [FOLDERS[folder]]


def test_latest_edge_cases(tmp_path):
    r = Rig(tmp_path, folders={"downloads": str(tmp_path)})
    assert "nothing in your downloads" in r.say("open my latest download")
    assert "don't know what your latest sandwich" in r.say("open my latest sandwich")
    assert "couldn't find your screenshots folder" in r.say("open my latest screenshot")
    assert r.launched == []


# ------------------------------------------------------------------ routines
ROUTINES = {"gaming": ["open steam", "open discord", "open gmail on opera"], "work": ["open vs code", "run my gaming routine"]}


def test_a_routine_runs_every_step(tmp_path):
    r = Rig(tmp_path, routines=ROUTINES)
    reply = r.say("run my gaming routine")
    assert reply.startswith("Starting your gaming routine.") and reply.count("Opening") == 3
    assert r.launched == [("steam://open/main",), ("discord://",), ("opera", "https://mail.google.com")]


def test_saying_just_the_routine_name_works(tmp_path):
    r = Rig(tmp_path, routines={"gaming mode": ["open steam"]})
    assert r.say("Gaming mode.").startswith("Starting your gaming mode routine.")
    assert r.say("start the gaming mode routine").startswith("Starting")


def test_a_failing_step_does_not_stop_the_rest(tmp_path):
    r = Rig(tmp_path, routines={"mix": ["open nothingatall", "open discord"]})
    reply = r.say("run my mix routine")
    assert "don't have a shortcut" in reply and r.launched == [("discord://",)]


def test_routines_cannot_start_routines(tmp_path):
    r = Rig(tmp_path, routines=ROUTINES)
    reply = r.say("do my work routine")
    assert "can't start another routine" in reply and r.launched == [("code",)]


def test_unknown_routine(tmp_path):
    r = Rig(tmp_path, routines=ROUTINES)
    reply = r.say("run my sleeping routine")
    assert "don't have a routine called sleeping" in reply and "gaming" in reply


# ------------------------------------------------------------------ launching with arguments
def test_launch_app_passes_arguments_to_windows(monkeypatch):
    calls = []
    monkeypatch.setattr(os, "startfile", lambda *a, **k: calls.append((a, k)), raising=False)
    launch_app("opera", "https://mail.google.com")
    assert calls == [(("opera",), {"arguments": "https://mail.google.com"})]


def test_launch_app_falls_back_to_the_shell_with_quoting(monkeypatch):
    def refuse(*a, **k):
        raise OSError

    ran = []
    monkeypatch.setattr(os, "startfile", refuse, raising=False)
    monkeypatch.setattr(commands.subprocess, "Popen", lambda line, **k: ran.append(line))
    launch_app(r"C:\Program Files\Opera\opera.exe", "https://mail.google.com")
    assert ran == ['"C:\\Program Files\\Opera\\opera.exe" https://mail.google.com']


def test_launch_app_refuses_quotes_in_arguments():
    with pytest.raises(ValueError):
        launch_app("opera", 'https://x.com" & calc & "')


# ------------------------------------------------------------------ sites Lion doesn't know: Google finds them
@pytest.mark.parametrize("said,target", [
    ("open example.tv on opera", "example dot tv"), ("Open Example.TV in Opera.", "example dot tv"),
    ("open www.example.com on opera", "www dot example dot com"), ("open example dot tv on opera", "example dot tv"),
])
def test_addresses_are_understood(said, target):
    assert parse(said) == Command("open_in", target, "opera")


def test_unknown_site_in_a_browser_goes_to_google_in_that_browser(rig):
    assert rig.say("open example.tv on opera") == "Searching Google for example.tv in opera."
    assert rig.launched == [("opera", "https://www.google.com/search?q=example.tv")]
    assert rig.opened == []


def test_unknown_site_on_google_uses_your_default_browser(rig):
    assert rig.say("open example.tv on google") == "Searching Google for example.tv."
    assert rig.opened == ["https://www.google.com/search?q=example.tv"] and rig.launched == []


def test_on_google_with_a_plain_name_works_too(rig):
    assert rig.say("open reddit on google") == "Searching Google for reddit."
    assert rig.opened == ["https://www.google.com/search?q=reddit"]


def test_a_site_you_saved_still_beats_google(rig):
    assert rig.say("open gmail on google") == "Opening gmail." and rig.opened == ["https://mail.google.com"]
    assert rig.say("open gmail on opera") == "Opening gmail in opera."


def test_a_bare_web_address_goes_to_google_but_ordinary_words_do_not(rig):
    assert rig.say("open example.tv") == "Searching Google for example.tv."
    assert rig.opened == ["https://www.google.com/search?q=example.tv"]
    assert "don't have a shortcut" in rig.say("open the door")
    assert len(rig.opened) == 1


def test_your_own_google_template_is_used(tmp_path):
    r = Rig(tmp_path, search={"google": "https://duckduckgo.com/?q={query}"})
    r.say("open example.tv on google")
    assert r.opened == ["https://duckduckgo.com/?q=example.tv"]


def test_spoken_words_that_merely_end_in_a_dotted_word_are_left_alone():
    assert parse("what is 1.5 hours in minutes").kind == "google"
    assert parse("set a timer for 1.5 hours").target == "set_timer"
    assert parse("hey lion, open discord.").target == "discord"
