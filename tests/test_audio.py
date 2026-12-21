import numpy as np

from lion.audio import Recorder, is_silent


class FakeStream:
    def __init__(self):
        self.started = self.stopped = self.closed = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def close(self):
        self.closed = True


def make_recorder(device=None):
    holder = {}

    def factory(samplerate, callback, device=None):
        holder["callback"] = callback
        holder["samplerate"] = samplerate
        holder["device"] = device
        holder["stream"] = FakeStream()
        return holder["stream"]

    return Recorder(stream_factory=factory, device=device), holder


def test_is_silent_for_empty_and_quiet_audio():
    assert is_silent(np.zeros(0, dtype=np.float32))
    assert is_silent(np.full(16000, 0.0005, dtype=np.float32))


def test_is_not_silent_for_speech_level_audio():
    assert not is_silent(np.full(16000, 0.1, dtype=np.float32))


def test_recorder_collects_chunks_into_one_mono_array():
    recorder, holder = make_recorder()
    recorder.start()
    holder["callback"](np.ones((100, 1), dtype=np.float32), 100, None, None)
    holder["callback"](np.full((50, 1), 0.5, dtype=np.float32), 50, None, None)
    audio = recorder.stop()
    assert audio.shape == (150,)
    assert audio.dtype == np.float32
    assert audio[0] == 1.0 and audio[-1] == 0.5


def test_recorder_uses_16khz_and_closes_the_stream():
    recorder, holder = make_recorder()
    recorder.start()
    recorder.stop()
    assert holder["samplerate"] == 16000
    assert holder["stream"].started and holder["stream"].stopped and holder["stream"].closed


def test_stop_with_nothing_recorded_returns_empty_array():
    recorder, _ = make_recorder()
    recorder.start()
    assert recorder.stop().size == 0


def test_start_discards_the_previous_recording():
    recorder, holder = make_recorder()
    recorder.start()
    holder["callback"](np.ones((10, 1), dtype=np.float32), 10, None, None)
    recorder.stop()
    recorder.start()
    assert recorder.stop().size == 0


def test_stop_before_start_is_safe():
    recorder, _ = make_recorder()
    assert recorder.stop().size == 0


def test_recorder_passes_the_chosen_microphone_to_the_stream():
    recorder, holder = make_recorder(device=3)
    recorder.start()
    assert holder["device"] == 3


def test_recorder_defaults_to_the_system_microphone():
    recorder, holder = make_recorder()
    recorder.start()
    assert holder["device"] is None
