import pytest

from lion.closing import Reply
from lion.commands import LastReply, handle
from lion.config import Shortcuts
from lion.listener import say_reply
from lion.router import Command, parse
from lion.system import (BROWSERS, VK_ALT, VK_CONTROL, VK_F5, VK_F11, VK_LEFT, VK_PAGE_DOWN, VK_SHIFT, VK_TAB, VK_W,
                         SystemControl)
from lion.weather import WeatherClient, WeatherError, describe_code


# ------------------------------------------------------------------ browser keys
class Keys:
    def __init__(self, front="opera.exe"):
        self.sent, self.front = [], front

    def __call__(self, keys, hold=False):
        self.sent.append((tuple(keys), hold))

    def foreground(self):
        return self.front


def system_with(front="opera.exe"):
    keys = Keys(front)
    return SystemControl(key_sender=keys, foreground=keys.foreground), keys


def say(text, system, **kw):
    return handle(text, Shortcuts(), opener=lambda u: None, log_path=kw.pop("log", None) or "unused.log", system=system, **kw)


@pytest.mark.parametrize("said,action", [
    ("next tab", "tab_next"), ("go to the next tab", "tab_next"), ("previous tab", "tab_prev"), ("last tab", "tab_prev"),
    ("close tab", "tab_close"), ("close this tab", "tab_close"), ("new tab", "tab_new"), ("open a new tab", "tab_new"),
    ("reopen the closed tab", "tab_reopen"), ("undo close tab", "tab_reopen"), ("reopen tab", "tab_reopen"),
    ("refresh", "page_refresh"), ("reload the page", "page_refresh"), ("go back", "page_back"), ("previous page", "page_back"),
    ("go forward", "page_forward"), ("scroll down", "scroll_down"), ("scroll", "scroll_down"), ("page up", "scroll_up"),
    ("zoom in", "zoom_in"), ("zoom out", "zoom_out"), ("full screen", "fullscreen"), ("exit fullscreen", "fullscreen"),
])
def test_browser_phrases(said, action):
    assert parse(said) == Command("system", action)


def test_browser_phrases_do_not_steal_other_commands():
    assert parse("open a new tab on opera").kind == "open_in"          # that one goes to Opera itself
    assert parse("close spotify") == Command("close", "spotify")
    assert parse("previous track").target == "previous_track"
    assert parse("refresh my steam games").kind == "scan"
    assert parse("close the tab bar app") == Command("close", "the tab bar app")


@pytest.mark.parametrize("said,keys,hold", [
    ("next tab", (VK_CONTROL, VK_TAB), True), ("previous tab", (VK_CONTROL, VK_SHIFT, VK_TAB), True),
    ("close tab", (VK_CONTROL, VK_W), True), ("refresh", (VK_F5,), False), ("go back", (VK_ALT, VK_LEFT), True),
    ("scroll down", (VK_PAGE_DOWN,), False), ("full screen", (VK_F11,), False),
])
def test_keys_go_to_a_browser_in_front(said, keys, hold):
    system, rec = system_with("opera.exe")
    assert "isn't in front" not in say(said, system)
    assert rec.sent == [(keys, hold)]


@pytest.mark.parametrize("front", ["code.exe", "notepad.exe", "explorer.exe", "", None])
def test_nothing_is_pressed_unless_a_browser_is_in_front(front):
    system, rec = system_with(front)
    assert say("close tab", system) == "Your browser isn't in front, so I didn't press anything."
    assert rec.sent == []


def test_every_browser_name_is_lowercase_exe():
    assert all(b.endswith(".exe") and b == b.lower() for b in BROWSERS) and "opera.exe" in BROWSERS


def test_browser_keys_off_windows():
    def no_windows():
        raise AttributeError("no windll")

    system = SystemControl(key_sender=Keys(), foreground=no_windows)
    assert say("next tab", system) == "I can only do that on Windows."


# ------------------------------------------------------------------ say that again
def test_repeat_says_the_last_reply_in_full():
    last = LastReply()
    system, _ = system_with()
    first = say("what time is it", SystemControl(now=lambda: __import__("datetime").datetime(2026, 12, 21, 1, 5)), last=last)
    again = say("say that again", system, last=last)
    assert first == "It's 1:05 AM." and again == first and again.speak_in_full


@pytest.mark.parametrize("said", ["say that again", "repeat that", "can you repeat that?", "what did you say", "come again"])
def test_repeat_phrases(said):
    assert parse(said) == Command("repeat", "")


def test_repeat_with_nothing_said_yet():
    assert say("repeat that", system_with()[0], last=LastReply()) == "I haven't said anything yet."


def test_repeating_does_not_overwrite_what_was_said():
    last = LastReply()
    system, _ = system_with()
    say("next tab", system, last=last)
    say("repeat that", system, last=last)
    assert say("repeat that", system, last=last) == "Next tab."


def test_questions_waiting_for_a_yes_are_not_repeated():
    last = LastReply()
    last.value = "Next tab."
    shortcuts = Shortcuts(apps={"spotify": "spotify:"})
    reply = handle("close spotify", shortcuts, opener=lambda u: None, log_path="x", last=last)
    assert reply.expects_answer and last.value == "Next tab."


def test_say_reply_speaks_full_replies_unshortened():
    calls = []

    def speak(text, **kw):
        calls.append((str(text), kw))

    full_reply = Reply("One. Two.")
    full_reply.speak_in_full = True
    say_reply(speak, full_reply)
    say_reply(speak, "Plain reply.")
    assert calls == [("One. Two.", {"shorten": False}), ("Plain reply.", {})]


