"""Lion. `python main.py` = text mode, `--voice` = push-to-talk, `--listen` = wake word. `--tray` = background. Add `--quiet` to turn off spoken replies."""
import argparse

from lion.app_scan import scan_apps
from lion import __version__
from lion.timers import SharedSpeaker, default_scheduler, make_notifier
from lion.commands import handle
from lion.config import load_shortcuts
from lion.steam_scan import scan_steam_library
from lion.voice_volume import load_volume


def text_loop(shortcuts) -> None:
    print("Type a command, or 'quit' to exit.")

    class Silent:                                         # typed mode: timers print and chime instead of speaking
        def say(self, *args, **kwargs):
            return False

    scheduler = default_scheduler()
    scheduler.start(make_notifier(Silent()))
    while True:
        try:
            text = input("lion> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"quit", "exit"}:
            break
        if text:
            print(handle(text, shortcuts))
    scheduler.stop()


def make_speaker(shortcuts, quiet: bool):
    from lion.speech import FallbackRunner, Speaker, make_powershell_runner

    windows = make_powershell_runner(shortcuts.speech_voice)
    runner = windows
    if shortcuts.speak and not quiet and shortcuts.speech_engine == "piper":
        try:
            from lion.neural_voice import PiperRunner

            natural = PiperRunner(shortcuts.piper_voice, pitch=shortcuts.speech_pitch)
            natural.get_volume = load_volume
            natural.prepare()                       # downloads the voice the first time
            runner = FallbackRunner(natural, windows)
        except Exception as error:                  # not installed, offline, unknown voice name, ...
            print(f"Couldn't set up the natural voice ({error}). Using the Windows voice instead.")
    return Speaker(enabled=shortcuts.speak and not quiet, rate=shortcuts.speech_rate, runner=runner)


def voice_mode(shortcuts, quiet: bool = False) -> None:
    # Imported here so text mode works even if the speech libraries aren't installed.
    from lion.audio import Recorder
    from lion.stt import Transcriber, build_prompt
    from lion.voice import run_voice_loop

    speaker = SharedSpeaker(make_speaker(shortcuts, quiet))
    scheduler = default_scheduler()
    scheduler.start(make_notifier(speaker))               # so timers and reminders go off while Lion is open
    try:
        run_voice_loop(
            Recorder(device=shortcuts.input_device),
            Transcriber(shortcuts.stt_model),
            handler=lambda text: handle(text, shortcuts),
            get_prompt=lambda: build_prompt(shortcuts),
            speak=speaker.say,
        )
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        scheduler.stop()


def listen_mode(shortcuts, quiet: bool = False) -> None:
    from lion.listener import MicFrames, run_wake_loop
    from lion.stt import Transcriber, build_prompt
    from lion.wakeword import load_detector

    from lion.acknowledge import Acknowledger

    print("Loading the wake word model (the first run downloads it)...")
    detector = load_detector(shortcuts)
    speaker = SharedSpeaker(make_speaker(shortcuts, quiet))
    acknowledge = Acknowledger(speaker, shortcuts.wake_replies)
    acknowledge.warm()
    scheduler = default_scheduler()
    scheduler.start(make_notifier(speaker))               # timers, alarms and reminders keep running while you listen
    try:
        with MicFrames(device=shortcuts.input_device) as frames:
            run_wake_loop(
                frames,
                detector,
                Transcriber(shortcuts.stt_model),
                handler=lambda text: handle(text, shortcuts),
                get_prompt=lambda: build_prompt(shortcuts),
                speak=speaker.say,
                beep=acknowledge,
            )
    except KeyboardInterrupt:
        print("\nGoodbye.")
    finally:
        scheduler.stop()


def tray_mode(shortcuts, quiet: bool = False) -> None:
    from lion.background import already_running, redirect_output_to_log
    from lion.tray import run_tray

    if already_running():
        print("Lion is already running (look for its icon in the system tray).")
        return
    redirect_output_to_log()                          # no console window, so output goes to logs/lion.log
    run_tray(shortcuts, make_speaker, quiet)


def main() -> None:
    parser = argparse.ArgumentParser(description="Lion, a voice assistant for opening things on your PC.")
    parser.add_argument("--voice", action="store_true", help="talk to Lion with your microphone (push-to-talk)")
    parser.add_argument("--listen", action="store_true", help="always listen for the wake word, then take a command")
    parser.add_argument("--tray", action="store_true", help="run in the background with a tray icon (no console window)")
    parser.add_argument("--install-startup", action="store_true", help="start Lion in the background when you sign in")
    parser.add_argument("--remove-startup", action="store_true", help="stop Lion starting automatically")
    parser.add_argument("--voices", action="store_true", help="list the voices Lion can speak with, then exit")
    parser.add_argument("--say", nargs="?", const="Good evening. All systems are running normally.", metavar="TEXT",
                        help="speak a sample sentence with your current voice settings, then exit (for tuning)")
    parser.add_argument("--setup", action="store_true", help="answer a few questions to set up weather, a routine and auto-start")
    parser.add_argument("--volume", action="store_true", help="open a slider for how loud Lion talks")
    parser.add_argument("--spotify-login", action="store_true", help="connect Lion to your Spotify (one time) so it can play music")
    parser.add_argument("--quiet", action="store_true", help="don't speak replies out loud")
    args = parser.parse_args()

    if args.install_startup or args.remove_startup:
        from lion import startup

        print(startup.install() if args.install_startup else startup.remove())
        return

    if args.spotify_login:
        from lion import spotify

        client_id = load_shortcuts().spotify_client_id
        if not client_id:
            print(spotify.SETUP_STEPS)
            return
        try:
            print(spotify.login(client_id))
        except spotify.SpotifyError as error:
            print(f"Spotify login failed: {error}")
        return

    if args.setup:
        from lion.setup_questions import run_setup

        run_setup()
        return

    if args.volume:
        from lion.volume_window import open_volume_window

        open_volume_window()
        return
    
    if args.voices:
        from lion.speech import list_voices

        voices = list_voices()
        print("\n".join(voices) if voices else "I couldn't list any voices on this PC.")
        if voices:
            print('\nPut one in config/shortcuts.toml under [settings], for example: speech_voice = "' + voices[0] + '"')
        return

    if args.say is not None:
        make_speaker(load_shortcuts(), quiet=False).say(args.say, shorten=False)
        return

    shortcuts = load_shortcuts()
    shortcuts.steam_library = scan_steam_library(shortcuts.steam_path)
    shortcuts.app_library = scan_apps()
    if args.tray:
        tray_mode(shortcuts, args.quiet)
        return
    print(f"Lion v{__version__}. Found {len(shortcuts.steam_library)} Steam games.")
    if args.listen:
        listen_mode(shortcuts, args.quiet)
    elif args.voice:
        voice_mode(shortcuts, args.quiet)
    else:
        text_loop(shortcuts)


if __name__ == "__main__":
    main()
