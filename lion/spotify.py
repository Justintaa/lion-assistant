"""Real Spotify playback: "play Bruno Mars on Spotify" starts playing, no clicking.

Uses Spotify's official Web API with the PKCE login, so Lion never needs your client secret and your
password never touches Lion. One-time setup: create a free app at developer.spotify.com/dashboard, put its
Client ID in config/shortcuts.toml (`spotify_client_id`), then run `main.py --spotify-login`.
Needs Spotify Premium (Spotify's rule for controlling playback, and for developer apps).
The login tokens are kept in data/spotify.json, which is never committed.
"""
from __future__ import annotations

import base64
import hashlib
import http.server as http_server
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from .config import ROOT

TOKEN_PATH = ROOT / "data" / "spotify.json"
REDIRECT_PORT = 8888
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"      # Spotify rejects "localhost"; 127.0.0.1 is required
SCOPES = "user-modify-playback-state user-read-playback-state"
AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"

SETUP_STEPS = f"""To let Lion play music, set up Spotify once (about 3 minutes):
  1. Go to https://developer.spotify.com/dashboard and log in with your Premium account.
  2. Click "Create app". Any name and description. Under Redirect URIs add exactly:  {REDIRECT_URI}
     (tick "Web API", accept the terms, Save)
  3. Open the app's Settings and copy the Client ID (you do NOT need the secret).
  4. In config/shortcuts.toml, under [settings], add this line (paste your ID):
         spotify_client_id = "your client id"
  5. Run:  .\\.venv\\Scripts\\python main.py --spotify-login"""


class SpotifyError(Exception):
    """Something to tell the user in plain words."""


class NotConnected(SpotifyError):
    """No saved login yet (or it expired for good)."""


Http = Callable[..., "tuple[int, dict]"]


def default_http(method: str, url: str, headers: dict | None = None, data: bytes | None = None,
                 timeout: float = 15) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            return response.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as error:
        body = error.read()
        try:
            return error.code, (json.loads(body) if body else {})
        except ValueError:
            return error.code, {}
    except (urllib.error.URLError, TimeoutError, OSError):
        raise SpotifyError("I couldn't reach Spotify. Check your internet connection.")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make_pkce() -> tuple[str, str]:
    """A random secret (verifier) and its fingerprint (challenge), as Spotify's PKCE login wants."""
    verifier = secrets.token_urlsafe(64)
    return verifier, _b64url(hashlib.sha256(verifier.encode()).digest())


def build_auth_url(client_id: str, challenge: str, state: str) -> str:
    query = urllib.parse.urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": REDIRECT_URI, "scope": SCOPES,
        "code_challenge_method": "S256", "code_challenge": challenge, "state": state,
    })
    return f"{AUTH_URL}?{query}"


def _form(values: dict) -> tuple[bytes, dict]:
    return urllib.parse.urlencode(values).encode(), {"Content-Type": "application/x-www-form-urlencoded"}


def _save_tokens(path: Path, data: dict, previous_refresh: str | None, now: float) -> dict:
    tokens = {
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token") or previous_refresh,    # Spotify only sometimes sends a new one
        "expires_at": now + int(data.get("expires_in", 3600)),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tokens), encoding="utf-8")
    return tokens


def login(client_id: str, *, http: Http = default_http, opener: Callable[[str], object] | None = None,
          token_path: Path = TOKEN_PATH, timeout: float = 180.0, port: int = REDIRECT_PORT,
          print_fn: Callable[[str], None] = print, now: Callable[[], float] = time.time) -> str:
    """Open the browser for you to approve Lion, catch the answer on 127.0.0.1, and save the tokens."""
    import webbrowser

    opener = opener or webbrowser.open
    verifier, challenge = make_pkce()
    state = secrets.token_urlsafe(16)
    result: dict = {}

    class Catcher(http_server.BaseHTTPRequestHandler):
        def do_GET(self):                                   # noqa: N802 (name required by http.server)
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if urllib.parse.urlparse(self.path).path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            result.update({k: v[0] for k, v in query.items()})
            ok = "code" in query and query.get("state", [""])[0] == state
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write((b"<h2>Lion is connected to Spotify. You can close this tab.</h2>" if ok
                              else b"<h2>That didn't work. Go back to Lion and try again.</h2>"))

        def log_message(self, *args):                       # keep the console quiet
            pass

    try:
        server = http_server.HTTPServer(("127.0.0.1", port), Catcher)
    except OSError:
        raise SpotifyError(f"Port {port} is busy. Close whatever is using it and try again.")
    server.timeout = 0.5
    print_fn("Opening Spotify's login page in your browser. Approve Lion there...")
    opener(build_auth_url(client_id, challenge, state))

    deadline = time.monotonic() + timeout
    try:
        while not result and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()

    if not result:
        raise SpotifyError("I waited, but the login never finished. Run the login again when you're ready.")
    if result.get("state") != state or "code" not in result:
        raise SpotifyError(f"Spotify login didn't work ({result.get('error', 'no code returned')}).")

    body, headers = _form({"client_id": client_id, "grant_type": "authorization_code", "code": result["code"],
                           "redirect_uri": REDIRECT_URI, "code_verifier": verifier})
    status, data = http("POST", TOKEN_URL, headers, body)
    if status != 200 or "access_token" not in data:
        raise SpotifyError(f"Spotify wouldn't finish the login ({data.get('error_description') or status}).")
    _save_tokens(token_path, data, None, now())
    return "Connected to Spotify. You can now say: hey lion, play <song or artist> on Spotify."


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


