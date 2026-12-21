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
    kind: str            # "help", "scan", "steam", "search", or "open"
    target: str          # game name, site name, or shortcut name
    query: str = ""      # only used by "search"


def normalize(text: str) -> str:
    """Lowercase, drop the wake word and punctuation, collapse whitespace."""
    text = text.strip().lower()
    text = WAKE_WORD.sub("", text)
    text = re.sub(r"[^\w\s'-]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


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
    for kind, pattern in PATTERNS:
        match = pattern.match(cleaned)
        if match:
            groups = match.groupdict()
            return Command(kind=kind, target=groups.get("target", "").strip(), query=groups.get("query", "").strip())
    return None
