import numpy as np

from lion.listener import FRAME_SAMPLES, MicFrames, capture_utterance, frame_level, run_wake_loop

QUIET = np.zeros(FRAME_SAMPLES, dtype=np.int16)
SPEECH = np.full(FRAME_SAMPLES, 3000, dtype=np.int16)
TRIGGER = np.zeros(FRAME_SAMPLES, dtype=np.int16)
TRIGGER[0] = 1  # the fake detector fires on this frame


class FakeFrames:
    """Frames from a list, behaving like the real MicFrames."""

    def __init__(self, frames):
        self._it = iter(frames)
        self.drains = 0

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._it)

    def drain(self):
        self.drains += 1


def test_frame_level():
    assert frame_level(QUIET) == 0.0
    assert 0.08 < frame_level(SPEECH) < 0.1
    assert frame_level(np.zeros(0, dtype=np.int16)) == 0.0


# ------------------------------------------------------------ capturing a command
def test_capture_stops_after_a_second_of_silence():
    frames = FakeFrames([QUIET] * 5 + [SPEECH] * 4 + [QUIET] * 40)
    audio = capture_utterance(frames)
    # 2 frames of pre-roll + 4 speech + 13 quiet frames (13 x 80 ms is just over 1 second)
    assert audio.size == (2 + 4 + 13) * FRAME_SAMPLES
    assert audio.dtype == np.float32
    assert np.max(np.abs(audio)) < 1.0


def test_capture_gives_up_if_nobody_speaks():
    frames = FakeFrames([QUIET] * 200)
    audio = capture_utterance(frames)
    assert audio.size == 0
    assert len(list(frames)) == 200 - 50   # stopped after 4 seconds (50 frames)


def test_capture_is_capped_at_max_length():
    frames = FakeFrames([SPEECH] * 300)
    audio = capture_utterance(frames)
    assert audio.size == 100 * FRAME_SAMPLES  # 8 seconds


def test_short_pause_inside_a_sentence_does_not_end_capture():
    frames = FakeFrames([SPEECH] * 3 + [QUIET] * 6 + [SPEECH] * 3 + [QUIET] * 40)
    audio = capture_utterance(frames)
    assert audio.size >= (3 + 6 + 3) * FRAME_SAMPLES


def test_capture_leaves_remaining_frames_for_the_caller():
    frames = FakeFrames([SPEECH] * 3 + [QUIET] * 40)
    capture_utterance(frames)
    assert next(frames) is not None  # the stream wasn't used up


# ------------------------------------------------------------------- the main loop
class FakeDetector:
    label = "hey jarvis"

    def __init__(self):
        self.resets = 0

    def process(self, frame):
        return bool(frame[0] == 1)

    def reset(self):
        self.resets += 1


class FakeTranscriber:
    def __init__(self, texts):
        self.texts = list(texts)
        self.loaded = False

    def load(self):
        self.loaded = True

    def transcribe(self, audio, prompt=None):
        return self.texts.pop(0)


def run(frames, texts, handler=None):
    frames = FakeFrames(frames)
    detector, transcriber = FakeDetector(), FakeTranscriber(texts)
    printed, beeps, handled = [], [], []

    def default_handler(text):
        handled.append(text)
        return f"did: {text}"

    run_wake_loop(frames, detector, transcriber, handler or default_handler, get_prompt=lambda: "hints",
                  beep=lambda: beeps.append(1), print_fn=printed.append)
    return frames, detector, transcriber, printed, beeps, handled


COMMAND = [TRIGGER] + [SPEECH] * 3 + [QUIET] * 20


def test_wake_word_then_command_runs_the_command():
    frames, detector, transcriber, printed, beeps, handled = run(
        [QUIET] * 3 + COMMAND + [QUIET] * 5, ["open warframe on steam"])
    assert transcriber.loaded
    assert len(beeps) == 1
    assert handled == ["open warframe on steam"]
    assert 'Heard: "open warframe on steam"' in printed
    assert "did: open warframe on steam" in printed
    assert frames.drains == 2                      # after the beep and after the command
    assert detector.resets >= 2


def test_no_wake_word_means_nothing_happens():
    _, _, _, _, beeps, handled = run([QUIET] * 50 + [SPEECH] * 10, [])
    assert beeps == [] and handled == []


def test_two_commands_in_a_row():
    _, _, _, _, beeps, handled = run(COMMAND + [QUIET] * 3 + COMMAND, ["open youtube", "rescan games"])
    assert len(beeps) == 2
    assert handled == ["open youtube", "rescan games"]


def test_silence_after_wake_word_says_it_didnt_catch_anything():
    _, _, _, printed, _, handled = run([TRIGGER] + [QUIET] * 100, [])
    assert handled == []
    assert any("didn't catch" in line for line in printed)


def test_unclear_speech_is_not_sent_to_the_handler():
    _, _, _, printed, _, handled = run(COMMAND, [""])
    assert handled == []
    assert any("didn't catch" in line for line in printed)


