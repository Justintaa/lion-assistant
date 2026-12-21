import json
import socket
import threading
import urllib.parse
import urllib.request

import pytest

from lion.commands import handle
from lion.config import Shortcuts
from lion.router import Command, parse
from lion.spotify import (NotConnected, SpotifyClient, SpotifyError, build_auth_url, login, make_pkce)


class FakeSpotify:
    """Pretends to be accounts.spotify.com and api.spotify.com. Records every call."""

    def __init__(self):
        self.calls = []
        self.play_statuses = [204]
        self.devices = [{"id": "pc1", "type": "Computer", "is_active": True}]
        self.search_result = {"artists": {"items": []}, "tracks": {"items": []}}
        self.token_status = 200
        self.expire_next_call = False

    def __call__(self, method, url, headers=None, data=None, timeout=15):
        path = urllib.parse.urlparse(url).path
        self.calls.append((method, url, headers or {}, data))
        if path.endswith("/api/token"):
            return self.token_status, {"access_token": "NEW", "expires_in": 3600} if self.token_status == 200 else {"error": "invalid_grant"}
        if self.expire_next_call and headers and headers.get("Authorization") == "Bearer OLD":
            self.expire_next_call = False
            return 401, {}
        if path.endswith("/search"):
            return 200, self.search_result
        if path.endswith("/me/player/devices"):
            return 200, {"devices": self.devices}
        if path.endswith("/me/player/play"):
            return (self.play_statuses.pop(0) if len(self.play_statuses) > 1 else self.play_statuses[0]), {}
        return 404, {}

    def plays(self):
        return [c for c in self.calls if c[0] == "PUT"]


def artist(name, uri="spotify:artist:1"):
    return {"name": name, "uri": uri}


def track(name, by="Someone", uri="spotify:track:9"):
    return {"name": name, "uri": uri, "artists": [{"name": by}]}


@pytest.fixture
def fake():
    return FakeSpotify()


@pytest.fixture
def client(tmp_path, fake):
    path = tmp_path / "spotify.json"
    path.write_text(json.dumps({"access_token": "OLD", "refresh_token": "R1", "expires_at": 10_000}), encoding="utf-8")
    return SpotifyClient("CID", path, http=fake, now=lambda: 1000, sleep=lambda s: None)


# ------------------------------------------------------------------ login pieces
def test_pkce_pair_matches():
    import base64, hashlib

    verifier, challenge = make_pkce()
    assert 43 <= len(verifier) <= 128
    assert challenge == base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def test_auth_url_has_what_spotify_requires():
    url = urllib.parse.urlparse(build_auth_url("CID", "CH", "ST"))
    q = urllib.parse.parse_qs(url.query)
    assert q["client_id"] == ["CID"] and q["code_challenge"] == ["CH"] and q["state"] == ["ST"]
    assert q["code_challenge_method"] == ["S256"] and q["response_type"] == ["code"]
    assert q["redirect_uri"] == ["http://127.0.0.1:8888/callback"]          # never localhost
    assert "user-modify-playback-state" in q["scope"][0]


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _browser(port, code="THECODE", bad_state=False):
    """A fake browser: reads the login URL Lion opened and 'approves' it by visiting the callback."""
    def opener(url):
        state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
        target = f"http://127.0.0.1:{port}/callback?code={code}&state={'wrong' if bad_state else state}"
        threading.Thread(target=lambda: urllib.request.urlopen(target, timeout=5).read(), daemon=True).start()
    return opener


def test_login_catches_the_code_and_saves_tokens(tmp_path, fake):
    fake.token_status = 200
    port = _free_port()
    saved = tmp_path / "data" / "spotify.json"
    message = login("CID", http=fake, opener=_browser(port), token_path=saved, port=port, print_fn=lambda t: None, now=lambda: 500)
    assert "Connected to Spotify" in message
    tokens = json.loads(saved.read_text())
    assert tokens["access_token"] == "NEW" and tokens["expires_at"] == 4100
    body = urllib.parse.parse_qs(fake.calls[0][3].decode())
    assert body["code"] == ["THECODE"] and body["client_id"] == ["CID"]
    assert body["grant_type"] == ["authorization_code"] and len(body["code_verifier"][0]) >= 43
    assert "client_secret" not in body                                      # PKCE: no secret needed


