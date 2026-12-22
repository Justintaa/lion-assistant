"""Loads your personal shortcuts.

Looks for config/shortcuts.toml first (your private file, gitignored) and
falls back to config/shortcuts.example.toml so a fresh clone still works.
Needs Python 3.11+ (tomllib is in the standard library).
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .folders import default_folders

DEFAULT_WAKE_REPLIES = ["Yes?", "Yes, sir?", "What's up?", "Go ahead."]

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


@dataclass
class Shortcuts:
    sites: dict[str, str] = field(default_factory=dict)    # "youtube" -> URL
    search: dict[str, str] = field(default_factory=dict)   # "amazon"  -> URL with {query}
    apps: dict[str, str] = field(default_factory=dict)     # "vs code" -> program path, command, or link
    folders: dict[str, str] = field(default_factory=dict)  # "screenshots" -> folder path (the usual ones are found for you)
    routines: dict[str, list[str]] = field(default_factory=dict)  # "gaming" -> ["open steam", "open discord"]
    steam: dict[str, int] = field(default_factory=dict)    # "warframe" -> Steam app id (your overrides)
    steam_library: dict[str, int] = field(default_factory=dict)  # found by scanning Steam (not from this file)
    app_library: dict[str, str] = field(default_factory=dict)    # found by scanning Windows (not from this file)
    steam_path: str | None = None                          # optional: where Steam is installed
    stt_model: str = "base.en"                             # speech model: "base.en" (fast) or "small.en" (more accurate)
    wake_word: str = "hey_jarvis"                          # openWakeWord model: hey_jarvis, alexa, hey_mycroft, hey_rhasspy
    wake_engine: str = "openwakeword"                      # "openwakeword" (hey jarvis etc.) or "vosk" (any phrase you choose)
    wake_phrase: str = "hey lion"                          # the phrase, when wake_engine = "vosk"
    wake_mode: str = "careful"                             # vosk only: "careful" (fewer false wakes) or "fast" (reacts mid-word)
    wake_threshold: float = 0.5                            # lower = triggers more easily, higher = fewer false alarms
    input_device: int | str | None = None                  # microphone number or name; None = Windows default
    speak: bool = True                                     # speak replies out loud in --voice and --listen modes
    speech_rate: int = 1                                   # -10 (slow) to 10 (fast)
    speech_voice: str | None = None                        # a Windows voice name from `main.py --voices`; None = default
    speech_engine: str = "piper"                           # "piper" (natural, downloads a voice once) or "windows"
    piper_voice: str = "en_GB-alan-medium"                 # which Piper voice to use
    wake_replies: list[str] = field(default_factory=lambda: list(DEFAULT_WAKE_REPLIES))  # said when it hears its name
    spotify_client_id: str | None = None                   # makes "play X on Spotify" really play (see README)
    weather_city: str | None = None                        # makes "what's the weather" spoken (else it opens Google)
    weather_region: str | None = None                      # e.g. "Illinois", to pick the right city
    weather_units: str = "fahrenheit"                      # or "celsius"
    speech_pitch: int = 0                                  # negative = deeper voice, positive = higher (about -20 to 20)


def load_shortcuts(path: Path | None = None) -> Shortcuts:
    if path is None:
        private = CONFIG_DIR / "shortcuts.toml"
        path = private if private.exists() else CONFIG_DIR / "shortcuts.example.toml"
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return Shortcuts(
        sites={k.lower(): v for k, v in data.get("sites", {}).items()},
        search={k.lower(): v for k, v in data.get("search", {}).items()},
        apps={k.lower(): str(v) for k, v in data.get("apps", {}).items()},
        folders={**default_folders(), **{k.lower(): str(v) for k, v in data.get("folders", {}).items()}},
        routines={k.lower(): [str(step) for step in v] for k, v in data.get("routines", {}).items()},
        steam={k.lower(): int(v) for k, v in data.get("steam", {}).items()},
        steam_path=data.get("settings", {}).get("steam_path"),
        stt_model=data.get("settings", {}).get("stt_model", "base.en"),
        wake_word=data.get("settings", {}).get("wake_word", "hey_jarvis"),
        wake_engine=str(data.get("settings", {}).get("wake_engine", "openwakeword")).lower(),
        wake_phrase=str(data.get("settings", {}).get("wake_phrase", "hey lion")),
        wake_mode=str(data.get("settings", {}).get("wake_mode", "careful")).lower(),
        wake_threshold=float(data.get("settings", {}).get("wake_threshold", 0.5)),
        input_device=data.get("settings", {}).get("input_device"),
        speak=bool(data.get("settings", {}).get("speak", True)),
        speech_rate=int(data.get("settings", {}).get("speech_rate", 1)),
        speech_voice=data.get("settings", {}).get("speech_voice"),
        speech_engine=str(data.get("settings", {}).get("speech_engine", "piper")).lower(),
        piper_voice=str(data.get("settings", {}).get("piper_voice", "en_GB-alan-medium")),
        speech_pitch=int(data.get("settings", {}).get("speech_pitch", 0)),
        weather_city=(str(data.get("settings", {}).get("weather_city", "")).strip() or None),
        weather_region=(str(data.get("settings", {}).get("weather_region", "")).strip() or None),
        weather_units=str(data.get("settings", {}).get("weather_units", "fahrenheit")),
        spotify_client_id=(str(data.get("settings", {}).get("spotify_client_id", "")).strip() or None),
        wake_replies=[str(r) for r in data.get("settings", {}).get("wake_replies", DEFAULT_WAKE_REPLIES)],
    )
