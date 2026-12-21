"""Timers, alarms and reminders.

Everything is kept in `data/reminders.json` so a restart doesn't lose them. A small background
thread checks the list once a second and calls `notify(item, late)` when something is due.
Parsing is plain text rules (no AI), so "set a timer for 5 minutes", "wake me up at 7 am" and
"remind me to call mom tomorrow at 9" all work offline.
"""
from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from .config import ROOT
from .router import Command

DATA_PATH = ROOT / "data" / "reminders.json"
MAX_TIMER_SECONDS = 24 * 3600
LATE_AFTER_SECONDS = 90          # firing this long after the due time means Lion was off at the time

# ------------------------------------------------------------------ reading numbers and durations
_ONES = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_NUM = (r"(?:\d+(?: point \d+)?|" + "|".join(_ONES) + r"|(?:" + "|".join(_TENS) + r")(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?|an?)")
_UNIT = r"(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)"
_ATOM = "|".join([
    rf"{_NUM} {_UNIT} and a half",
    rf"{_NUM} and a half {_UNIT}",
    r"half (?:an? )?(?:hour|minute)",
    r"(?:an? )?quarter (?:of an? )?hour",
    rf"{_NUM} {_UNIT}",
])
_DURATION_SRC = rf"(?:{_ATOM})(?: (?:and )?(?:{_ATOM}))*"
_DURATION = re.compile(rf"\b{_DURATION_SRC}\b")
_ATOM_RE = re.compile(rf"\b(?:{_ATOM})\b")


def _number(text: str) -> float:
    text = text.strip()
    if text in ("a", "an"):
        return 1
    if " point " in text:
        whole, frac = text.split(" point ")
        return float(f"{whole}.{frac}")
    if text.replace(".", "").isdigit():
        return float(text)
    parts = re.split(r"[ -]", text)
    return sum(_TENS.get(p, _ONES.get(p, 0)) for p in parts)


def _unit_seconds(unit: str) -> int:
    return 3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1


def _atom_seconds(atom: str) -> float:
    if m := re.fullmatch(rf"({_NUM}) ({_UNIT}) and a half", atom):
        return (_number(m.group(1)) + 0.5) * _unit_seconds(m.group(2))
    if m := re.fullmatch(rf"({_NUM}) and a half ({_UNIT})", atom):
        return (_number(m.group(1)) + 0.5) * _unit_seconds(m.group(2))
    if m := re.fullmatch(r"half (?:an? )?(hour|minute)", atom):
        return 0.5 * _unit_seconds(m.group(1))
    if re.fullmatch(r"(?:an? )?quarter (?:of an? )?hour", atom):
        return 900
    m = re.fullmatch(rf"({_NUM}) ({_UNIT})", atom)
    return _number(m.group(1)) * _unit_seconds(m.group(2))


def find_duration(text: str) -> tuple[int, int, int] | None:
    """Find "5 minutes", "an hour and a half", "1 hour 30 minutes". Returns (seconds, start, end) or None."""
    match = _DURATION.search(text)
    if not match:
        return None
    seconds = sum(_atom_seconds(a.group(0)) for a in _ATOM_RE.finditer(match.group(0)))
    return int(round(seconds)), match.start(), match.end()


def describe_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)

    def unit(n: int, word: str) -> str:
        return f"{n} {word}{'' if n == 1 else 's'}"

    parts = []
    if hours:
        parts.append(unit(hours, "hour"))
    if minutes:
        parts.append(unit(minutes, "minute"))
    if secs and not hours:
        parts.append(unit(secs, "second"))
    return " and ".join(parts) if parts else "0 seconds"


def describe_left(seconds: float) -> str:
    """Rounded for speaking: "about 4 minutes", "35 seconds"."""
    seconds = max(0, int(round(seconds)))
    if seconds >= 3600:
        return describe_duration(seconds - seconds % 60)
    if seconds >= 600:
        return describe_duration(seconds - seconds % 60)
    if seconds >= 60:
        return describe_duration(seconds)
    return describe_duration(seconds)


