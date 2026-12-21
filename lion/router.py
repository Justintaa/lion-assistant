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
    kind: str            # "help", "scan", "system", "steam", "search", or "open"
    target: str          # game, site or shortcut name; for "system" it is the action, like "volume_up"
    query: str = ""      # only used by "search"


def normalize(text: str) -> str:
    """Lowercase, drop the wake word and punctuation, collapse whitespace."""
    text = text.strip().lower()
    text = WAKE_WORD.sub("", text)
    text = re.sub(r"[^\w\s'-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _p(regex: str) -> re.Pattern:
    return re.compile(regex)


# Controls for the PC itself. (action name, pattern). `query` carries a number for set_volume.
SYSTEM_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("set_volume", _p(r"^(?:set |turn |put )?(?:the )?(?:volume|sound) (?:to |at )?(?P<query>\d{1,3})(?: percent)?$")),
    ("volume_up", _p(r"^(?:turn (?:the )?volume up|volume up|turn it up|louder|make it louder|turn up (?:the )?volume|raise (?:the )?volume|increase (?:the )?volume)$")),
    ("volume_down", _p(r"^(?:turn (?:the )?volume down|volume down|turn it down|quieter|make it quieter|turn down (?:the )?volume|lower (?:the )?volume|decrease (?:the )?volume)$")),
    ("toggle_mute", _p(r"^(?:mute|unmute|toggle mute)(?: (?:the )?(?:volume|sound|audio|computer|pc|music))?$")),
    ("play_pause", _p(r"^(?:play|pause|resume|stop)(?: (?:the )?(?:music|song|media|video|playback))?$")),
    ("next_track", _p(r"^(?:next|skip)(?: (?:the )?(?:song|track))?$")),
    ("previous_track", _p(r"^(?:previous|last|go back)(?: (?:the )?(?:song|track))$|^previous$")),
    ("lock", _p(r"^lock(?: (?:the |my )?(?:computer|pc|screen))?$")),
    ("screenshot", _p(r"^(?:take |grab |capture )?(?:a |my )?(?:screenshot|screen shot)(?: of (?:my |the )?screen)?$|^capture (?:my |the )?screen$")),
    ("show_desktop", _p(r"^(?:show|go to|take me to) (?:the |my )?desktop$|^minimi[sz]e (?:everything|all|all windows)$")),
    ("time_now", _p(r"^what(?:'s| is)? (?:the )?time(?: is it)?(?: now)?$|^what time is it(?: now)?$|^tell me the time$")),
    ("date_today", _p(r"^what(?:'s| is)? (?:the )?(?:date|day)(?: is it)?(?: today)?$|^what day is it(?: today)?$|^what is today'?s date$")),
]

# Order matters: the first pattern that matches wins.
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("help", re.compile(r"^(?:help|what can you do|what do you know|list (?:my )?(?:commands|shortcuts|apps)|what commands do you (?:have|know))$")),
    ("scan", re.compile(r"^(?:rescan|scan|refresh|update|reload)\s+(?:my\s+)?(?:steam\s+)?(?:games|library)(?:\s+library)?$")),
    ("steam", re.compile(r"^(?:open|launch|start|play|run)\s+(?P<target>.+?)\s+(?:on|in|from)\s+steam$")),
    ("search", re.compile(r"^(?:pull up|search for|search|look up|find|show me|get)\s+(?P<query>.+?)\s+(?:on|in|at)\s+(?P<target>[\w ]+)$")),
    ("open", re.compile(r"^(?:open|go to|pull up|launch)\s+(?P<target>.+)$")),
]


def parse(text: str) -> Command | None:
    """Return the Command for this sentence, or None if Lion doesn't know it."""
    cleaned = normalize(text)
    for action, pattern in SYSTEM_PATTERNS:
        match = pattern.match(cleaned)
        if match:
            return Command(kind="system", target=action, query=match.groupdict().get("query") or "")
    for kind, pattern in PATTERNS:
        match = pattern.match(cleaned)
        if match:
            groups = match.groupdict()
            return Command(kind=kind, target=groups.get("target", "").strip(), query=groups.get("query", "").strip())
    return None
