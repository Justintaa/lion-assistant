from lion.config import CONFIG_DIR, load_shortcuts


def test_example_shortcuts_file_loads():
    s = load_shortcuts(CONFIG_DIR / "shortcuts.example.toml")
    assert s.steam["warframe"] == 230410
    assert "{query}" in s.search["amazon"]
    assert "youtube" in s.sites
