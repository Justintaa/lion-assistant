"""Wake phrase detection with Vosk: listen for any phrase you choose ("hey lion") with no model training.

Vosk is a small offline speech recognizer. Here it is limited to a tiny vocabulary (your phrase plus
"anything else"), which makes it quick and light on the CPU. The first run downloads a 40 MB English model.
"""
from __future__ import annotations

import json
import re
from typing import Callable

import numpy as np

DEFAULT_MODEL = "vosk-model-small-en-us-0.15"


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def phrase_in(text: str, phrase: str) -> bool:
    """True if the words of `phrase` appear together, in order, in `text`."""
    heard, wanted = _words(text), _words(phrase)
    if not wanted:
        return False
    return any(heard[i:i + len(wanted)] == wanted for i in range(len(heard) - len(wanted) + 1))


def extra_words(text: str, phrase: str) -> int:
    """How many words besides the phrase were heard ("[unk]" counts: it is a sound Vosk couldn't place)."""
    return len(_words(text)) - len(_words(phrase))


def _default_recognizer_factory(phrase: str, model_name: str, sample_rate: int):
    from vosk import KaldiRecognizer, Model, SetLogLevel

    SetLogLevel(-1)                                   # keep Vosk's chatter out of the log
    model = Model(model_name=model_name)              # downloads the model the first time
    return KaldiRecognizer(model, sample_rate, json.dumps([phrase.lower(), "[unk]"]))


class VoskWakeDetector:
    """Same interface as WakeWordDetector: feed it 80 ms int16 frames, it says when the phrase was spoken."""

    def __init__(self, phrase: str = "hey lion", model_name: str = DEFAULT_MODEL, sample_rate: int = 16000,
                 recognizer_factory: Callable | None = None, careful: bool = False, max_extra_words: int = 1):
        """careful=True ignores Vosk's early guesses and only accepts a finished utterance that is (almost) just the
        phrase, so singing, music and conversation that merely contain similar sounds don't wake Lion."""
        self.careful = careful
        self.max_extra_words = max_extra_words
        self.phrase = phrase.strip().lower()
        self.model_name = model_name
        self.sample_rate = sample_rate
        self._factory = recognizer_factory or _default_recognizer_factory
        self._recognizer = None

    @property
    def label(self) -> str:
        return self.phrase

    def load(self):
        if self._recognizer is None:
            self._recognizer = self._factory(self.phrase, self.model_name, self.sample_rate)
        return self._recognizer

    def process(self, frame: np.ndarray) -> bool:
        recognizer = self.load()
        if recognizer.AcceptWaveform(np.asarray(frame, dtype=np.int16).tobytes()):
            text = json.loads(recognizer.Result()).get("text", "")        # you paused: the final reading
            if self.careful and extra_words(text, self.phrase) > self.max_extra_words:
                return False                                                # a long stretch of speech or singing
        elif self.careful:
            return False                                                    # wait for the pause before deciding
        else:
            text = json.loads(recognizer.PartialResult()).get("partial", "")   # still speaking: best guess so far
        return phrase_in(text, self.phrase)

    def reset(self) -> None:
        """Forget what was just heard so one "hey lion" can't trigger twice."""
        self.load().Reset()
