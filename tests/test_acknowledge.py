import numpy as np

from lion.acknowledge import Acknowledger
from lion.config import CONFIG_DIR, DEFAULT_WAKE_REPLIES, load_shortcuts
from lion.neural_voice import PiperRunner
from lion.speech import FallbackRunner, Speaker
from types import SimpleNamespace


class FakeSpeaker:
    def __init__(self, works=True):
        self.said, self.warmed, self.works = [], [], works

    def say(self, text, shorten=True):
        self.said.append((text, shorten))
        return self.works

    def warm(self, phrases):
        self.warmed.append(list(phrases))


def test_says_a_phrase_without_shortening_it():
    speaker, beeps = FakeSpeaker(), []
    ack = Acknowledger(speaker, ["Yes, sir? Go ahead."], beep=lambda: beeps.append(1), chooser=lambda o: o[0])
    ack()
    assert speaker.said == [("Yes, sir? Go ahead.", False)] and beeps == []


def test_falls_back_to_a_beep_when_speech_is_unavailable():
    beeps = []
    Acknowledger(FakeSpeaker(works=False), ["Yes?"], beep=lambda: beeps.append(1))()
    assert beeps == [1]


def test_no_phrases_means_a_beep():
    speaker, beeps = FakeSpeaker(), []
    Acknowledger(speaker, [], beep=lambda: beeps.append(1))()
    Acknowledger(speaker, ["", "  "], beep=lambda: beeps.append(1))()
    assert beeps == [1, 1] and speaker.said == []


def test_never_repeats_the_same_phrase_twice_in_a_row():
    speaker = FakeSpeaker()
    ack = Acknowledger(speaker, ["a", "b", "c"], beep=lambda: None, chooser=lambda options: options[0])
    for _ in range(6):
        ack()
    said = [text for text, _ in speaker.said]
    assert all(x != y for x, y in zip(said, said[1:]))


def test_a_single_phrase_is_allowed_to_repeat():
    speaker = FakeSpeaker()
    ack = Acknowledger(speaker, ["Yes?"], beep=lambda: None)
    ack(); ack()
    assert [t for t, _ in speaker.said] == ["Yes?", "Yes?"]


def test_warm_prepares_the_phrases():
    speaker = FakeSpeaker()
    Acknowledger(speaker, ["Yes?", "Go ahead."]).warm()
    assert speaker.warmed == [["Yes?", "Go ahead."]]
    Acknowledger(speaker, []).warm()
    assert len(speaker.warmed) == 1


def test_defaults_and_config(tmp_path):
    assert load_shortcuts(CONFIG_DIR / "shortcuts.example.toml").wake_replies == DEFAULT_WAKE_REPLIES
    path = tmp_path / "s.toml"
    path.write_text('[settings]\nwake_replies = ["At your service."]\n', encoding="utf-8")
    assert load_shortcuts(path).wake_replies == ["At your service."]
    path.write_text("[settings]\nwake_replies = []\n", encoding="utf-8")
    assert load_shortcuts(path).wake_replies == []


# ----------------------------------------------------------- caching in the real voice path
class CountingVoice:
    def __init__(self):
        self.calls = 0

    def synthesize(self, text, config):
        self.calls += 1
        yield SimpleNamespace(audio_int16_array=np.full(4, 3, dtype=np.int16), sample_rate=22050)


def piper(tmp_path, voice):
    (tmp_path / "v.onnx").write_text("")
    played = []
    runner = PiperRunner("v", tmp_path, loader=lambda p: voice, player=lambda a, r: played.append((a, r)),
                         config_factory=lambda rate, tempo=1.0: None, print_fn=lambda _: None)
    return runner, played


def test_a_repeated_short_phrase_is_only_synthesized_once(tmp_path):
    voice = CountingVoice()
    runner, played = piper(tmp_path, voice)
    runner("Yes?", 0)
    runner("Yes?", 0)
    assert voice.calls == 1 and len(played) == 2


def test_warming_makes_the_first_play_instant(tmp_path):
    voice = CountingVoice()
    runner, played = piper(tmp_path, voice)
    runner.warm(["Yes?", "Go ahead."], 0)
    assert voice.calls == 2 and played == []
    runner("Go ahead.", 0)
    assert voice.calls == 2 and len(played) == 1


def test_long_text_and_other_speeds_are_not_mixed_up(tmp_path):
    voice = CountingVoice()
    runner, _ = piper(tmp_path, voice)
    runner("x" * 200, 0); runner("x" * 200, 0)
    runner("Yes?", 0); runner("Yes?", 3)
    assert voice.calls == 4


# ------------------------------------------------------------------- passthrough
def test_speaker_and_fallback_pass_warming_down():
    seen = []

    class Runner:
        def __call__(self, text, rate): pass
        def warm(self, phrases, rate): seen.append((phrases, rate))

    Speaker(rate=2, runner=Runner()).warm(["Yes?"])
    assert seen == [(["Yes?"], 2)]
    FallbackRunner(Runner(), lambda t, r: None).warm(["Hi"], 1)
    assert seen[-1] == (["Hi"], 1)


def test_a_warming_failure_is_not_fatal():
    printed = []

    class Broken:
        def __call__(self, text, rate): pass
        def warm(self, phrases, rate): raise RuntimeError("no model")

    FallbackRunner(Broken(), lambda t, r: None, print_fn=printed.append).warm(["Hi"], 0)
    assert printed and "no model" in printed[0]


def test_warming_does_nothing_for_runners_that_cant_and_when_disabled():
    Speaker(runner=lambda t, r: None).warm(["Hi"])            # no warm method: fine
    calls = []

    class Runner:
        def __call__(self, text, rate): pass
        def warm(self, phrases, rate): calls.append(1)

    Speaker(enabled=False, runner=Runner()).warm(["Hi"])
    assert calls == []
