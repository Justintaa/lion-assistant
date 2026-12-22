import json

import numpy as np
import pytest

from lion.config import CONFIG_DIR, Shortcuts, load_shortcuts
from lion.vosk_wake import VoskWakeDetector, phrase_in
from lion.wakeword import WakeWordDetector, make_detector

FRAME = np.zeros(1280, dtype=np.int16)
EXAMPLE_CONFIG = CONFIG_DIR / "shortcuts.example.toml"


@pytest.mark.parametrize("text,expected", [
    ("hey lion", True), ("Hey, Lion!", True), ("um hey lion open steam", True),
    ("lion", False), ("hey", False), ("hey line", False), ("lion hey", False), ("", False),
])
def test_phrase_matching(text, expected):
    assert phrase_in(text, "hey lion") is expected


def test_empty_phrase_never_matches():
    assert phrase_in("hey lion", "") is False


class FakeRecognizer:
    """Mimics Vosk: AcceptWaveform returns True at the end of an utterance."""

    def __init__(self, steps):
        self.steps = list(steps)           # (is_final, text)
        self.fed, self.resets, self._current = [], 0, None

    def AcceptWaveform(self, data):
        self.fed.append(data)
        self._current = self.steps.pop(0)
        return self._current[0]

    def Result(self):
        return json.dumps({"text": self._current[1]})

    def PartialResult(self):
        return json.dumps({"partial": self._current[1]})

    def Reset(self):
        self.resets += 1


def detector(steps, phrase="hey lion"):
    recognizer, made = FakeRecognizer(steps), []

    def factory(p, model, rate):
        made.append((p, model, rate))
        return recognizer

    return VoskWakeDetector(phrase, recognizer_factory=factory), recognizer, made


def test_partial_results_can_trigger_quickly():
    det, rec, _ = detector([(False, ""), (False, "hey"), (False, "hey lion")])
    assert [det.process(FRAME) for _ in range(3)] == [False, False, True]
    assert rec.fed[0] == FRAME.tobytes()


def test_final_results_can_trigger_too():
    det, _, _ = detector([(True, "hey lion")])
    assert det.process(FRAME) is True


def test_other_speech_does_not_trigger():
    det, _, _ = detector([(False, "the"), (True, "the lion king"), (False, "hey line")])
    assert [det.process(FRAME) for _ in range(3)] == [False, False, False]


def test_phrase_is_normalised_and_the_recognizer_is_built_once():
    det, _, made = detector([(False, ""), (False, "")], phrase="  Hey Lion ")
    det.process(FRAME); det.process(FRAME)
    assert made == [("hey lion", "vosk-model-small-en-us-0.15", 16000)] and det.label == "hey lion"


def test_reset_clears_the_recognizer():
    det, rec, _ = detector([])
    det.reset()
    assert rec.resets == 1


# ------------------------------------------------------------------ choosing the engine
def test_make_detector_picks_the_engine():
    assert isinstance(make_detector(Shortcuts()), WakeWordDetector)
    vosk = make_detector(Shortcuts(wake_engine="vosk", wake_phrase="hey buddy"))
    assert isinstance(vosk, VoskWakeDetector) and vosk.label == "hey buddy"


def test_config_defaults_and_overrides(tmp_path):
    s = load_shortcuts(EXAMPLE_CONFIG)          # the shipped defaults, not your own private config
    assert s.wake_engine == "openwakeword" and s.wake_phrase == "hey lion"
    path = tmp_path / "s.toml"
    path.write_text('[settings]\nwake_engine = "VOSK"\nwake_phrase = "ok lion"\n', encoding="utf-8")
    loaded = load_shortcuts(path)
    assert loaded.wake_engine == "vosk" and loaded.wake_phrase == "ok lion"


# ------------------------------------------------------ your own trained openWakeWord model
def test_label_of_a_custom_model_file_is_its_name():
    assert WakeWordDetector(r"C:\models\hey_lion.onnx").label == "hey lion"
    assert WakeWordDetector("hey_jarvis").label == "hey jarvis"


# ------------------------------------------------------------------ falling back
def test_load_detector_falls_back_to_the_built_in_wake_word(monkeypatch):
    import lion.vosk_wake as vosk_wake
    from lion.wakeword import load_detector

    def no_model(phrase, model, rate):
        raise OSError("couldn't download the model")

    monkeypatch.setattr(vosk_wake, "_default_recognizer_factory", no_model)

    class Loaded(WakeWordDetector):
        def load(self):
            return object()

    monkeypatch.setattr("lion.wakeword.WakeWordDetector", Loaded)
    printed = []
    detector = load_detector(Shortcuts(wake_engine="vosk", wake_phrase="hey lion"), print_fn=printed.append)
    assert detector.label == "hey jarvis"
    assert "hey lion" in printed[0] and "download" in printed[0] and "hey jarvis" in printed[0]


def test_load_detector_returns_the_custom_phrase_when_it_works(monkeypatch):
    import lion.vosk_wake as vosk_wake
    from lion.wakeword import load_detector

    monkeypatch.setattr(vosk_wake, "_default_recognizer_factory", lambda p, m, r: FakeRecognizer([]))
    detector = load_detector(Shortcuts(wake_engine="vosk", wake_phrase="hey lion"), print_fn=lambda _: None)
    assert isinstance(detector, VoskWakeDetector)


def test_a_broken_built_in_wake_word_still_raises(monkeypatch):
    from lion.wakeword import load_detector

    class Broken(WakeWordDetector):
        def load(self):
            raise RuntimeError("no model")

    monkeypatch.setattr("lion.wakeword.WakeWordDetector", Broken)
    with pytest.raises(RuntimeError):
        load_detector(Shortcuts(), print_fn=lambda _: None)


# ------------------------------------------------------------------ careful mode (fewer false wakes while singing)
def careful(steps):
    recognizer = FakeRecognizer(steps)
    return VoskWakeDetector("hey lion", recognizer_factory=lambda *a: recognizer, careful=True), recognizer


def test_careful_mode_ignores_early_guesses_and_waits_for_the_pause():
    det, _ = careful([(False, "hey"), (False, "hey lion"), (True, "hey lion")])
    assert [det.process(FRAME) for _ in range(3)] == [False, False, True]


def test_careful_mode_accepts_the_phrase_with_at_most_one_stray_sound():
    for heard in ("hey lion", "unk hey lion", "[unk] hey lion", "hey lion unk"):
        det, _ = careful([(True, heard)])
        assert det.process(FRAME) is True, heard


def test_careful_mode_ignores_phrases_inside_singing_or_conversation():
    for heard in ("unk unk hey lion unk unk", "hey lion king is a great movie", "and then i said hey lion"):
        det, _ = careful([(True, heard)])
        assert det.process(FRAME) is False, heard


def test_fast_mode_is_still_available():
    det, _, _ = detector([(False, "hey lion")])
    assert det.process(FRAME) is True


def test_wake_mode_setting(tmp_path):
    assert Shortcuts().wake_mode == "careful"
    assert make_detector(Shortcuts(wake_engine="vosk")).careful is True
    assert make_detector(Shortcuts(wake_engine="vosk", wake_mode="fast")).careful is False
    path = tmp_path / "s.toml"
    path.write_text('[settings]\nwake_mode = "FAST"\n', encoding="utf-8")
    assert load_shortcuts(path).wake_mode == "fast"
