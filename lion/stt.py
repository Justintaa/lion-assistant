"""Speech-to-text with faster-whisper. Runs entirely on this PC."""
from __future__ import annotations

from typing import Callable

import numpy as np

from .audio import is_silent
from .config import Shortcuts

DEFAULT_MODEL = "base.en"      # ~150 MB, quick on a modern CPU. Try "small.en" for better accuracy.
PROMPT_LIMIT = 400             # characters; Whisper only reads a short prompt


def build_prompt(shortcuts: Shortcuts, limit: int = PROMPT_LIMIT) -> str:
    """Hint text that nudges Whisper toward the words you actually say (game names, sites)."""
    names: list[str] = []
    for name in [*shortcuts.apps, *shortcuts.steam, *shortcuts.steam_library, *shortcuts.sites, *shortcuts.search, *shortcuts.folders, *shortcuts.routines]:
        if name not in names:
            names.append(name)
    prompt = "Commands: open an app, open a game on Steam, volume up, mute, lock the computer, take a screenshot, search for something on Amazon, open YouTube. Names: "
    for name in names:
        if len(prompt) + len(name) + 2 > limit:
            break
        prompt += name + ", "
    return prompt.rstrip(", ")


class Transcriber:
    """Loads the model on first use and turns a recording into text."""

    def __init__(self, model_size: str = DEFAULT_MODEL, model_factory: Callable | None = None):
        self.model_size = model_size
        self._model_factory = model_factory
        self._model = None

    def load(self):
        if self._model is None:
            if self._model_factory is not None:
                self._model = self._model_factory(self.model_size)
            else:
                from faster_whisper import WhisperModel  # heavy import, so only when needed

                # CPU + int8 works everywhere, with no GPU libraries to install.
                self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        return self._model

    def transcribe(self, audio: np.ndarray, prompt: str | None = None) -> str:
        if is_silent(audio):
            return ""  # Whisper invents text from silence, so don't ask it
        segments, _info = self.load().transcribe(
            audio,
            language="en",
            beam_size=5,
            initial_prompt=prompt,
            condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
