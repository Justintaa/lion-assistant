"""Wake word detection with openWakeWord. Runs on this PC; nothing leaves it."""
from __future__ import annotations

import re
from typing import Callable

import numpy as np


def _default_model_factory(name: str):
    from openwakeword.model import Model

    if name.lower().endswith((".onnx", ".tflite")):
        # A model file you trained yourself: no download needed.
        return Model(wakeword_models=[name], inference_framework="onnx")

    import openwakeword

    def build():
        return Model(wakeword_models=[name], inference_framework="onnx")

    try:
        return build()
    except Exception:
        # First run: the model files aren't on this PC yet, so fetch them once, then retry.
        openwakeword.utils.download_models([name])
        return build()


class WakeWordDetector:
    """Feed it 80 ms frames of 16 kHz int16 audio; process() says whether the wake word just happened."""

    def __init__(self, name: str = "hey_jarvis", threshold: float = 0.5, model_factory: Callable | None = None):
        self.name = name
        self.threshold = threshold
        self._model_factory = model_factory or _default_model_factory
        self._model = None

    @property
    def label(self) -> str:
        stem = self.name
        if stem.lower().endswith((".onnx", ".tflite")):
            stem = re.split(r"[\\/]", stem)[-1].rsplit(".", 1)[0]      # file name without folders or extension
        return stem.replace("_", " ")

    def load(self):
        if self._model is None:
            self._model = self._model_factory(self.name)
        return self._model

    def process(self, frame: np.ndarray) -> bool:
        scores = self.load().predict(frame)
        return max(scores.values(), default=0.0) >= self.threshold

    def reset(self) -> None:
        """Forget recent audio so one "hey jarvis" can't trigger twice."""
        self.load().reset()


def make_detector(settings):
    """Build the wake word detector the settings ask for."""
    if settings.wake_engine == "vosk":
        from .vosk_wake import VoskWakeDetector

        return VoskWakeDetector(settings.wake_phrase, careful=settings.wake_mode != "fast")
    return WakeWordDetector(settings.wake_word, settings.wake_threshold)


def load_detector(settings, print_fn: Callable[[str], None] = print):
    """Make and load the detector. If a custom phrase can't start (no internet for the model, say),
    fall back to the built-in wake word so Lion still works."""
    detector = make_detector(settings)
    try:
        detector.load()
        return detector
    except Exception as error:
        if settings.wake_engine == "openwakeword":
            raise
        fallback = WakeWordDetector(settings.wake_word, settings.wake_threshold)
        print_fn(f'Couldn\'t start the "{detector.label}" wake phrase ({error}). Using "{fallback.label}" instead.')
        fallback.load()
        return fallback
