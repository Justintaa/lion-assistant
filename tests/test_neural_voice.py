from types import SimpleNamespace

import numpy as np

from lion.neural_voice import LEAD_SILENCE, TAIL_SILENCE, PiperRunner, length_scale, pitch_factor
from lion.speech import FallbackRunner


class FakeVoice:
    def __init__(self):
        self.calls = []

    def synthesize(self, text, config):
        self.calls.append((text, config))
        for n in (3, 2):
            yield SimpleNamespace(audio_int16_array=np.full(n, 7, dtype=np.int16), sample_rate=22050)


def make_runner(tmp_path, existing=False, voice=None, pitch=0):
    log = SimpleNamespace(downloads=[], loads=[], played=[], printed=[])
    if existing:
        (tmp_path / "en_GB-alan-medium.onnx").write_text("")

    def downloader(name, folder):
        log.downloads.append((name, folder))
        (folder / f"{name}.onnx").write_text("")
        return name

    def loader(path):
        log.loads.append(path)
        return voice or FakeVoice()

    runner = PiperRunner("en_GB-alan-medium", tmp_path, downloader=downloader, loader=loader,
                         player=lambda audio, rate: log.played.append((audio, rate)),
                         config_factory=lambda rate, tempo=1.0: f"config@{rate}@{tempo}", print_fn=log.printed.append, pitch=pitch)
    return runner, log


def test_first_use_downloads_the_voice_then_loads_it(tmp_path):
    runner, log = make_runner(tmp_path)
    runner.prepare()
    assert log.downloads == [("en_GB-alan-medium", tmp_path)]
    assert log.loads == [tmp_path / "en_GB-alan-medium.onnx"]
    assert any("Downloading" in line for line in log.printed)


def test_an_existing_voice_is_not_downloaded_again(tmp_path):
    runner, log = make_runner(tmp_path, existing=True)
    runner.prepare()
    runner.prepare()
    assert log.downloads == [] and len(log.loads) == 1


def test_speaking_joins_the_audio_and_plays_it(tmp_path):
    voice = FakeVoice()
    runner, log = make_runner(tmp_path, existing=True, voice=voice)
    runner("Opening vs code.", 2)
    assert voice.calls == [("Opening vs code.", "config@2@1.0")]
    audio, sample_rate = log.played[0]
    lead, tail = int(22050 * LEAD_SILENCE), int(22050 * TAIL_SILENCE)
    assert audio.dtype == np.int16 and sample_rate == 22050
    assert audio[:lead].tolist() == [0] * lead and audio[-tail:].tolist() == [0] * tail   # padded so nothing is clipped
    assert audio[lead:-tail].tolist() == [7] * 5


def test_speaking_prepares_the_voice_if_you_forgot(tmp_path):
    runner, log = make_runner(tmp_path, existing=True)
    runner("Hi.", 0)
    assert len(log.loads) == 1 and len(log.played) == 1


def test_no_audio_means_nothing_is_played(tmp_path):
    class Silent:
        def synthesize(self, text, config):
            return iter(())

    runner, log = make_runner(tmp_path, existing=True, voice=Silent())
    runner("Hi.", 0)
    assert log.played == []


def test_speed_mapping():
    assert length_scale(0) == 1.0
    assert length_scale(5) < 1.0 < length_scale(-5)
    assert 0.6 <= length_scale(99) and length_scale(-99) <= 1.4


# ------------------------------------------------------------------ the fallback
def test_fallback_uses_the_natural_voice_when_it_works():
    spoken = []
    runner = FallbackRunner(lambda t, r: spoken.append(("natural", t)), lambda t, r: spoken.append(("windows", t)))
    runner("Hi.", 1)
    assert spoken == [("natural", "Hi.")]


def test_fallback_switches_to_windows_for_good_after_a_failure():
    spoken, printed = [], []

    def broken(text, rate):
        raise RuntimeError("model missing")

    runner = FallbackRunner(broken, lambda t, r: spoken.append(t), print_fn=printed.append)
    runner("One.", 0)
    runner("Two.", 0)
    assert spoken == ["One.", "Two."] and runner.using_backup
    assert len(printed) == 1 and "model missing" in printed[0]


def test_a_deeper_voice_plays_at_a_lower_rate_and_compensates_the_tempo(tmp_path):
    voice = FakeVoice()
    runner, log = make_runner(tmp_path, existing=True, voice=voice, pitch=-10)
    runner("Hi.", 0)
    assert log.played[0][1] == int(22050 * 0.9)
    assert voice.calls[0][1] == "config@0@0.9"


def test_pitch_factor_is_limited():
    assert pitch_factor(0) == 1.0 and pitch_factor(-10) == 0.9
    assert pitch_factor(-999) == 0.7 and pitch_factor(999) == 1.3
