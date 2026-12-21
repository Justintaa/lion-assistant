"""Turns a sentence into a Command. Pure logic: no I/O, so it is easy to test.

To teach Lion a new phrasing, add a pattern to PATTERNS. To teach it a new
kind of action, add a pattern here and a handler in lion/commands.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

WAKE_WORD = re.compile(r"^(?:hey|ok|okay)\s+(?:lion|jarvis)\b\s*", re.IGNORECASE)


@dataclass(frozen=True)
class Command:
    kind: str            # "help", "scan", "system", "timer", "close", "spotify", "steam", "search", "google", "latest", "routine", "open_in", "weather", "repeat" or "open"
    target: str          # game, site or shortcut name; for "system" it is the action, like "volume_up"
    query: str = ""      # only used by "search"


POLITE_START = re.compile(r"^(?:(?:can|could|would|will) you|i (?:want|need) you to|go ahead and|please|just|and then|and|also|then)\s+")
POLITE_END = re.compile(r"\s+(?:please|for me|now)$")


# Endings that make "something.tv" look like a web address rather than the end of a sentence.
TLDS = ("com|net|org|tv|io|gg|co|me|app|dev|ai|xyz|st|to|ly|us|uk|ca|info|live|stream|sx|fm|cc|ws|vip|club|site|"
        "online|watch|ru|de|eu")
_ADDRESS_DOT = re.compile(rf"\b([a-z0-9-]+)\.({TLDS})\b")
_SPOKEN_ADDRESS = re.compile(rf"^[a-z0-9-]+(?: dot [a-z0-9-]+)*? dot (?:{TLDS})$")


def web_address(target: str) -> str | None:
    """"example dot tv" -> "example.tv" when the words look like a web address, else None."""
    target = target.strip()
    return target.replace(" dot ", ".") if _SPOKEN_ADDRESS.match(target) else None


def normalize(text: str) -> str:
    """Lowercase, drop the wake word, politeness and punctuation, collapse whitespace."""
    text = text.strip().lower()
    text = WAKE_WORD.sub("", text)
    text = re.sub(rf"^open(?=[a-z0-9-]+\.(?:{TLDS})\b)", "open ", text)       # Whisper hears "openexample.tv"
    text = re.sub(r"\bwww\.", "www dot ", text)
    for _ in range(3):                                              # "www.example.com" has two dots
        text = _ADDRESS_DOT.sub(r"\1 dot \2", text)
    text = re.sub(r"(\d)\.(\d)", r"\1 point \2", text)       # "1.5 hours" -> "1 point 5 hours"
    text = re.sub(r"\b([ap])\.m\.?", r"\1 m", text)            # "7 a.m." -> "7 a m"
    text = re.sub(r"[^\w\s'-]", " ", text)
    text = re.sub(r"(?<!\w)-+|-+(?!\w)", " ", text)                # stray dashes: "set a reminder for-"
    text = re.sub(r"\s+", " ", text).strip()
    for _ in range(2):  # "could you please open..." has two layers
        text = POLITE_START.sub("", text)
    return POLITE_END.sub("", text).strip()


def _p(regex: str) -> re.Pattern:
    return re.compile(regex)


# Controls for the PC itself. (action name, pattern). `query` carries a number for set_volume.
SYSTEM_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("set_volume", _p(r"^(?:set |turn |put )?(?:the |my )?(?:volume|sound) (?:to |at )?(?P<query>\d{1,3})(?: percent)?$")),
    ("volume_up_by", _p(r"^(?:(?:raise|increase|turn up|bump up|boost)\s+(?:the |my )?(?:volume|sound)|(?:turn )?(?:the |my )?(?:volume|sound) up)\s+by\s+(?P<query>\d{1,3})(?: percent)?$")),
    ("volume_down_by", _p(r"^(?:(?:lower|decrease|reduce|turn down|bump down|drop)\s+(?:the |my )?(?:volume|sound)|(?:turn )?(?:the |my )?(?:volume|sound) down)\s+by\s+(?P<query>\d{1,3})(?: percent)?$")),
    ("volume_up", _p(r"^(?:turn (?:the |my )?volume up|(?:the |my )?volume up|turn it up|louder|make it louder|turn up (?:the |my )?volume|raise (?:the |my )?volume|increase (?:the |my )?volume)$")),
    ("volume_down", _p(r"^(?:turn (?:the |my )?volume down|(?:the |my )?volume down|turn it down|quieter|make it quieter|turn down (?:the |my )?volume|lower (?:the |my )?volume|decrease (?:the |my )?volume)$")),
    ("toggle_mute", _p(r"^(?:mute|unmute|toggle mute)(?: (?:the )?(?:volume|sound|audio|computer|pc|music))?$")),
    ("play_pause", _p(r"^(?:play|pause|resume|stop)(?: (?:the )?(?:music|song|media|video|playback))?$")),
    ("next_track", _p(r"^(?:next|skip)(?: (?:the |this |that )?(?:song|track))?$")),
    ("previous_track", _p(r"^(?:previous|last|go back)(?: (?:the )?(?:song|track))$|^previous$")),
    ("lock", _p(r"^lock(?:ed)?(?: (?:the |my )?(?:computer|pc|screen))?$")),
    ("screenshot", _p(r"^(?:take |grab |capture )?(?:a |my )?(?:screenshot|screen shot)(?: of (?:my |the )?screen)?$|^capture (?:my |the )?screen$")),
    ("show_desktop", _p(r"^(?:show|go to|take me to) (?:the |my )?desktop$|^minimi[sz]e (?:everything|all|all windows)$")),
    ("tab_next", _p(r"^(?:next tab|switch tab|go to (?:the )?next tab|tab right|tab forward)$")),
    ("tab_prev", _p(r"^(?:previous tab|last tab|go to (?:the )?previous tab|tab left|tab back)$")),
    ("tab_close", _p(r"^close (?:the |this |my )?(?:current )?tab$")),
    ("private_tab", _p(r"^(?:(?:open|make|start|create|new) )?(?:a |an )?(?:new )?(?:private|incognito)(?: (?:tab|window))?$")),
    ("tab_new", _p(r"^(?:new tab|(?:open|make|create) (?:a )?new tab)$")),
    ("tab_reopen", _p(r"^(?:reopen|restore|bring back|undo close) (?:the |my |that )?(?:last |closed )?(?:closed )?tab$")),
    ("page_refresh", _p(r"^(?:refresh|reload)(?: (?:the |this )?page)?$")),
    ("page_back", _p(r"^(?:go back|go back a page|back a page|previous page|page back)$")),
    ("page_forward", _p(r"^(?:go forward|go forward a page|forward a page|next page|page forward)$")),
    ("scroll_down", _p(r"^(?:scroll down(?: a (?:bit|little))?|page down|scroll)$")),
    ("scroll_up", _p(r"^(?:scroll up(?: a (?:bit|little))?|page up)$")),
    ("zoom_in", _p(r"^zoom in$")),
    ("zoom_out", _p(r"^zoom out$")),
    ("fullscreen", _p(r"^(?:full ?screen|go full ?screen|make it full ?screen|exit full ?screen|toggle full ?screen)$")),
    ("time_now", _p(r"^what(?:'s| is)? (?:the )?time(?: is it)?(?: now)?$|^what time is it(?: now)?$|^(?:check|tell me|give me|say) (?:the )?time$|^tell me the time$")),
    ("date_today", _p(r"^what(?:'s| is)? (?:the )?(?:date|day)(?: is it)?(?: today)?$|^what day is it(?: today)?$|^what is today'?s date$|^(?:check|tell me|give me|say) (?:the |today'?s )?(?:date|day)$")),
]

def _what(name: str) -> str:
    return rf"(?P<{name}>timer|alarm|reminder)"


_WHAT, _WHAT2, _WHAT3 = _what("what"), _what("what2"), _what("what3")
_CANCEL_VERBS = r"(?:cancel|clear|delete|remove|stop|dismiss|turn off)"

# Timers, alarms and reminders. (action, pattern); the text after the keywords goes in `query`.
TIMER_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("cancel", _p(rf"^{_CANCEL_VERBS} (?:the |my |this |that |next )*{_WHAT}$")),
    ("cancel_all", _p(rf"^{_CANCEL_VERBS} (?:(?:the|my|of) )*all (?:(?:the|my|of) )*{_WHAT}s?$|^{_CANCEL_VERBS} (?:(?:the|my) )*{_WHAT2}s$")),
    ("list", _p(rf"^(?:what(?:'s| is| are)? |list |show |check |tell me )?(?:me )?(?:all )?(?:my |the |any )?{_WHAT}s?(?: do i have| i have| are set| are there| set)?$|^do i have any {_WHAT2}s?(?: set)?$|^what {_WHAT3}s do i have$")),
    ("left", _p(r"^how (?:much time|long)(?: is)?(?: left| remaining)(?: on (?:the |my )?(?:timer|alarm))?$|^how long (?:is |until )(?:left )?(?:on |until )?(?:the |my )?(?:timer|alarm)$|^time (?:left|remaining)(?: on (?:the |my )?timer)?$")),
    ("remind", _p(r"^remind me(?: (?P<query>.+))?$|^(?:set|make|create|add)(?: me)?(?: an?)? reminder(?: (?:for|to|about|that))?(?: (?P<query2>.+))?$")),
    ("set_alarm", _p(r"^(?:set|create|make)(?: me)?(?: an?)? alarm(?: (?:for|to|at|in|on))?(?: (?P<query>.+))?$|^wake me up(?: (?P<query2>.+))?$|^(?:set|create|make)(?: an?)? (?P<query3>.+?) alarm$")),
    ("set_timer", _p(r"^(?:set|start|create|make)(?: me)?(?: an?)? timer(?: (?:for|of|to|at))?(?: (?P<query>.+))?$|^(?:set|start|create|make)(?: an?)? (?P<query2>.+?) timer$|^(?:an? )?(?P<query3>\d[\w ]*?) timer$|^time (?:me )?for (?P<query4>.+)$")),
]

# Order matters: the first pattern that matches wins.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("dismiss", re.compile(
        r"^(?:(?:oh|ah|actually|um|uh|hm+|wait|no|ok|okay|sorry)\s+)*(?:never ?mind(?: that| it)?|forget (?:it|that|about it)|"
        r"scratch that|cancel that|ignore that|stop listening|that'?s (?:all|it)|that will be all|nothing|"
        r"it'?s (?:fine|nothing)|don'?t worry about it|no thanks)(?:\s+(?:lion|thanks|thank you))?$")),
    ("help", re.compile(r"^(?:help|what can you do|what do you know|list (?:my )?(?:commands|shortcuts|apps)|what commands do you (?:have|know))$")),
    ("scan", re.compile(r"^(?:rescan|scan|refresh|update|reload)\s+(?:my\s+)?(?:steam\s+)?(?:games|library)(?:\s+library)?$")),
    ("close", re.compile(r"^(?:close|quit|exit)\s+(?P<target>.+)$")),
    ("spotify", re.compile(r"^(?P<verb>play|put on|queue up|search(?: for)?|look up|find)\s+(?P<query>.+?)\s+(?:on|in|from|with|at|and)\s+spotify$")),
    ("steam", re.compile(r"^(?:open|launch|start|play|run)\s+(?P<target>.+?)\s+(?:on|in|from)\s+steam$")),
    ("search", re.compile(r"^(?:pull up|search for|search|look up|find|show me|get)\s+(?P<query>.+?)\s+(?:on|in|at)\s+(?P<target>[\w ]+)$")),
    ("repeat", re.compile(r"^(?:(?:say|said|saying|video) (?:that|it) again|repeat (?:that|it)|what did you say|come again|say that one more time)$")),
    ("weather_now", re.compile(r"^(?:(?:what(?:'s| is)|how(?:'s| is)) (?:the )?|tell me (?:the )?|check (?:the )?|give me (?:the )?)?(?:weather|temperature|forecast)(?: like)?(?: (?:today|right now|now|outside|out there|like outside|this morning))?$|^(?:what(?:'s| is)|how(?:'s| is)) it (?:like )?(?:out|outside)(?: there| today)?$|^how (?:hot|cold|warm) is it(?: outside| out there)?$|^do i need a (?:jacket|coat)(?: today)?$")),
    ("weather_tomorrow", re.compile(r"^(?:(?:what(?:'s| is)|how(?:'s| is)) (?:the )?)?(?:weather|forecast)(?: like)? (?:for )?tomorrow$|^what(?:'s| is) tomorrow'?s (?:weather|forecast)(?: like)?$")),
    ("weather_rain", re.compile(r"^(?:is it going to|is it gonna|will it|is it|are we getting|will we get)\s+(?P<noun>rain|snow|raining|snowing)(?:\s+(?P<day>today|tonight|tomorrow))?$|^do i need an umbrella(?:\s+(?P<day2>today|tomorrow))?$")),
    ("latest", re.compile(r"^(?:open|show|pull up|play|show me)\s+(?:my |the )?(?:latest|last|newest|most recent)\s+(?P<target>[\w ]+?)$")),
    ("routine", re.compile(r"^(?:(?:run|start|do|begin|launch|activate|open)\s+(?:my |the )?|my )(?P<target>[\w ]+?)\s+routine$")),
    ("open_in", re.compile(r"^(?:open|start|launch|go to|pull up)\s+(?P<target>.+?)\s+(?:on|in|from|with|using|inside)\s+(?P<query>.+)$")),
    ("open", re.compile(r"^(?:open|start|launch|run|load|fire up|boot up|bring up|go to|pull up)\s+(?P<target>.+)$")),
    # Last resort: anything that sounds like a question, or "google ...", becomes a Google search.
    ("google", re.compile(r"^(?:google|search google for|search for|search|look up)\s+(?P<query>.+)$")),
    ("google", re.compile(r"^(?P<query>(?:how|what|what's|whats|who|who's|whom|why|when|where|which|is|are|was|were|can|could|does|did|will|would|should|define|explain|tell me about)(?:\s+\S+){2,})$")),
    ("open", re.compile(r"^(?P<target>(?:my|the) [\w ]+? folder)$")),                    # just "my downloads folder"
]


def parse(text: str) -> Command | None:
    """Return the Command for this sentence, or None if Lion doesn't know it."""
    cleaned = normalize(text)
    for action, pattern in SYSTEM_PATTERNS:
        match = pattern.match(cleaned)
        if match:
            return Command(kind="system", target=action, query=match.groupdict().get("query") or "")
    for action, pattern in TIMER_PATTERNS:
        match = pattern.match(cleaned)
        if match:
            groups = match.groupdict()
            query = next((groups[k] for k in ("query", "query2", "query3", "query4") if groups.get(k)), "") or ""
            if action in ("cancel", "cancel_all", "list"):
                query = groups.get("what") or groups.get("what2") or groups.get("what3") or ""
            return Command(kind="timer", target=action, query=query.strip())
    for kind, pattern in PATTERNS:
        match = pattern.match(cleaned)
        if match:
            groups = match.groupdict()
            if kind.startswith("weather_"):
                if kind == "weather_rain":
                    day = groups.get("day") or groups.get("day2") or "today"
                    noun = "snow" if (groups.get("noun") or "").startswith("snow") else "rain"
                    return Command("weather", "rain_tomorrow" if day == "tomorrow" else "rain_today", noun)
                return Command("weather", kind[len("weather_"):])
            if kind == "repeat":
                return Command("repeat", "")
            if kind == "spotify":       # "play" really plays; "search"/"look up"/"find" only open the search page
                target = "play" if groups["verb"] in ("play", "put on", "queue up") else "search"
                return Command(kind=kind, target=target, query=groups["query"].strip())
            command = Command(kind=kind, target=groups.get("target", "").strip(), query=groups.get("query", "").strip())
            if kind == "open_in" and command.query == "spotify" and not re.fullmatch(r"(?:an? )?(?:new|private)\b.*", command.target):
                return Command("spotify", "play", command.target)     # "open bruno mars in spotify" plays it
            return command
    return None
