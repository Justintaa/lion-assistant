"""Asks a few questions and fills in config/shortcuts.toml, so nobody has to edit it by hand.

Run it with `python main.py --setup`. Pressing Enter always keeps what's already there.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Callable

from .config import CONFIG_DIR, load_shortcuts

SETTINGS_FILE = CONFIG_DIR / "shortcuts.toml"
EXAMPLE_FILE = CONFIG_DIR / "shortcuts.example.toml"

# The weather service only knows full state names, but most people type "IL".
STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}


def set_value(text: str, section: str, key: str, value) -> str:
    """Set `key = value` inside [section], leaving every other line and comment alone.

    Replaces the line if it's there (even if it's commented out), or adds it at the top of the section.
    """
    new_line = f"{key} = {json.dumps(value, ensure_ascii=False)}"     # JSON text and lists are valid TOML too
    lines = text.splitlines()
    header = re.compile(r"^\s*\[" + re.escape(section) + r"\]")
    start = next((i for i, line in enumerate(lines) if header.match(line)), None)
    if start is None:                                                  # no such section yet: add one at the end
        return "\n".join([*lines, "", f"[{section}]", new_line]) + "\n"
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\s*\[\w+\]", lines[i])), len(lines))
    for prefix in (r"^\s*", r"^\s*#\s*"):                              # a real setting first, then a commented one
        for i in range(start + 1, end):
            if re.match(prefix + re.escape(key) + r"\s*=", lines[i]):
                lines[i] = new_line
                return "\n".join(lines) + "\n"
    lines.insert(start + 1, new_line)
    return "\n".join(lines) + "\n"


def app_names(answer: str) -> list[str]:
    """Turn "Discord, open Steam" into ["discord", "steam"]."""
    names = [re.sub(r"^open\s+", "", part.strip().lower()) for part in answer.split(",")]
    return [name for name in names if name]


def run_setup(ask: Callable[[str], str] = input, say: Callable[[str], None] = print,
              file: Path = SETTINGS_FILE, install_startup: Callable[[], str] | None = None) -> None:
    if not file.exists():
        shutil.copy(EXAMPLE_FILE, file)
    current = load_shortcuts(file)
    text = original = file.read_text(encoding="utf-8")

    def question(prompt: str, now: str | None = None) -> str:
        return ask(f"{prompt}{f' [{now}]' if now else ''}: ").strip()

    say("\nA few quick questions. Press Enter to skip any of them.\n")
    try:
        city = question("What city are you in? (for the weather)", current.weather_city)
        if city:
            city, _, typed_state = (part.strip() for part in city.partition(","))      # "Huntley, IL" works too
            state = typed_state or question("What state or country?")
            text = set_value(text, "settings", "weather_city", city)
            text = set_value(text, "settings", "weather_region", STATES.get(state.upper(), state))
            units = question("Fahrenheit or Celsius? (F/C)", "C" if current.weather_units.startswith("c") else "F")
            if units:
                text = set_value(text, "settings", "weather_units", "celsius" if units.lower().startswith("c") else "fahrenheit")

        if "gaming" not in current.routines:                    # never replace a routine you already made
            apps = app_names(question('What should open when you say "run my gaming routine"? (like: discord, steam)'))
            if apps:
                text = set_value(text, "routines", "gaming", [f"open {name}" for name in apps])

        startup = question("Start Lion in the background whenever you sign in? (y/N)")
    except (EOFError, KeyboardInterrupt):
        say("\nSetup stopped. Nothing was changed.")
        return

    if text != original:
        file.write_text(text, encoding="utf-8")
    if startup.lower().startswith("y"):
        if install_startup is None:
            from .startup import install as install_startup
        say(install_startup())
    say("\nAll set! To change these later, run setup again or edit config/shortcuts.toml.")
