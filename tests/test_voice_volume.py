"""Tests for how loud Lion talks."""
import numpy as np

from lion.neural_voice import apply_volume
from lion.voice_volume import load_volume, save_volume

SOUND = np.array([1000, -2000, 30000], dtype=np.int16)      # a tiny pretend sound


def test_half_volume_is_half_as_loud():
    assert apply_volume(SOUND, 50).tolist() == [500, -1000, 15000]


def test_volume_never_goes_past_100():
    # TODO 1: 500 should give back the same sound as SOUND
    assert apply_volume(SOUND, 500).tolist() == SOUND.tolist()


def test_volume_is_remembered(tmp_path):
    file = tmp_path / "volume.json"
    # TODO 2: save 40 to file, then assert that loading it gives back 40
    save_volume(40, file)
    assert load_volume(file) == 40


def test_broken_file_means_full_volume(tmp_path):
    file = tmp_path / "volume.json"
    # TODO 3: write "oops" in the file, then assert that loading it gives 100
    file.write_text("oops")
    assert load_volume(file) == 100