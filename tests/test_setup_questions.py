"""Tests for the setup questions. Answers are typed in by a pretend person, and nothing touches your real settings."""
from lion.config import load_shortcuts
from lion.setup_questions import EXAMPLE_FILE, app_names, run_setup, set_value


def run(tmp_path, *answers, start=None):
    file = tmp_path / "shortcuts.toml"
    if start is not None:
        file.write_text(start, encoding="utf-8")
    replies, said, started = iter(answers), [], []
    run_setup(ask=lambda prompt: next(replies), say=said.append, file=file,
              install_startup=lambda: started.append(True) or "started")
    return file, said, started


def test_answers_end_up_in_the_settings(tmp_path):
    file, _, started = run(tmp_path, "Huntley", "IL", "", "Discord, open Steam", "y")
    settings = load_shortcuts(file)
    assert (settings.weather_city, settings.weather_region) == ("Huntley", "Illinois")
    assert settings.weather_units == "fahrenheit"
    assert settings.routines["gaming"] == ["open discord", "open steam"]
    assert started == [True]


def test_city_and_state_can_be_typed_together(tmp_path):
    file, _, _ = run(tmp_path, "Toronto, Canada", "c", "", "")
    settings = load_shortcuts(file)
    assert (settings.weather_city, settings.weather_region, settings.weather_units) == ("Toronto", "Canada", "celsius")


def test_pressing_enter_changes_nothing(tmp_path):
    file, _, started = run(tmp_path, "", "", "")
    assert file.read_text(encoding="utf-8") == EXAMPLE_FILE.read_text(encoding="utf-8")
    assert started == []


def test_everything_else_in_the_file_is_kept(tmp_path):
    mine = '# my notes\n[sites]\nblog = "https://example.com"\n\n[settings]\nstt_model = "small.en"\nweather_city = "Elgin"\n\n[routines]\ngaming = [\n  "open steam",\n]\n'
    file, _, _ = run(tmp_path, "Chicago", "IL", "", "", start=mine)     # no routine question: one is already set
    settings = load_shortcuts(file)
    assert settings.weather_city == "Chicago" and settings.stt_model == "small.en"
    assert settings.sites["blog"] == "https://example.com" and settings.routines["gaming"] == ["open steam"]
    assert "# my notes" in file.read_text(encoding="utf-8")


def test_quitting_halfway_saves_nothing(tmp_path):
    file = tmp_path / "shortcuts.toml"
    answers = iter(["Huntley", "IL"])

    def ask(prompt):
        try:
            return next(answers)
        except StopIteration:
            raise KeyboardInterrupt

    run_setup(ask=ask, say=lambda text: None, file=file)
    assert load_shortcuts(file).weather_city is None


def test_quotes_and_backslashes_cannot_break_the_file(tmp_path):
    file, _, _ = run(tmp_path, 'O"Fallon\\', "Missouri", "", "", "")
    assert load_shortcuts(file).weather_city == 'O"Fallon\\'


def test_set_value_adds_missing_keys_and_sections():
    assert set_value("[settings]\n", "settings", "speak", True) == "[settings]\nspeak = true\n"
    assert set_value("", "routines", "work", ["open word"]).endswith('[routines]\nwork = ["open word"]\n')


def test_app_names_are_cleaned_up():
    assert app_names("Discord, open Steam, ,") == ["discord", "steam"]
