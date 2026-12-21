"""Push-to-talk loop: press Enter, speak, press Enter, and Lion acts on what it heard."""
from __future__ import annotations

from typing import Callable

from .listener import say_reply

QUIT_WORDS = {"q", "quit", "exit"}


def run_voice_loop(recorder, transcriber, handler: Callable[[str], str], get_prompt: Callable[[], str],
                   input_fn: Callable[[str], str] = input, print_fn: Callable[[str], None] = print,
                   speak: Callable[[str], object] | None = None) -> None:
    """`handler` turns heard text into a reply (and does the action); `get_prompt` gives Whisper hints."""
    print_fn("Loading the speech model (the first run downloads it)...")
    transcriber.load()
    print_fn("Ready. Nothing is recorded until you press Enter, and audio is never saved.")

    while True:
        answer = input_fn("\nPress Enter to talk (or type q to quit): ").strip().lower()
        if answer in QUIT_WORDS:
            break
        recorder.start()
        input_fn("Listening... press Enter when you're done. ")
        audio = recorder.stop()

        text = transcriber.transcribe(audio, get_prompt())
        if not text:
            print_fn("I didn't hear anything. Try again a little closer or louder.")
            continue
        print_fn(f'Heard: "{text}"')
        reply = handler(text)
        print_fn(reply)
        if speak:
            say_reply(speak, reply)