# ------------------------------------------------------------------ weather
class FakeWeb:
    def __init__(self):
        self.urls = []
        self.results = [{"name": "Huntley", "admin1": "Illinois", "country": "United States", "latitude": 42.17, "longitude": -88.43},
                        {"name": "Huntley", "admin1": "Montana", "country": "United States", "latitude": 45.9, "longitude": -108.3}]
        self.current = {"temperature_2m": 28.4, "apparent_temperature": 19.2, "weather_code": 73}
        self.daily = {"weather_code": [73, 3], "temperature_2m_max": [31.2, 36.0], "temperature_2m_min": [22.1, 25.4],
                      "precipitation_probability_max": [60, 10]}

    def __call__(self, url):
        self.urls.append(url)
        if "geocoding" in url:
            return {"results": self.results}
        return {"current": self.current, "daily": self.daily}


@pytest.fixture
def web():
    return FakeWeb()


def client(web, tmp_path, **kw):
    return WeatherClient("Huntley", kw.pop("region", "Illinois"), get=web, cache_path=tmp_path / "place.json", **kw)


def test_current_weather(web, tmp_path):
    assert client(web, tmp_path).report("now") == ("It's 28 degrees and snowy in Huntley. It feels like 19. "
                                                   "Today's high is 31 and the low is 22. There's a 60 percent chance of precipitation.")


def test_tomorrow(web, tmp_path):
    assert client(web, tmp_path).report("tomorrow") == "Tomorrow in Huntley: overcast, with a high of 36 and a low of 25."


def test_will_it_rain(web, tmp_path):
    assert client(web, tmp_path).report("rain_today", "rain") == "There's a 60 percent chance of rain today. I'd bring an umbrella."
    assert client(web, tmp_path).report("rain_tomorrow", "snow") == "There's a 10 percent chance of snow tomorrow. Probably not."


def test_the_right_state_is_picked_and_the_place_is_remembered(web, tmp_path):
    c = client(web, tmp_path)
    c.report("now")
    assert "latitude=42.17" in web.urls[1]
    web.urls.clear()
    c.report("now")
    assert len(web.urls) == 1 and "geocoding" not in web.urls[0]           # no second lookup of the city


def test_units_and_unknown_city(web, tmp_path):
    client(web, tmp_path, units="celsius").report("now")
    assert "temperature_unit=celsius" in web.urls[-1]
    with pytest.raises(WeatherError, match="couldn't find"):
        client(web, tmp_path / "other", region="Narnia").report("now")


def test_weather_codes():
    assert [describe_code(c) for c in (0, 2, 45, 55, 63, 75, 81, 96)] == [
        "clear", "partly cloudy", "foggy", "drizzly", "rainy", "snowy", "showery", "stormy"]


@pytest.mark.parametrize("said,target,query", [
    ("what's the weather", "now", ""), ("what's the weather like", "now", ""), ("how's the weather today", "now", ""),
    ("weather", "now", ""), ("what's the temperature", "now", ""), ("what's it like outside", "now", ""),
    ("how cold is it outside", "now", ""), ("do i need a jacket", "now", ""),
    ("what's the weather tomorrow", "tomorrow", ""), ("what's tomorrow's weather", "tomorrow", ""), ("forecast for tomorrow", "tomorrow", ""),
    ("is it going to rain tomorrow", "rain_tomorrow", "rain"), ("will it snow", "rain_today", "snow"),
    ("is it going to rain today", "rain_today", "rain"), ("do i need an umbrella", "rain_today", "rain"),
])
def test_weather_phrases(said, target, query):
    assert parse(said) == Command("weather", target, query)


def test_weather_does_not_steal_other_questions():
    assert parse("what time is it").kind == "system"
    assert parse("what's the date").kind == "system"
    assert parse("what can you do").kind == "help"
    assert parse("is the moon bigger than mars").kind == "google"


def run_weather(said, tmp_path, shortcuts, weather=None):
    opened = []
    reply = handle(said, shortcuts, opener=opened.append, log_path=tmp_path / "u.log", weather=weather)
    return reply, opened


def test_weather_is_spoken_in_full(web, tmp_path):
    reply, opened = run_weather("what's the weather", tmp_path, Shortcuts(weather_city="Huntley"), client(web, tmp_path))
    assert reply.startswith("It's 28 degrees") and reply.speak_in_full and opened == []


def test_no_city_set_opens_google(tmp_path):
    reply, opened = run_weather("what's the weather", tmp_path, Shortcuts())
    assert opened == ["https://www.google.com/search?q=weather+"] and "weather_city" in reply


def test_a_broken_service_falls_back_to_google(tmp_path):
    def down(url):
        raise WeatherError("I couldn't reach the weather service.")

    bad = WeatherClient("Huntley", get=down, cache_path=tmp_path / "p.json")
    reply, opened = run_weather("what's the weather", tmp_path, Shortcuts(weather_city="Huntley"), bad)
    assert "couldn't reach" in reply and opened == ["https://www.google.com/search?q=weather+Huntley"]


def test_malformed_forecast_is_reported(web, tmp_path):
    web.daily = {}
    with pytest.raises(WeatherError):
        client(web, tmp_path).report("now")


@pytest.mark.parametrize("region", ["USA", "U.S.A.", "US", "America", "United States"])
def test_weather_understands_the_ways_people_say_usa(tmp_path, region):
    web = FakeWeb()
    web.results = [dict(place, country_code="US") for place in web.results]
    assert "Huntley" in client(web, tmp_path, region=region).report("now")
