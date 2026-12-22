"""Spoken weather from Open-Meteo (free, no account or key). "What's the weather" is answered out loud.

Set `weather_city` (and ideally `weather_region`, like "Illinois") in config/shortcuts.toml. Without them,
Lion just opens Google's weather instead.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from .config import ROOT

PLACE_CACHE = ROOT / "data" / "weather_place.json"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# People say "USA" or "UK", but the weather service only knows "United States"/"US" and "United Kingdom"/"GB".
COUNTRY_CODES = {"usa": "us", "america": "us", "united states of america": "us", "uk": "gb", "great britain": "gb", "britain": "gb"}


class WeatherError(Exception):
    """Something to tell the user in plain words."""


def default_get(url: str, timeout: float = 10) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise WeatherError("I couldn't reach the weather service.")


def describe_code(code: int) -> str:
    """WMO weather code to a word that fits "It's 28 degrees and ..."."""
    if code == 0:
        return "clear"
    if code == 1:
        return "mostly clear"
    if code == 2:
        return "partly cloudy"
    if code == 3:
        return "overcast"
    if code in (45, 48):
        return "foggy"
    if 51 <= code <= 57:
        return "drizzly"
    if 61 <= code <= 67:
        return "rainy"
    if 71 <= code <= 77 or code in (85, 86):
        return "snowy"
    if 80 <= code <= 82:
        return "showery"
    if code >= 95:
        return "stormy"
    return "unsettled"


class WeatherClient:
    def __init__(self, city: str, region: str | None = None, units: str = "fahrenheit",
                 get: Callable[[str], dict] = default_get, cache_path: Path = PLACE_CACHE):
        self.city = city
        self.region = (region or "").strip() or None
        self.units = "celsius" if units.lower().startswith("c") else "fahrenheit"
        self._get = get
        self._cache = Path(cache_path)

    # --- where
    def _place(self) -> dict:
        key = f"{self.city}|{self.region}".lower()
        try:
            cached = json.loads(self._cache.read_text(encoding="utf-8"))
            if cached.get("key") == key:
                return cached
        except (FileNotFoundError, ValueError):
            pass
        data = self._get(f"{GEOCODE_URL}?" + urllib.parse.urlencode(
            {"name": self.city, "count": 10, "language": "en", "format": "json"}))
        results = data.get("results") or []
        if self.region:
            wanted = self.region.lower().replace(".", "")        # "U.S.A." -> "usa"
            wanted = COUNTRY_CODES.get(wanted, wanted)
            results = [r for r in results if wanted in (str(r.get("admin1", "")).lower(), str(r.get("country", "")).lower(),
                                                        str(r.get("country_code", "")).lower())] or []
        if not results:
            raise WeatherError(f"I couldn't find {self.city}{', ' + self.region if self.region else ''}. Check weather_city in your settings.")
        place = {"key": key, "name": results[0].get("name", self.city), "lat": results[0]["latitude"], "lon": results[0]["longitude"]}
        try:
            self._cache.parent.mkdir(parents=True, exist_ok=True)
            self._cache.write_text(json.dumps(place), encoding="utf-8")
        except OSError:
            pass
        return place

    # --- what
    def _forecast(self, place: dict) -> dict:
        return self._get(f"{FORECAST_URL}?" + urllib.parse.urlencode({
            "latitude": place["lat"], "longitude": place["lon"], "timezone": "auto", "forecast_days": 2,
            "current": "temperature_2m,apparent_temperature,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "temperature_unit": self.units}))

    def report(self, kind: str, noun: str = "rain") -> str:
        place = self._place()
        data = self._forecast(place)
        try:
            daily, name = data["daily"], place["name"]
            day = 1 if kind in ("tomorrow", "rain_tomorrow") else 0
            high, low = round(daily["temperature_2m_max"][day]), round(daily["temperature_2m_min"][day])
            chance = daily["precipitation_probability_max"][day]
            chance = int(chance) if chance is not None else 0
            if kind.startswith("rain"):
                when = "tomorrow" if day else "today"
                advice = "I'd bring an umbrella." if chance >= 50 and noun == "rain" else \
                    "Dress for it." if chance >= 50 else "Probably not."
                return f"There's a {chance} percent chance of {noun} {when}. {advice}"
            if kind == "tomorrow":
                text = f"Tomorrow in {name}: {describe_code(daily['weather_code'][1])}, with a high of {high} and a low of {low}."
            else:
                now = data["current"]
                temp, feels = round(now["temperature_2m"]), round(now["apparent_temperature"])
                text = f"It's {temp} degrees and {describe_code(now['weather_code'])} in {name}."
                if abs(feels - temp) >= 4:
                    text += f" It feels like {feels}."
                text += f" Today's high is {high} and the low is {low}."
            if chance >= 20:
                text += f" There's a {chance} percent chance of precipitation."
            return text
        except (KeyError, IndexError, TypeError):
            raise WeatherError("The weather service gave me something I couldn't read.")
