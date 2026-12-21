"""Text-only Lion (Stage 1). Type commands; audio comes in a later step."""
from lion.commands import handle
from lion import __version__
from lion.config import load_shortcuts
from lion.steam_scan import scan_steam_library


def main() -> None:
    shortcuts = load_shortcuts()
    shortcuts.steam_library = scan_steam_library(shortcuts.steam_path)
    print(f"Lion v{__version__} (text mode). Found {len(shortcuts.steam_library)} Steam games.")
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


if __name__ == "__main__":
    main()
