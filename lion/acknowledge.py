"""What Lion does when it hears its name: say a short phrase ("Yes?") instead of beeping."""
from __future__ import annotations

import random
from typing import Callable, Sequence

from .config import DEFAULT_WAKE_REPLIES
from .listener import default_beep


class Acknowledger:
    """Callable that replaces the wake-up beep. Falls back to the beep if speaking isn't possible."""

    def __init__(self, speaker, phrases: Sequence[str] = DEFAULT_WAKE_REPLIES,
                 beep: Callable[[], None] = default_beep, chooser: Callable = random.choice):
        self.speaker = speaker
        self.phrases = [p for p in phrases if p and p.strip()]
        self._beep = beep
        self._chooser = chooser
        self._last: str | None = None

    def _pick(self) -> str | None:
        if not self.phrases:
            return None
        options = [p for p in self.phrases if p != self._last] or self.phrases   # don't repeat the last one
        self._last = self._chooser(options)
        return self._last

    def warm(self) -> None:
        if self.phrases:
            self.speaker.warm(self.phrases)

    def __call__(self) -> None:
        phrase = self._pick()
        if phrase and self.speaker.say(phrase, shorten=False):
            return
        self._beep()
