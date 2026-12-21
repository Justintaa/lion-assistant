from types import SimpleNamespace

import numpy as np

from lion.config import Shortcuts
from lion.stt import Transcriber, build_prompt

SPEECH = np.full(16000, 0.1, dtype=np.float32)
SILENCE = np.zeros(16000, dtype=np.float32)


class FakeModel:
    def __init__(self, texts):
        self.texts = texts
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append(kwargs)
        return iter(SimpleNamespace(text=t) for t in self.texts), None


def make_transcriber(texts):
    model = FakeModel(texts)
    loads = []

    def factory(size):
        loads.append(size)
        return model

    return Transcriber("base.en", model_factory=factory), model, loads


def test_joins_segments_and_strips_whitespace():
    transcriber, _, _ = make_transcriber([" open warframe ", " on steam. "])
    assert transcriber.transcribe(SPEECH) == "open warframe on steam."


def test_silence_returns_empty_without_loading_the_model():
    transcriber, model, loads = make_transcriber(["Thank you."])
    assert transcriber.transcribe(SILENCE) == ""
    assert loads == [] and model.calls == []


def test_model_loads_once():
    transcriber, _, loads = make_transcriber(["hi"])
    transcriber.transcribe(SPEECH)
    transcriber.transcribe(SPEECH)
    assert loads == ["base.en"]


def test_prompt_and_english_are_passed_to_the_model():
    transcriber, model, _ = make_transcriber(["hi"])
    transcriber.transcribe(SPEECH, prompt="Names: warframe")
    call = model.calls[0]
    assert call["initial_prompt"] == "Names: warframe"
    assert call["language"] == "en"
    assert call["condition_on_previous_text"] is False


def test_build_prompt_includes_games_sites_and_nicknames():
    shortcuts = Shortcuts(steam={"cs2": 730}, steam_library={"warframe": 1, "elden ring": 2},
                          sites={"github": "x"}, search={"amazon": "x"})
    prompt = build_prompt(shortcuts)
    for word in ("cs2", "warframe", "elden ring", "github", "amazon"):
        assert word in prompt


def test_build_prompt_respects_the_length_limit_and_never_cuts_a_name_in_half():
    library = {f"game number {i}": i for i in range(500)}
    prompt = build_prompt(Shortcuts(steam_library=library), limit=200)
    assert len(prompt) <= 200
    assert not prompt.endswith("game numb")


def test_build_prompt_with_no_shortcuts_still_works():
    assert "Steam" in build_prompt(Shortcuts())
