"""tests for finding installed apps and opening them"""

import json

from lion.app_scan import parse_apps
from lion.commands import handle
from lion.config import Shortcuts

def test_keeps_real_appds():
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