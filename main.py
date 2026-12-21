"""Lion. `python main.py` = text mode, `--voice` = push-to-talk, `--listen` = wake word."""
import argparse

from lion import __version__
from lion.commands import handle
from lion.config import load_shortcuts
from lion.steam_scan import scan_steam_library


def text_loop(shortcuts) -> None:
    print("Type a command, or 'quit' to exit.")
    while True:
        try:
            text = input("lion> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"quit", "exit"}:
            break
        if text:
            print(handle(text, shortcuts))


def voice_mode(shortcuts) -> None:
    # Imported here so text mode works even if the speech libraries aren't installed.
    from lion.audio import Recorder
    from lion.stt import Transcriber, build_prompt
    from lion.voice import run_voice_loop

    try:
        run_voice_loop(
            Recorder(device=shortcuts.input_device),
            Transcriber(shortcuts.stt_model),
            handler=lambda text: handle(text, shortcuts),
            get_prompt=lambda: build_prompt(shortcuts),
        )
    except (EOFError, KeyboardInterrupt):
        pass


def listen_mode(shortcuts) -> None:
    from lion.listener import MicFrames, run_wake_loop
    from lion.stt import Transcriber, build_prompt
    from lion.wakeword import WakeWordDetector

    detector = WakeWordDetector(shortcuts.wake_word, shortcuts.wake_threshold)
    print("Loading the wake word model (the first run downloads it)...")
    detector.load()
    try:
        with MicFrames(device=shortcuts.input_device) as frames:
            run_wake_loop(
                frames,
                detector,
                Transcriber(shortcuts.stt_model),
                handler=lambda text: handle(text, shortcuts),
                get_prompt=lambda: build_prompt(shortcuts),
            )
    except KeyboardInterrupt:
        print("\nGoodbye.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lion, a voice assistant for opening things on your PC.")
    parser.add_argument("--voice", action="store_true", help="talk to Lion with your microphone (push-to-talk)")
    parser.add_argument("--listen", action="store_true", help="always listen for the wake word, then take a command")
    args = parser.parse_args()

    shortcuts = load_shortcuts()
    shortcuts.steam_library = scan_steam_library(shortcuts.steam_path)
    print(f"Lion v{__version__}. Found {len(shortcuts.steam_library)} Steam games.")
    if args.listen:
        listen_mode(shortcuts)
    elif args.voice:
        voice_mode(shortcuts)
    else:
        text_loop(shortcuts)


if __name__ == "__main__":
    main()
