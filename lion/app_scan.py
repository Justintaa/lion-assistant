"""Finds the apps installed on this PC, using Windows' own Start Menu list.
"""

from __future__ import annotations

import json
import subprocess

from .steam_scan import normalize_name       # lowercases names and drops punctuation


def parse_apps(text: str) -> dict[str, str]:
    """Turn Windows' app list (JSON text) into {app name: AppID}."""
    apps: dict[str, str] = {}
    for item in json.loads(text):            # item looks like {"Name": "Discord", "AppID": "com.discord"}
        name = item["Name"]
        app_id = item["AppID"]

        # TODO 2: if "://" is in app_id, skip it: it's a link or a Steam game   
        if "://" in app_id:
            continue

        # TODO 3: if "uninstall" is in the lowercase name, skip it, so Lion can never open an uninstaller
        if "uninstall" in name.lower():
            continue

        # TODO 4: save it in apps, with normalize_name(name) as the key       
        apps[normalize_name(name)] = app_id
    return apps


def get_apps_text() -> str:
    """Ask Windows for the app list as JSON. (JSON, because the normal list cuts off long names.)"""
    script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json"
    result = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, timeout=30)
    return result.stdout.decode("utf-8")

def scan_apps() -> dict[str, str]:
    """Return {app name: AppID}, or nothing if Windows can't give us the list."""
    try:
        # TODO: get the text, pass it to parse_apps, and return the result
        text = get_apps_text()
        return parse_apps(text)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
