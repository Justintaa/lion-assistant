"""Lion. `python main.py` = text mode, `--voice` = push-to-talk, `--listen` = wake word. Add `--quiet` to turn off spoken replies."""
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


def make_speaker(shortcuts, quiet: bool):
    from lion.speech import Speaker

    return Speaker(enabled=shortcuts.speak and not quiet, rate=shortcuts.speech_rate)


def voice_mode(shortcuts, quiet: bool = False) -> None:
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
            speak=make_speaker(shortcuts, quiet).say,
        )
    except (EOFError, KeyboardInterrupt):
        pass


def listen_mode(shortcuts, quiet: bool = False) -> None:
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
                speak=make_speaker(shortcuts, quiet).say,
            )
    except KeyboardInterrupt:
        print("\nGoodbye.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Lion, a voice assistant for opening things on your PC.")
    parser.add_argument("--voice", action="store_true", help="talk to Lion with your microphone (push-to-talk)")
    parser.add_argument("--listen", action="store_true", help="always listen for the wake word, then take a command")
    parser.add_argument("--quiet", action="store_true", help="don't speak replies out loud")
    args = parser.parse_args()

    shortcuts = load_shortcuts()
    shortcuts.steam_library = scan_steam_library(shortcuts.steam_path)
    print(f"Lion v{__version__}. Found {len(shortcuts.steam_library)} Steam games.")
    if args.listen:
        listen_mode(shortcuts, args.quiet)
    elif args.voice:
        voice_mode(shortcuts, args.quiet)
    else:
        text_loop(shortcuts)


if __name__ == "__main__":
    main()
