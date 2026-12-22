"""tests for finding installed apps and opening them"""

import json

from lion.app_scan import parse_apps
from lion.commands import handle
from lion.config import Shortcuts

def test_keeps_real_apps():
    text = json.dumps([{"Name": "Discord", "AppID": "com.discord"}])      # a pretend app list
    assert parse_apps(text) == {"discord": "com.discord"}
    
def test_skips_links_and_uninstallers():
    text = json.dumps([
        {"Name": "Visit Java.com", "AppID": "https://java.com/"},
        {"Name": "Uninstall pretend", "AppID": "com.pretend.uninstaller"}
    ])
    assert parse_apps(text) == {}
    
def test_opens_an_app_it_found():
    opened = []
    shortcuts = Shortcuts(app_library={"voicemod": "net.voicemod.desktop"})
    reply = handle("open voicemod", shortcuts, launcher=opened.append)
    assert reply == "Opening voicemod."
    assert opened == ["shell:AppsFolder\\net.voicemod.desktop"]
    
def test_open_ignores_the_and_my():
    opened = []
    shortcuts = Shortcuts(app_library={"voicemod": "net.voicemod.desktop"})
    reply1 = handle("open the voicemod", shortcuts, launcher=opened.append)
    reply2 = handle("open my voicemod", shortcuts, launcher=opened.append)
    assert reply1 == "Opening voicemod."
    assert reply2 == "Opening voicemod."
    opened_count = opened.count("shell:AppsFolder\\net.voicemod.desktop")
    assert opened_count == 2, f"Expected voicemod to be opened twice, but it was opened {opened_count} times."


def test_open_keeps_the_when_its_part_of_the_name():
    opened = []
    shortcuts = Shortcuts(app_library={"the ship": "com.the_ship.desktop"})
    reply = handle("open the ship", shortcuts, launcher=opened.append)
    assert reply == "Opening the ship."