def test_a_failing_command_does_not_stop_listening():
    calls = []

    def flaky(text):
        calls.append(text)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return "ok"

    _, _, _, printed, beeps, _ = run(COMMAND + [QUIET] * 3 + COMMAND, ["one", "two"], handler=flaky)
    assert calls == ["one", "two"]
    assert len(beeps) == 2
    assert any("boom" in line for line in printed)


# ----------------------------------------------------------------- the microphone
class FakeStream:
    def __init__(self):
        self.started = self.stopped = self.closed = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def close(self):
        self.closed = True


def test_micframes_yields_frames_in_order_and_cleans_up():
    holder = {}

    def factory(samplerate, frame_samples, callback, device=None):
        holder.update(callback=callback, samplerate=samplerate, frame_samples=frame_samples,
                      device=device, stream=FakeStream())
        return holder["stream"]

    with MicFrames(device=2, stream_factory=factory) as mic:
        holder["callback"](np.full((FRAME_SAMPLES, 1), 7, dtype=np.int16), FRAME_SAMPLES, None, None)
        holder["callback"](np.full((FRAME_SAMPLES, 1), 9, dtype=np.int16), FRAME_SAMPLES, None, None)
        assert next(mic)[0] == 7
        assert next(mic)[0] == 9
    assert holder["samplerate"] == 16000 and holder["frame_samples"] == FRAME_SAMPLES and holder["device"] == 2
    assert holder["stream"].started and holder["stream"].stopped and holder["stream"].closed


def test_micframes_drain_discards_waiting_audio():
    holder = {}

    def factory(samplerate, frame_samples, callback, device=None):
        holder["callback"] = callback
        return FakeStream()

    with MicFrames(stream_factory=factory) as mic:
        for value in (1, 2, 3):
            holder["callback"](np.full((FRAME_SAMPLES, 1), value, dtype=np.int16), FRAME_SAMPLES, None, None)
        mic.drain()
        holder["callback"](np.full((FRAME_SAMPLES, 1), 4, dtype=np.int16), FRAME_SAMPLES, None, None)
        assert next(mic)[0] == 4


def test_wake_loop_speaks_the_reply_before_listening_again():
    frames = FakeFrames(COMMAND + [QUIET] * 3)
    spoken, events = [], []
    original_drain = frames.drain
    frames.drain = lambda: (events.append("drain"), original_drain())[1]
    run_wake_loop(frames, FakeDetector(), FakeTranscriber(["open youtube"]), lambda t: f"did: {t}",
                  get_prompt=lambda: "", beep=lambda: None, print_fn=lambda _: None,
                  speak=lambda reply: (spoken.append(reply), events.append("speak")))
    assert spoken == ["did: open youtube"]
    assert events.index("speak") < len(events) - 1 and events[-1] == "drain"   # drained after speaking


def test_failed_commands_are_not_spoken():
    frames = FakeFrames(COMMAND)
    spoken = []

    def boom(text):
        raise RuntimeError("x")

    run_wake_loop(frames, FakeDetector(), FakeTranscriber(["one"]), boom, get_prompt=lambda: "",
                  beep=lambda: None, print_fn=lambda _: None, speak=spoken.append)
    assert spoken == []


# ------------------------------------------------------------ follow-up answers ("Close Spotify?" ... "yes")
class _Ask(str):
    expects_answer = True


class _Transcriber:
    def __init__(self, texts):
        self.texts = list(texts)

    def load(self):
        pass

    def transcribe(self, audio, prompt):
        return self.texts.pop(0)


def _wake(handler, texts, captures):
    spoken, lines = [], []
    detector = type("D", (), {"label": "hey lion", "process": lambda self, f: bool(f[0]), "reset": lambda self: None})()
    caps = iter(captures)
    run_wake_loop(FakeFrames([TRIGGER, QUIET]), detector, _Transcriber(texts), handler, lambda: "",
                  beep=lambda: None, print_fn=lines.append, capture=lambda frames, **kw: next(caps),
                  speak=spoken.append)
    return spoken, lines


def test_a_question_reply_listens_for_a_yes_or_no_without_the_wake_word():
    heard = []

    def handler(text):
        heard.append(text)
        return _Ask("Close Spotify?") if text == "close spotify" else "Closed Spotify."

    audio = np.ones(10, dtype=np.float32)
    spoken, _ = _wake(handler, ["close spotify", "yes"], [audio, audio])
    assert heard == ["close spotify", "yes"]
    assert spoken == ["Close Spotify?", "Closed Spotify."]


def test_silence_after_a_question_counts_as_no():
    heard = []

    def handler(text):
        heard.append(text)
        return _Ask("Close Spotify?") if text == "close spotify" else "Okay, leaving spotify open."

    audio = np.ones(10, dtype=np.float32)
    spoken, lines = _wake(handler, ["close spotify"], [audio, np.zeros(0, dtype=np.float32)])
    assert heard == ["close spotify", "no"]
    assert "No answer heard." in lines


def test_normal_replies_do_not_listen_again():
    audio = np.ones(10, dtype=np.float32)
    spoken, _ = _wake(lambda t: "Opening steam.", ["open steam"], [audio])
    assert spoken == ["Opening steam."]
