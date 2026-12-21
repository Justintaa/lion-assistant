"""Always-listening mode: wait for the wake word, then record one command and run it.

Privacy: audio is only looked at in small pieces by the local wake word model and then
dropped. Only the few seconds after the wake word are kept (in memory) for transcription,
and they are discarded afterwards. Nothing is saved to disk.
"""
from __future__ import annotations

import queue
from collections import deque
from typing import Callable

import numpy as np

from .audio import SAMPLE_RATE

FRAME_SAMPLES = 1280          # 80 ms at 16 kHz, the size openWakeWord likes
SPEECH_RMS = 0.01             # louder than this counts as speech
PRE_ROLL_FRAMES = 2           # keep a little audio from just before speech starts


def frame_level(frame: np.ndarray) -> float:
    """Loudness (RMS, 0 to 1) of an int16 frame."""
    if frame.size == 0:
        return 0.0
    audio = frame.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(np.square(audio))))


def say_reply(speak: Callable, reply: str) -> None:
    """Speak a reply. Weather and repeats ask to be spoken in full; everything else is shortened by the speaker."""
    if getattr(reply, "speak_in_full", False):
        speak(reply, shorten=False)
    else:
        speak(reply)


def default_beep() -> None:
    """A short beep so you know when to speak."""
    try:
        import winsound

        winsound.Beep(1000, 120)
    except ImportError:
        print("\a", end="", flush=True)


def _default_stream_factory(samplerate: int, frame_samples: int, callback: Callable, device=None):
    import sounddevice as sd

    return sd.InputStream(samplerate=samplerate, channels=1, dtype="int16",
                          blocksize=frame_samples, device=device, callback=callback)


class MicFrames:
    """The microphone as an endless stream of 80 ms int16 frames. Use it in a `with` block."""

    def __init__(self, device=None, samplerate: int = SAMPLE_RATE, frame_samples: int = FRAME_SAMPLES,
                 stream_factory: Callable | None = None):
        self.device = device
        self.samplerate = samplerate
        self.frame_samples = frame_samples
        self._stream_factory = stream_factory or _default_stream_factory
        self._queue: queue.Queue = queue.Queue()
        self._stream = None

    def _on_audio(self, indata, frames, time, status) -> None:
        self._queue.put(np.array(indata[:, 0], dtype=np.int16, copy=True))

    def __enter__(self) -> "MicFrames":
        self._stream = self._stream_factory(self.samplerate, self.frame_samples, self._on_audio, device=self.device)
        self._stream.start()
        return self

    def __exit__(self, *exc) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def __iter__(self) -> "MicFrames":
        return self

    def __next__(self) -> np.ndarray:
        while True:
            try:
                return self._queue.get(timeout=0.25)  # short timeout so Ctrl+C works
            except queue.Empty:
                continue

    def drain(self) -> None:
        """Throw away audio that piled up while we were busy (beeping, transcribing)."""
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break


def capture_utterance(frames, *, samplerate: int = SAMPLE_RATE, speech_rms: float = SPEECH_RMS,
                      silence_seconds: float = 1.0, no_speech_timeout: float = 4.0,
                      max_seconds: float = 8.0) -> np.ndarray:
    """Take frames until you stop talking. Returns float32 audio, or an empty array if you said nothing."""
    pre_roll: deque = deque(maxlen=PRE_ROLL_FRAMES)
    collected: list[np.ndarray] = []
    heard_speech = False
    elapsed = quiet_for = 0.0

    for frame in frames:
        duration = len(frame) / samplerate
        elapsed += duration
        audio = frame.astype(np.float32) / 32768.0

        if frame_level(frame) >= speech_rms:
            if not heard_speech:
                collected.extend(pre_roll)
                heard_speech = True
            quiet_for = 0.0
            collected.append(audio)
        elif heard_speech:
            quiet_for += duration
            collected.append(audio)
        else:
            pre_roll.append(audio)

        if heard_speech and quiet_for >= silence_seconds:
            break
        if not heard_speech and elapsed >= no_speech_timeout:
            return np.zeros(0, dtype=np.float32)
        if elapsed >= max_seconds:
            break

    if not collected:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(collected)


def run_wake_loop(frames, detector, transcriber, handler: Callable[[str], str], get_prompt: Callable[[], str],
                  beep: Callable[[], None] = default_beep, print_fn: Callable[[str], None] = print,
                  capture: Callable = capture_utterance, speak: Callable[[str], object] | None = None,
                  should_stop: Callable[[], bool] | None = None) -> None:
    """Listen for the wake word forever, until `frames` ends, or until `should_stop()` says so. Ctrl+C to quit."""
    print_fn("Loading the speech model (the first run downloads it)...")
    transcriber.load()
    print_fn(f'Listening for "{detector.label}". Wait for Lion to answer, then say a command. Press Ctrl+C to quit.')
    print_fn("Audio is only kept for a few seconds after the wake word, in memory, and is never saved.")

    for frame in frames:
        if should_stop and should_stop():
            return
        if not detector.process(frame):
            continue

        detector.reset()
        beep()
        frames.drain()                      # don't let the beep itself count as speech
        try:
            audio = capture(frames)
            text = transcriber.transcribe(audio, get_prompt()) if audio.size else ""
            if not text:
                print_fn("I didn't catch a command.")
            else:
                print_fn(f'Heard: "{text}"')
                reply = handler(text)
                print_fn(reply)
                if speak:
                    say_reply(speak, reply)  # blocks until finished; the microphone is drained right after
                if getattr(reply, "expects_answer", False):     # e.g. "Close Spotify?": listen once more, no wake word
                    frames.drain()
                    heard = capture(frames, no_speech_timeout=5.0)
                    answer = transcriber.transcribe(heard, get_prompt()) if heard.size else ""
                    print_fn(f'Heard: "{answer}"' if answer else "No answer heard.")
                    final = handler(answer or "no")             # silence counts as no, the safe choice
                    print_fn(final)
                    if speak:
                        say_reply(speak, final)
        except Exception as error:          # keep listening no matter what one command did
            print_fn(f"Something went wrong with that command: {error}")
        frames.drain()
        detector.reset()
        print_fn(f'Listening for "{detector.label}"...')