class SpotifyClient:
    def __init__(self, client_id: str, token_path: Path = TOKEN_PATH, http: Http = default_http,
                 now: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep):
        self.client_id = client_id
        self.token_path = Path(token_path)
        self._http = http
        self._now = now
        self._sleep = sleep

    # --- tokens
    def _load(self) -> dict:
        try:
            return json.loads(self.token_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            raise NotConnected("Spotify isn't connected yet.")

    def _refresh(self, tokens: dict) -> dict:
        if not tokens.get("refresh_token"):
            raise NotConnected("Spotify needs you to log in again.")
        body, headers = _form({"client_id": self.client_id, "grant_type": "refresh_token",
                               "refresh_token": tokens["refresh_token"]})
        status, data = self._http("POST", TOKEN_URL, headers, body)
        if status != 200 or "access_token" not in data:
            raise NotConnected("Spotify needs you to log in again.")
        return _save_tokens(self.token_path, data, tokens["refresh_token"], self._now())

    def _access_token(self, force_refresh: bool = False) -> str:
        tokens = self._load()
        if force_refresh or tokens.get("expires_at", 0) - 60 < self._now():
            tokens = self._refresh(tokens)
        return tokens["access_token"]

    def _call(self, method: str, path: str, params: dict | None = None, body: dict | None = None,
              _retried: bool = False) -> tuple[int, dict]:
        url = API + path + (("?" + urllib.parse.urlencode(params)) if params else "")
        headers = {"Authorization": f"Bearer {self._access_token(force_refresh=_retried)}"}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        status, payload = self._http(method, url, headers, data)
        if status == 401 and not _retried:
            return self._call(method, path, params, body, _retried=True)
        return status, payload

    # --- finding music
    def find(self, query: str) -> tuple[str, str, str] | None:
        """Returns (kind, uri, spoken name) for the best match, or None."""
        by = re.match(r"^(?P<title>.+?) by (?P<artist>.+)$", query)
        if by:
            status, data = self._call("GET", "/search", {"q": f"track:{by['title']} artist:{by['artist']}", "type": "track", "limit": 5})
            tracks = (data.get("tracks") or {}).get("items") or []
            if status == 200 and tracks:
                return self._track(tracks[0])
        status, data = self._call("GET", "/search", {"q": query, "type": "artist,track", "limit": 5})
        if status != 200:
            raise SpotifyError(f"Spotify's search said no ({status}).")
        artists = (data.get("artists") or {}).get("items") or []
        tracks = (data.get("tracks") or {}).get("items") or []
        wanted = _norm(query)
        if artists:
            name = _norm(artists[0]["name"])
            exact_track = bool(tracks) and _norm(tracks[0]["name"]) == wanted
            if name == wanted or (wanted in name and len(wanted) >= 4 and not exact_track):
                return "artist", artists[0]["uri"], artists[0]["name"]
        if tracks:
            return self._track(tracks[0])
        if artists:
            return "artist", artists[0]["uri"], artists[0]["name"]
        return None

    @staticmethod
    def _track(track: dict) -> tuple[str, str, str]:
        artist = (track.get("artists") or [{}])[0].get("name")
        return "track", track["uri"], f"{track['name']} by {artist}" if artist else track["name"]

    # --- playing it
    def _devices(self) -> list[dict]:
        status, data = self._call("GET", "/me/player/devices")
        return data.get("devices", []) if status == 200 else []

    def _start(self, body: dict, opener: Callable[[str], object]) -> None:
        status, data = self._call("PUT", "/me/player/play", body=body)
        if status == 404:                                    # nothing is open to play on: wake up Spotify and retry
            devices = self._devices()
            if not devices:
                opener("spotify:")
                for _ in range(12):
                    self._sleep(1)
                    devices = self._devices()
                    if devices:
                        break
            if not devices:
                raise SpotifyError("I couldn't find an open Spotify. Open Spotify on your PC and try again.")
            device = next((d for d in devices if d.get("is_active")), None) or \
                next((d for d in devices if d.get("type") == "Computer"), devices[0])
            status, data = self._call("PUT", "/me/player/play", {"device_id": device["id"]}, body)
        if status in (200, 202, 204):
            return
        if status == 403:
            raise SpotifyError("Spotify wouldn't allow that. Controlling playback needs Spotify Premium.")
        if status == 429:
            raise SpotifyError("Spotify is busy right now. Try again in a moment.")
        raise SpotifyError(f"Spotify said no ({status}).")

    def play(self, query: str, opener: Callable[[str], object]) -> str:
        found = self.find(query)
        if not found:
            return f"I couldn't find {query} on Spotify."
        kind, uri, name = found
        self._start({"context_uri": uri} if kind == "artist" else {"uris": [uri]}, opener)
        return f"Playing {name}."
