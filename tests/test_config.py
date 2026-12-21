from lion.config import CONFIG_DIR, load_shortcuts


def test_example_shortcuts_file_loads():
    s = load_shortcuts(CONFIG_DIR / "shortcuts.example.toml")
    assert s.steam["warframe"] == 230410
    assert "{query}" in s.search["amazon"]
    assert "youtube" in s.sites


def test_stt_model_defaults_to_base_english():
    assert load_shortcuts(CONFIG_DIR / "shortcuts.example.toml").stt_model == "base.en"


def test_wake_word_settings_have_sensible_defaults():
    s = load_shortcuts(CONFIG_DIR / "shortcuts.example.toml")
    assert s.wake_word == "hey_jarvis"
    assert s.wake_threshold == 0.5
    assert s.input_device is None
