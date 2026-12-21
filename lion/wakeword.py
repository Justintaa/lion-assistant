"""Wake word detection with openWakeWord. Runs on this PC; nothing leaves it."""
from __future__ import annotations

from typing import Callable

import numpy as np


def _default_model_factory(name: str):
    import openwakeword
    from openwakeword.model import Model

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
        return self.name.replace("_", " ")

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
