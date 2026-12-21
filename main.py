"""Text-only Lion (Stage 1). Type commands; audio comes in a later step."""
from lion.commands import handle
from lion.config import load_shortcuts


def main() -> None:
    shortcuts = load_shortcuts()
    print("Lion v0.0.1 (text mode). Type a command, or 'quit' to exit.")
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