# ------------------------------------------------------------------ reading clock times
_AP = r"(?:a m|p m|am|pm)"
_CLOCK_AT = re.compile(rf"\b(?:at|around|by) (?P<h>\d{{1,2}})(?: (?:point )?(?P<m>[0-5]\d))?(?: (?P<ap>{_AP}))?\b")
_CLOCK_AP = re.compile(rf"\b(?P<h>\d{{1,2}})(?: (?:point )?(?P<m>[0-5]\d))? (?P<ap>{_AP})\b")
_CLOCK_WORD = re.compile(r"\b(?:at )?(?P<w>noon|midnight)\b")
_DAY = re.compile(r"\b(?P<day>tomorrow|tonight|today|this morning|this afternoon|this evening)(?: (?P<part>morning|afternoon|evening|night))?\b")
_DAYPART_HOUR = {"morning": 9, "afternoon": 15, "evening": 18, "night": 20}


def _remove(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    return re.sub(r"\s+", " ", text).strip()


def _find_clock(text: str):
    for pattern in (_CLOCK_AT, _CLOCK_AP, _CLOCK_WORD):
        match = pattern.search(text)
        if match:
            return match
    return None


def _next_clock(now: datetime, hour: int, minute: int, ap: str | None, daypart: str | None, tomorrow: bool) -> datetime:
    """Resolve a clock time that may not say AM or PM to the next sensible moment."""
    if ap:
        ap = ap.replace(" ", "")
        hour = hour % 12 + (12 if ap == "pm" else 0)
        candidates = [hour]
    elif hour > 12 or hour == 0:
        candidates = [hour % 24]
    elif daypart in ("afternoon", "evening", "night"):
        candidates = [hour % 12 + 12]
    elif daypart == "morning":
        candidates = [hour % 12]
    elif tomorrow:
        candidates = [hour % 12 + 12] if (hour == 12 or hour <= 6) else [hour % 12]
    else:
        candidates = [hour % 12, hour % 12 + 12]
    base = (now + timedelta(days=1 if tomorrow else 0)).replace(second=0, microsecond=0)
    options = [base.replace(hour=h, minute=minute) for h in candidates]
    future = [o for o in options if o > now]
    if future:
        return min(future)
    return min(options) + timedelta(days=1)       # already passed today: same clock time tomorrow


def parse_when(text: str, now: datetime) -> tuple[datetime, str] | None:
    """Find a moment in the sentence. Returns (when, the sentence with that part removed) or None.

    Understands "in 10 minutes", "at 5 pm", "at 7 30", "tomorrow", "tomorrow at 9", "tonight", "noon".
    """
    spans: list[tuple[int, int]] = []
    relative = re.search(rf"\bin ({_DURATION_SRC})\b", text)
    if relative:
        found = find_duration(relative.group(1))
        if found and found[0] > 0:
            return now + timedelta(seconds=found[0]), _remove(text, [relative.span()])

    day = _DAY.search(text)
    clock = _find_clock(text)
    if not day and not clock:
        return None
    if day:
        spans.append(day.span())
    word = day.group("day") if day else ""
    part = (day.group("part") if day else None) or (
        "morning" if word == "this morning" else "afternoon" if word == "this afternoon" else
        "evening" if word in ("this evening",) else "night" if word == "tonight" else None)
    tomorrow = word == "tomorrow"

    if clock:
        spans.append(clock.span())
        if clock.groupdict().get("w"):
            hour = 12 if clock.group("w") == "noon" else 0
            when = now.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=1 if tomorrow else 0)
            if when <= now:
                when += timedelta(days=1)
        else:
            hour, minute = int(clock.group("h")), int(clock.group("m") or 0)
            if hour > 24:
                return None
            when = _next_clock(now, hour, minute, clock.group("ap"), part, tomorrow)
    else:
        if word == "today" and not part:
            return None                                   # "today" alone isn't a time
        hour = _DAYPART_HOUR.get(part or "morning", 9)
        when = (now + timedelta(days=1 if tomorrow else 0)).replace(hour=hour, minute=0, second=0, microsecond=0)

    if when <= now and word in ("today", "tonight", "this morning", "this afternoon", "this evening"):
        raise ValueError("That time has already passed.")
    return when, _remove(text, spans)


def format_clock(when: datetime) -> str:
    return f"{when.hour % 12 or 12}:{when.minute:02d} {'AM' if when.hour < 12 else 'PM'}"


def format_when(when: datetime, now: datetime) -> str:
    days = (when.date() - now.date()).days
    clock = format_clock(when)
    if days == 0:
        return clock
    if days == 1:
        return f"tomorrow at {clock}"
    return f"{when:%A} at {clock}"


