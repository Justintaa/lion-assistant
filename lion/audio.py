"""Microphone recording. Audio is kept in memory only and is never written to disk."""
from __future__ import annotations

from typing import Callable

import numpy as np

SAMPLE_RATE = 16_000        # Whisper expects 16 kHz mono
SILENCE_RMS = 0.005         # quieter than this counts as "nothing was said"


def is_silent(audio: np.ndarray, threshold: float = SILENCE_RMS) -> bool:
    """True if the recording is empty or too quiet to contain speech."""
    if audio.size == 0:
        return True
    return float(np.sqrt(np.mean(np.square(audio)))) < threshold


def _default_stream_factory(samplerate: int, callback: Callable, device=None):
    import sounddevice as sd  # imported here so tests and CI don't need a microphone library

    return sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", device=device, callback=callback)


class Recorder:
    """Records from the default microphone between start() and stop()."""

    def __init__(self, samplerate: int = SAMPLE_RATE, stream_factory: Callable | None = None, device=None):
        self.samplerate = samplerate
        self.device = device            # None = the Windows default microphone
        self._stream_factory = stream_factory or _default_stream_factory
        self._chunks: list[np.ndarray] = []
        self._stream = None

    def _on_audio(self, indata, frames, time, status) -> None:
        self._chunks.append(np.array(indata, dtype=np.float32, copy=True))

    def start(self) -> None:
        self._chunks = []
        self._stream = self._stream_factory(self.samplerate, self._on_audio, device=self.device)
        self._stream.start()

    def stop(self) -> np.ndarray:
        """Stop recording and return everything heard as a mono float32 array."""
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if not self._chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._chunks).reshape(-1).astype(np.float32)
