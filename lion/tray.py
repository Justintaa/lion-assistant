"""The tray icon. Thin on purpose: the real logic is in background.py, where it can be tested."""
from __future__ import annotations

import sys
import subprocess
import os
import threading
import traceback

from .background import LOG_PATH, Controller, listen_forever
from .config import ROOT


def make_icon_image(muted: bool):
    """A round icon: green while listening, grey while muted."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill=(120, 120, 120, 255) if muted else (46, 160, 67, 255))
    try:
        font = ImageFont.load_default(size=38)
        draw.text((32, 33), "L", fill=(255, 255, 255, 255), font=font, anchor="mm")
    except (TypeError, ValueError):             # older Pillow: no sized default font
        draw.text((26, 24), "L", fill=(255, 255, 255, 255))
    return image


def _beep(high: bool) -> None:
    try:
        import winsound

        winsound.Beep(1000 if high else 600, 120)
    except ImportError:
        pass


def run_tray(shortcuts, make_speaker, quiet: bool = False) -> None:
    import pystray

    from lion.acknowledge import Acknowledger
    from lion.commands import handle
    from lion.listener import MicFrames, run_wake_loop
    from lion.stt import Transcriber, build_prompt
    from lion.timers import SharedSpeaker, default_scheduler, make_notifier
    from lion.wakeword import load_detector

    controller = Controller()
    scheduler = default_scheduler()
    icon = pystray.Icon("Lion", make_icon_image(False), "Lion: starting...")

    def refresh() -> None:
        icon.icon = make_icon_image(controller.muted)
        icon.title = "Lion: muted" if controller.muted else "Lion: listening"
        _beep(high=not controller.muted)

    controller.on_change = refresh

    def quit_lion(icon_, item) -> None:
        controller.request_quit()
        scheduler.stop()
        icon_.stop()

    icon.menu = pystray.Menu(
        pystray.MenuItem(lambda item: "Unmute" if controller.muted else "Mute listening",
                         lambda icon_, item: controller.toggle_mute(), default=True),
        pystray.MenuItem("Voice volume",
                         lambda icon_, item: subprocess.Popen([sys.executable, str(ROOT / "main.py"), "--volume"])),
        pystray.MenuItem("Open Lion folder", lambda icon_, item: os.startfile(ROOT)),
        pystray.MenuItem("Open log", lambda icon_, item: os.startfile(LOG_PATH)),
        pystray.MenuItem("Quit Lion", quit_lion),
    )

    def worker() -> None:
        try:
            detector = load_detector(shortcuts)
            transcriber = Transcriber(shortcuts.stt_model)
            speaker = SharedSpeaker(make_speaker(shortcuts, quiet))
            scheduler.start(make_notifier(speaker))   # alerts still go off while listening is muted
            acknowledge = Acknowledger(speaker, shortcuts.wake_replies)
            acknowledge.warm()                        # get the short replies ready so they play instantly

            def run_once(frames) -> None:
                detector.reset()
                run_wake_loop(frames, detector, transcriber,
                              handler=lambda text: handle(text, shortcuts),
                              get_prompt=lambda: build_prompt(shortcuts),
                              speak=speaker.say, beep=acknowledge, should_stop=controller.should_stop)

            icon.title = "Lion: listening"
            try:
                icon.notify(f'Say "{detector.label}", wait for Lion to answer, then give a command.', "Lion is listening")
            except Exception:
                pass                              # notifications are a nicety, never required
            listen_forever(controller, lambda: MicFrames(device=shortcuts.input_device), run_once)
        except Exception:
            traceback.print_exc()                 # goes to the log file
            try:
                icon.notify("Lion hit a problem and stopped. See Open log in the tray menu.", "Lion")
            except Exception:
                pass

    def setup(icon_) -> None:
        icon_.visible = True
        threading.Thread(target=worker, daemon=True).start()

    icon.run(setup)
