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


def test_apps_section_is_loaded(tmp_path):
    path = tmp_path / "s.toml"
    path.write_text("[apps]\n\"VS Code\" = 'C:\\Code\\Code.exe'\n", encoding="utf-8")
    assert load_shortcuts(path).apps == {"vs code": r"C:\Code\Code.exe"}


def test_speech_settings_default_on():
    s = load_shortcuts(CONFIG_DIR / "shortcuts.example.toml")
    assert s.speak is True and s.speech_rate == 1


def test_speech_voice_defaults_to_none_and_can_be_set(tmp_path):
    assert load_shortcuts(CONFIG_DIR / "shortcuts.example.toml").speech_voice is None
    path = tmp_path / "s.toml"
    path.write_text('[settings]\nspeech_voice = "Microsoft Zira Desktop"\n', encoding="utf-8")
    assert load_shortcuts(path).speech_voice == "Microsoft Zira Desktop"


def test_piper_is_the_default_engine(tmp_path):
    s = load_shortcuts(CONFIG_DIR / "shortcuts.example.toml")
    assert s.speech_engine == "piper" and s.piper_voice == "en_GB-alan-medium"
    path = tmp_path / "s.toml"
    path.write_text('[settings]\nspeech_engine = "Windows"\npiper_voice = "en_US-amy-medium"\n', encoding="utf-8")
    loaded = load_shortcuts(path)
    assert loaded.speech_engine == "windows" and loaded.piper_voice == "en_US-amy-medium"


def test_speech_pitch_setting(tmp_path):
    assert load_shortcuts(CONFIG_DIR / "shortcuts.example.toml").speech_pitch == 0
    path = tmp_path / "s.toml"
    path.write_text("[settings]\nspeech_pitch = -8\n", encoding="utf-8")
    assert load_shortcuts(path).speech_pitch == -8
