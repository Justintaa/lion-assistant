from pathlib import Path

from lion import startup


def test_install_asks_for_a_shortcut_to_the_background_python(tmp_path):
    seen = {}
    message = startup.install(folder=tmp_path / "Startup", runner=seen.update, python="/x/python.exe")
    assert "start in the background" in message
    assert seen["LION_LINK"] == str(tmp_path / "Startup" / "Lion.lnk")
    assert seen["LION_TARGET"] == str(Path("/x/python.exe"))      # no pythonw.exe next to it, so the same exe
    assert seen["LION_ARGS"].endswith('main.py" --tray') and seen["LION_ARGS"].startswith('"')
    assert Path(seen["LION_DIR"]).name == Path(startup.ROOT).name
    assert (tmp_path / "Startup").is_dir()


def test_pythonw_is_preferred_when_it_exists(tmp_path):
    (tmp_path / "python.exe").write_text("")
    (tmp_path / "pythonw.exe").write_text("")
    assert startup.background_python(str(tmp_path / "python.exe")) == tmp_path / "pythonw.exe"


def test_install_failure_is_reported_not_raised(tmp_path):
    def broken(env):
        raise FileNotFoundError("no powershell")

    assert "couldn't set up auto-start" in startup.install(folder=tmp_path, runner=broken, python="p")


def test_remove_deletes_the_shortcut(tmp_path):
    (tmp_path / "Lion.lnk").write_text("")
    assert "no longer start" in startup.remove(tmp_path)
    assert not (tmp_path / "Lion.lnk").exists()
    assert "wasn't set" in startup.remove(tmp_path)
