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
