"""Remembers how loud Lion talks."""
import json

from .config import ROOT                             # the main Lion folder

VOLUME_FILE = ROOT / "data" / "voice_volume.json"    # git ignores the data folder


def save_volume(percent, file=VOLUME_FILE):
    """Save the volume so it's still there next time."""
    file.parent.mkdir(exist_ok=True)                 # make the data folder if it's missing
    with open(file, "w", encoding="utf-8") as f:
        json.dump({"volume": percent}, f, indent=2)


def load_volume(file=VOLUME_FILE):
    """Read the saved volume, or 100 if there isn't a good one."""
    try:
        with open(file, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data["volume"]
    except (OSError, ValueError, KeyError):
        return 100