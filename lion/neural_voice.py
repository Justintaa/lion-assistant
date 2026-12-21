"""A natural-sounding voice using Piper (https://github.com/rhasspy/piper). Runs on this PC, offline.

The first run downloads the chosen voice (about 60 MB) into the `voices` folder. After that nothing
needs the internet. If anything goes wrong, Lion falls back to the Windows voice (see speech.py).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from .config import ROOT

VOICE_DIR = ROOT / "voices"
DEFAULT_VOICE = "en_GB-alan-medium"


def length_scale(rate: int) -> float:
    """Piper's speed knob: below 1.0 is faster. Maps Lion's -10..10 speech_rate (0 = normal speed)."""
    return max(0.6, min(1.4, 1.0 - 0.04 * rate))


def _default_downloader(name: str, folder: Path) -> str:
    try:
        from piper_tts.download_voices import download_voice
    except ImportError:  # older package name
        from piper.download_voices import download_voice
    folder.mkdir(parents=True, exist_ok=True)
    return download_voice(name, folder)


def _default_loader(model_path: Path):
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    return PiperVoice.load(model_path)


def _default_player(audio: np.ndarray, sample_rate: int) -> None:
    import sounddevice as sd

    sd.play(audio, sample_rate)
    sd.wait()                       # block until finished so the microphone never hears Lion


def _synthesis_config(rate: int):
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig
    return SynthesisConfig(length_scale=length_scale(rate))


class PiperRunner:
    """Speaks text with a Piper voice. Use `prepare()` once up front so the download happens early."""

    def __init__(self, voice: str = DEFAULT_VOICE, voice_dir: Path = VOICE_DIR, *,
                 downloader: Callable | None = None, loader: Callable | None = None,
                 player: Callable | None = None, config_factory: Callable | None = None,
                 print_fn: Callable[[str], None] = print):
        self.voice_name = voice
        self.voice_dir = Path(voice_dir)
        self._downloader = downloader or _default_downloader
        self._loader = loader or _default_loader
        self._player = player or _default_player
        self._config_factory = config_factory or _synthesis_config
        self._print = print_fn
        self._voice = None

    def prepare(self) -> None:
        if self._voice is not None:
            return
        model = self.voice_dir / f"{self.voice_name}.onnx"
        if not model.exists():
            self._print(f"Downloading the {self.voice_name} voice (one time, about 60 MB)...")
            self.voice_name = self._downloader(self.voice_name, self.voice_dir)
            model = self.voice_dir / f"{self.voice_name}.onnx"
        self._voice = self._loader(model)

    def __call__(self, text: str, rate: int) -> None:
        self.prepare()
        chunks = list(self._voice.synthesize(text, self._config_factory(rate)))
        if not chunks:
            return
        audio = np.concatenate([np.asarray(chunk.audio_int16_array, dtype=np.int16) for chunk in chunks])
        self._player(audio, chunks[0].sample_rate)
