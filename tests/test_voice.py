import numpy as np

from lion.voice import run_voice_loop


class FakeRecorder:
    def __init__(self):
        self.started = 0

    def start(self):
        self.started += 1

    def stop(self):
        return np.full(16000, 0.1, dtype=np.float32)


class FakeTranscriber:
    def __init__(self, texts):
        self.texts = list(texts)
        self.loaded = False
        self.prompts = []

    def load(self):
        self.loaded = True

    def transcribe(self, audio, prompt=None):
        self.prompts.append(prompt)
        return self.texts.pop(0)


def run(inputs, texts):
    inputs = iter(inputs)
    printed, handled = [], []
    recorder, transcriber = FakeRecorder(), FakeTranscriber(texts)

    def handler(text):
        handled.append(text)
        return f"did: {text}"

    run_voice_loop(recorder, transcriber, handler, get_prompt=lambda: "hints",
                   input_fn=lambda _prompt: next(inputs), print_fn=printed.append)
    return recorder, transcriber, handled, printed


def test_quit_immediately_loads_model_but_never_records():
    recorder, transcriber, handled, _ = run(["q"], [])
    assert transcriber.loaded and recorder.started == 0 and handled == []


def test_press_enter_speak_press_enter_runs_the_command():
    recorder, transcriber, handled, printed = run(["", "", "q"], ["open warframe on steam"])
    assert recorder.started == 1
    assert handled == ["open warframe on steam"]
    assert 'Heard: "open warframe on steam"' in printed
    assert "did: open warframe on steam" in printed
    assert transcriber.prompts == ["hints"]


def test_nothing_heard_does_not_run_a_command():
    _, _, handled, printed = run(["", "", "q"], [""])
    assert handled == []
    assert any("didn't hear" in line for line in printed)


def test_several_commands_in_a_row():
    _, _, handled, _ = run(["", "", "", "", "quit"], ["open youtube", "rescan games"])
    assert handled == ["open youtube", "rescan games"]


def test_replies_are_spoken_when_a_speaker_is_given():
    inputs = iter(["", "", "q"])
    spoken = []
    run_voice_loop(FakeRecorder(), FakeTranscriber(["open youtube"]), lambda t: f"did: {t}",
                   get_prompt=lambda: "", input_fn=lambda _: next(inputs), print_fn=lambda _: None,
                   speak=spoken.append)
    assert spoken == ["did: open youtube"]