def test_login_rejects_a_callback_with_the_wrong_state(tmp_path, fake):
    port = _free_port()
    with pytest.raises(SpotifyError):
        login("CID", http=fake, opener=_browser(port, bad_state=True), token_path=tmp_path / "t.json", port=port, print_fn=lambda t: None)
    assert not (tmp_path / "t.json").exists() and fake.calls == []          # nothing was exchanged


def test_login_gives_up_if_nobody_approves(tmp_path, fake):
    port = _free_port()
    with pytest.raises(SpotifyError, match="never finished"):
        login("CID", http=fake, opener=lambda u: None, token_path=tmp_path / "t.json", port=port, timeout=0.6, print_fn=lambda t: None)


def test_login_reports_a_busy_port(tmp_path, fake):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        with pytest.raises(SpotifyError, match="busy"):
            login("CID", http=fake, opener=lambda u: None, token_path=tmp_path / "t.json", port=busy.getsockname()[1], print_fn=lambda t: None)


# ------------------------------------------------------------------ finding music
def test_an_artist_name_plays_the_artist(client, fake):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}, "tracks": {"items": [track("Locked Out of Heaven", "Bruno Mars")]}}
    assert client.play("bruno mars", lambda u: None) == "Playing Bruno Mars."
    assert json.loads(fake.plays()[0][3]) == {"context_uri": "spotify:artist:1"}


def test_a_song_name_plays_the_song(client, fake):
    fake.search_result = {"artists": {"items": [artist("Uptown Band")]}, "tracks": {"items": [track("Uptown Funk", "Mark Ronson", "spotify:track:77")]}}
    assert client.play("uptown funk", lambda u: None) == "Playing Uptown Funk by Mark Ronson."
    assert json.loads(fake.plays()[0][3]) == {"uris": ["spotify:track:77"]}


def test_song_by_artist_searches_that_exact_pair(client, fake):
    fake.search_result = {"tracks": {"items": [track("Thriller", "Michael Jackson")]}}
    assert client.play("thriller by michael jackson", lambda u: None) == "Playing Thriller by Michael Jackson."
    query = urllib.parse.parse_qs(urllib.parse.urlparse(fake.calls[0][1]).query)
    assert query["q"] == ["track:thriller artist:michael jackson"] and query["type"] == ["track"]


def test_a_song_that_shares_a_name_with_an_artist_is_still_the_song(client, fake):
    fake.search_result = {"artists": {"items": [artist("Thriller Killer Band")]}, "tracks": {"items": [track("Thriller", "Michael Jackson")]}}
    assert client.play("thriller", lambda u: None).startswith("Playing Thriller by")


def test_nothing_found(client, fake):
    assert client.play("asdkjh qwe", lambda u: None) == "I couldn't find asdkjh qwe on Spotify."
    assert fake.plays() == []


# ------------------------------------------------------------------ devices and errors
def test_no_active_device_uses_the_pc_player(client, fake):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    fake.play_statuses = [404, 204]
    fake.devices = [{"id": "phone", "type": "Smartphone", "is_active": False}, {"id": "pc1", "type": "Computer", "is_active": False}]
    assert client.play("bruno mars", lambda u: None) == "Playing Bruno Mars."
    assert "device_id=pc1" in fake.plays()[1][1]


def test_spotify_closed_gets_launched_then_played(client, fake):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    fake.play_statuses = [404, 204]
    fake.devices = []
    launched = []

    def opener(url):
        launched.append(url)
        fake.devices = [{"id": "pc1", "type": "Computer", "is_active": False}]       # Spotify "starts"

    assert client.play("bruno mars", opener) == "Playing Bruno Mars."
    assert launched == ["spotify:"]