# ------------------------------------------------------------------ the saved list
@dataclass
class Item:
    id: int
    kind: str          # "timer", "alarm" or "reminder"
    due: float         # epoch seconds
    say: str           # what Lion says when it goes off
    label: str         # how it's described when you ask "what timers do I have"


class Reminders:
    """Thread-safe list of timers, alarms and reminders saved to disk."""

    def __init__(self, path: Path = DATA_PATH, now_fn: Callable[[], datetime] = datetime.now):
        self.path = Path(path)
        self.now = now_fn
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._items: list[Item] = self._load()

    # --- storage
    def _load(self) -> list[Item]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return [Item(**entry) for entry in raw]
        except FileNotFoundError:
            return []
        except Exception:                                  # damaged file: keep it aside, start fresh
            try:
                self.path.replace(self.path.with_suffix(".bad"))
            except OSError:
                pass
            return []

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps([asdict(i) for i in self._items], indent=2), encoding="utf-8")
        os.replace(temp, self.path)

    # --- the list
    def add(self, kind: str, due: datetime, say: str, label: str) -> Item:
        with self._lock:
            next_id = max([i.id for i in self._items], default=0) + 1
            item = Item(next_id, kind, due.timestamp(), say, label)
            self._items.append(item)
            self._save()
            return item

    def items(self, kind: str | None = None) -> list[Item]:
        with self._lock:
            return sorted((i for i in self._items if kind in (None, i.kind)), key=lambda i: i.due)

    def cancel(self, kind: str | None, everything: bool = False) -> int:
        with self._lock:
            victims = self.items(kind)
            victims = victims if everything else victims[:1]
            ids = {v.id for v in victims}
            self._items = [i for i in self._items if i.id not in ids]
            if ids:
                self._save()
            return len(ids)

    def pop_due(self) -> list[Item]:
        now = self.now().timestamp()
        with self._lock:
            due = [i for i in self._items if i.due <= now]
            if due:
                self._items = [i for i in self._items if i.due > now]
                self._save()
            return sorted(due, key=lambda i: i.due)

    # --- the clock
    def tick(self, notify: Callable[[Item, bool], None]) -> None:
        now = self.now().timestamp()
        for item in self.pop_due():
            try:
                notify(item, now - item.due > LATE_AFTER_SECONDS)
            except Exception as error:                      # one failed alert must not stop the others
                print(f"Couldn't announce {item.label}: {error}")

    def start(self, notify: Callable[[Item, bool], None], interval: float = 1.0) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()

        def loop() -> None:
            while not self._stop.is_set():
                self.tick(notify)
                self._stop.wait(interval)

        self._thread = threading.Thread(target=loop, daemon=True, name="lion-reminders")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()


_default: Reminders | None = None


def default_scheduler() -> Reminders:
    global _default
    if _default is None:
        _default = Reminders()
    return _default


# ------------------------------------------------------------------ alerts
def default_chime() -> None:
    try:
        import winsound

        for freq, ms in ((784, 150), (988, 150), (1175, 280)):
            winsound.Beep(freq, ms)
    except (ImportError, RuntimeError):
        print("\a", end="", flush=True)


class SharedSpeaker:
    """Lets the reminder thread and the listening loop take turns using one voice."""

    def __init__(self, speaker):
        self._speaker = speaker
        self._lock = threading.Lock()

    def say(self, *args, **kwargs):
        with self._lock:
            return self._speaker.say(*args, **kwargs)

    def warm(self, *args, **kwargs):
        with self._lock:
            return self._speaker.warm(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._speaker, name)


def make_notifier(speaker, chime: Callable[[], None] = default_chime,
                  print_fn: Callable[[str], None] = print) -> Callable[[Item, bool], None]:
    def notify(item: Item, late: bool = False) -> None:
        text = ("You missed this one while I was off. " if late else "") + item.say
        print_fn(text)
        chime()
        speaker.say(text, shorten=False)
    return notify


# ------------------------------------------------------------------ the commands
_PRONOUNS = {"my": "your", "me": "you", "myself": "yourself", "mine": "yours", "i": "you",
             "i'm": "you're", "i've": "you've", "i'll": "you'll", "i'd": "you'd"}
_NOUN = {"timer": "timer", "alarm": "alarm", "reminder": "reminder"}


def _at(when_text: str) -> str:
    return when_text if " at " in when_text else f"at {when_text}"


