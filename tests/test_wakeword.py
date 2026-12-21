import numpy as np

from lion.wakeword import WakeWordDetector

FRAME = np.zeros(1280, dtype=np.int16)


class FakeModel:
    def __init__(self, scores):
        self.scores = list(scores)
        self.resets = 0

    def predict(self, frame):
        return self.scores.pop(0)

    def reset(self):
        self.resets += 1


def make_detector(scores, threshold=0.5):
    model = FakeModel(scores)
    created = []

    def factory(name):
        created.append(name)
        return model

    return WakeWordDetector("hey_jarvis", threshold, model_factory=factory), model, created


def test_below_threshold_does_not_trigger():
    detector, _, _ = make_detector([{"hey_jarvis": 0.1}])
    assert detector.process(FRAME) is False


def test_at_or_above_threshold_triggers():
    detector, _, _ = make_detector([{"hey_jarvis": 0.5}, {"hey_jarvis": 0.93}])
    assert detector.process(FRAME) is True
    assert detector.process(FRAME) is True


def test_threshold_is_adjustable():
    detector, _, _ = make_detector([{"hey_jarvis": 0.4}], threshold=0.35)
    assert detector.process(FRAME) is True


def test_uses_the_highest_score_when_several_are_returned():
    detector, _, _ = make_detector([{"a": 0.1, "b": 0.9}])
    assert detector.process(FRAME) is True


def test_empty_scores_do_not_trigger():
    detector, _, _ = make_detector([{}])
    assert detector.process(FRAME) is False


def test_model_loads_once_with_the_right_name():
    detector, _, created = make_detector([{"hey_jarvis": 0.0}, {"hey_jarvis": 0.0}])
    detector.process(FRAME)
    detector.process(FRAME)
    assert created == ["hey_jarvis"]


def test_reset_clears_the_model():
    detector, model, _ = make_detector([])
    detector.reset()
    assert model.resets == 1


def test_label_is_readable():
    assert WakeWordDetector("hey_jarvis").label == "hey jarvis"