def test_spotify_never_opens_gives_a_clear_answer(client, fake):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    fake.play_statuses, fake.devices = [404], []
    with pytest.raises(SpotifyError, match="Open Spotify on your PC"):
        client.play("bruno mars", lambda u: None)


@pytest.mark.parametrize("status,words", [(403, "Premium"), (429, "busy"), (500, "500")])
def test_playback_errors_are_explained(client, fake, status, words):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    fake.play_statuses = [status]
    with pytest.raises(SpotifyError, match=words):
        client.play("bruno mars", lambda u: None)


# ------------------------------------------------------------------ tokens
def test_an_expired_token_is_refreshed_first(tmp_path, fake):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"access_token": "OLD", "refresh_token": "R1", "expires_at": 500}), encoding="utf-8")
    client = SpotifyClient("CID", path, http=fake, now=lambda: 1000, sleep=lambda s: None)
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    client.play("bruno mars", lambda u: None)
    assert "/api/token" in fake.calls[0][1]
    assert json.loads(path.read_text())["refresh_token"] == "R1"                 # kept when Spotify sends no new one
    assert fake.calls[1][2]["Authorization"] == "Bearer NEW"


def test_a_rejected_token_is_refreshed_once_and_retried(client, fake):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    fake.expire_next_call = True
    assert client.play("bruno mars", lambda u: None) == "Playing Bruno Mars."


def test_no_login_yet(tmp_path, fake):
    with pytest.raises(NotConnected):
        SpotifyClient("CID", tmp_path / "none.json", http=fake).play("x", lambda u: None)


def test_a_dead_refresh_token_asks_for_a_new_login(client, fake):
    fake.token_status = 400
    client.token_path.write_text(json.dumps({"access_token": "OLD", "refresh_token": "R1", "expires_at": 0}), encoding="utf-8")
    with pytest.raises(NotConnected):
        client.play("x", lambda u: None)


# ------------------------------------------------------------------ through handle()
def run(text, client_id=None, spotify=None, tmp=None):
    opened = []
    reply = handle(text, Shortcuts(spotify_client_id=client_id), opener=opened.append, log_path=tmp / "u.log", spotify=spotify)
    return reply, opened


def test_play_really_plays_when_connected(client, fake, tmp_path):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    reply, opened = run("play Bruno Mars on Spotify", "CID", client, tmp_path)
    assert reply == "Playing Bruno Mars." and opened == []


def test_search_only_opens_the_search_page_even_when_connected(client, fake, tmp_path):
    reply, opened = run("search bruno mars on spotify", "CID", client, tmp_path)
    assert opened == ["spotify:search:bruno+mars"] and fake.plays() == []


def test_without_a_client_id_play_falls_back_to_search(tmp_path):
    reply, opened = run("play bruno mars on spotify", None, None, tmp_path)
    assert opened == ["spotify:search:bruno+mars"] and "Press play" in reply


def test_not_logged_in_yet_falls_back_and_says_so(tmp_path, fake):
    nobody = SpotifyClient("CID", tmp_path / "none.json", http=fake)
    reply, opened = run("play bruno mars on spotify", "CID", nobody, tmp_path)
    assert opened == ["spotify:search:bruno+mars"] and "isn't connected" in reply


def test_spotify_errors_become_replies_not_crashes(client, fake, tmp_path):
    fake.search_result = {"artists": {"items": [artist("Bruno Mars")]}}
    fake.play_statuses = [403]
    reply, _ = run("play bruno mars on spotify", "CID", client, tmp_path)
    assert "Premium" in reply


def test_routing():
    assert parse("play bruno mars on spotify") == Command("spotify", "play", "bruno mars")
    assert parse("put on thriller by michael jackson on spotify") == Command("spotify", "play", "thriller by michael jackson")
    assert parse("search for bruno mars on spotify") == Command("spotify", "search", "bruno mars")
    assert parse("find drake on spotify") == Command("spotify", "search", "drake")
