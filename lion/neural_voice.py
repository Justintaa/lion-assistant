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


LEAD_SILENCE = 0.10    # seconds of silence before speech: the sound card needs a moment to wake up
MAX_CACHED_CHARS = 60      # short, repeated phrases ("Yes?") are kept so they play instantly
MAX_CACHED_PHRASES = 32
TAIL_SILENCE = 0.40    # seconds after: stops the last word being clipped when the device shuts off early


def pitch_factor(pitch: int) -> float:
    """Playback-speed multiplier for a pitch shift. Negative pitch = deeper voice (about 1% per step)."""
    return max(0.7, min(1.3, 1.0 + pitch / 100))


def length_scale(rate: int) -> float:
    """Piper's speed knob: below 1.0 is faster. Maps Lion's -10..10 speech_rate (0 = normal speed)."""
    return max(0.6, min(1.4, 1.0 - 0.04 * rate))

def apply_volume(audio, percent):
    """Scale the audio volume by a percentage (0-100)."""
    percent = max(0, min(100, percent))
    quieter = audio * (percent / 100)
    return quieter.astype(np.int16)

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


def _synthesis_config(rate: int, tempo: float = 1.0):
    """`tempo` makes up for a pitch shift, which also speeds up or slows down playback."""
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig
    return SynthesisConfig(length_scale=length_scale(rate) * tempo)


class PiperRunner:
    """Speaks text with a Piper voice. Use `prepare()` once up front so the download happens early."""

    def __init__(self, voice: str = DEFAULT_VOICE, voice_dir: Path = VOICE_DIR, *,
                 downloader: Callable | None = None, loader: Callable | None = None,
                 player: Callable | None = None, config_factory: Callable | None = None,
                 print_fn: Callable[[str], None] = print, pitch: int = 0):
        self.voice_name = voice
        self.voice_dir = Path(voice_dir)
        self._downloader = downloader or _default_downloader
        self._loader = loader or _default_loader
        self._player = player or _default_player
        self._config_factory = config_factory or _synthesis_config
        self._print = print_fn
        self.pitch = pitch
        self.get_volume = lambda: 100     
        self._voice = None
        self._cache: dict[tuple[str, int], tuple[np.ndarray, int]] = {}

    def prepare(self) -> None:
        if self._voice is not None:
            return
        model = self.voice_dir / f"{self.voice_name}.onnx"
        if not model.exists():
            self._print(f"Downloading the {self.voice_name} voice (one time, about 60 MB)...")
            self.voice_name = self._downloader(self.voice_name, self.voice_dir)
            model = self.voice_dir / f"{self.voice_name}.onnx"
        self._voice = self._loader(model)

    def _render(self, text: str, rate: int):
        """Turn text into padded audio plus the rate to play it at. Short phrases are remembered."""
        key = (text, rate)
        if key in self._cache:
            return self._cache[key]
        self.prepare()
        factor = pitch_factor(self.pitch)
        chunks = list(self._voice.synthesize(text, self._config_factory(rate, factor)))
        if not chunks:
            return None
        sample_rate = chunks[0].sample_rate
        speech = np.concatenate([np.asarray(chunk.audio_int16_array, dtype=np.int16) for chunk in chunks])
        audio = np.concatenate([np.zeros(int(sample_rate * LEAD_SILENCE), dtype=np.int16), speech,
                                np.zeros(int(sample_rate * TAIL_SILENCE), dtype=np.int16)])
        # Playing at a different sample rate shifts the pitch (and speed, which length_scale already offset).
        result = (audio, int(sample_rate * factor))
        if len(text) <= MAX_CACHED_CHARS:
            if len(self._cache) >= MAX_CACHED_PHRASES:
                self._cache.clear()
            self._cache[key] = result
        return result

    def warm(self, phrases, rate: int) -> None:
        """Prepare phrases ahead of time so they play instantly later."""
        for phrase in phrases:
            self._render(phrase, rate)

    def __call__(self, text: str, rate: int) -> None:
        rendered = self._render(text, rate)
        if rendered is not None:
            audio, sample_rate = rendered
            self._player(apply_volume(audio, self.get_volume()), sample_rate)
