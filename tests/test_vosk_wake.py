import json

import numpy as np
import pytest

from lion.config import Shortcuts, load_shortcuts
from lion.vosk_wake import VoskWakeDetector, phrase_in
from lion.wakeword import WakeWordDetector, make_detector

FRAME = np.zeros(1280, dtype=np.int16)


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
    s = load_shortcuts()
    assert s.wake_engine == "openwakeword" and s.wake_phrase == "hey lion"
    path = tmp_path / "s.toml"
    path.write_text('[settings]\nwake_engine = "VOSK"\nwake_phrase = "ok lion"\n', encoding="utf-8")
    loaded = load_shortcuts(path)
    assert loaded.wake_engine == "vosk" and loaded.wake_phrase == "ok lion"


# ------------------------------------------------------ your own trained openWakeWord model
def test_label_of_a_custom_model_file_is_its_name():
    assert WakeWordDetector(r"C:\models\hey_lion.onnx").label == "hey lion"
    assert WakeWordDetector("hey_jarvis").label == "hey jarvis"