def _to_second_person(message: str) -> str:
    return " ".join(_PRONOUNS.get(word, word) for word in message.split())


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _set_timer(query: str, scheduler: Reminders) -> str:
    found = find_duration(query)
    if not found or found[0] <= 0:
        return "For how long? Say something like: set a timer for 5 minutes."
    seconds = found[0]
    if seconds > MAX_TIMER_SECONDS:
        return "That's too long for a timer. I can do up to 24 hours."
    span = describe_duration(seconds)
    scheduler.add("timer", scheduler.now() + timedelta(seconds=seconds), f"Your timer for {span} is done.", f"timer for {span}")
    return f"Timer set for {span}."


def _set_alarm(query: str, scheduler: Reminders) -> str:
    now = scheduler.now()
    query = f"at {query}" if re.fullmatch(r"\d{1,2}(?: \d{2})?", query.strip()) else query
    try:
        parsed = parse_when(query, now)
    except ValueError as error:
        return str(error)
    if parsed:
        when = parsed[0]
        text = format_when(when, now)
        label = f"alarm for {text}"
    else:
        found = find_duration(query)
        if not found or found[0] <= 0:
            return "What time should I set it for? Say something like: set an alarm for 7 AM."
        when = now + timedelta(seconds=found[0])
        text = describe_duration(found[0])
        label = f"alarm for {text}"
    scheduler.add("alarm", when, f"It's {format_clock(when)}. Your alarm is going off.", label)
    return f"Alarm set for {text}."


def _remind(query: str, scheduler: Reminders) -> str:
    example = "Say it all at once, like: remind me to call mom at 5 PM."
    if not query.strip():
        return f"What should I remind you about, and when? {example}"
    now = scheduler.now()
    try:
        parsed = parse_when(query, now)
    except ValueError as error:
        return str(error)
    if not parsed:
        return f"When should I remind you? {example}"
    when, rest = parsed
    rest = re.sub(r"^(?:and |for |on |at )+|(?: and| for| on| at| to| about)+$", "", rest).strip()
    form = "to"
    for lead in ("to", "about", "that"):
        if rest.startswith(lead + " "):
            form, rest = lead, rest[len(lead) + 1:].strip()
            break
    rest = _to_second_person(rest)
    if not rest:
        return f"What should I remind you about? {example}"
    when_text = _at(format_when(when, now))
    lead = "to " if form == "to" else f"{form} "
    scheduler.add("reminder", when, f"Reminder {lead}{rest}." if form != "to" else f"Reminder: {rest}.",
                  f"reminder {lead}{rest} {when_text}")
    return f"Okay, I'll remind you {lead}{rest} {when_text}."


def _cancel(kind: str, everything: bool, scheduler: Reminders) -> str:
    count = scheduler.cancel(kind, everything)
    if not count:
        return f"You don't have any {kind}s."
    return f"Cancelled your {kind}." if count == 1 else f"Cancelled {_plural(count, kind)}."


def _list(kind: str | None, scheduler: Reminders) -> str:
    items = scheduler.items(kind or None)
    if not items:
        return f"You don't have any {kind + 's' if kind else 'timers, alarms or reminders'}."
    now = scheduler.now().timestamp()
    shown = []
    for item in items[:4]:
        label = item.label
        if item.kind == "timer":
            label += f", {describe_left(item.due - now)} left"
        shown.append(label)
    more = f", and {len(items) - 4} more" if len(items) > 4 else ""
    return f"You have {len(items)}: " + "; ".join(shown) + more + "."


def _left(scheduler: Reminders) -> str:
    timers = scheduler.items("timer")
    if not timers:
        return "You don't have a timer running."
    left = timers[0].due - scheduler.now().timestamp()
    return f"{describe_left(left)} left on your timer." if len(timers) == 1 else \
        f"{describe_left(left)} left on your next timer, and {len(timers) - 1} more running."


def handle_timer(cmd: Command, scheduler: Reminders) -> str:
    try:
        if cmd.target == "set_timer":
            return _set_timer(cmd.query, scheduler)
        if cmd.target == "set_alarm":
            return _set_alarm(cmd.query, scheduler)
        if cmd.target == "remind":
            return _remind(cmd.query, scheduler)
        if cmd.target in ("cancel", "cancel_all"):
            return _cancel(cmd.query or "timer", cmd.target == "cancel_all", scheduler)
        if cmd.target == "list":
            return _list(cmd.query or None, scheduler)
        if cmd.target == "left":
            return _left(scheduler)
    except Exception as error:
        return f"That didn't work: {error}"
    return "I don't know that timer command."
