# Lion

A small voice assistant for my PC that opens the things I ask for ("open Warframe on Steam",
"pull up hand warmers on Amazon"). It starts simple and grows: whenever I ask for something
it can't do, it writes the request to a log, and I teach it that command next.

**Status:** Stage 1, text mode, with automatic Steam game detection. Microphone, wake word, and speech-to-text come next.

## Run it

Needs Python 3.11 or newer.

```
python main.py
```

Then type commands:

```
lion> open warframe on steam
lion> open spider man on steam      (partial names work)
lion> rescan games                  (after installing something new)
lion> pull up hand warmers on amazon
lion> open youtube
```

## Steam games

Lion finds your installed Steam games on every library drive automatically, so you can say a
partial name. If more than one game matches (say, two Halo games), it asks which one you meant.
If it can't find Steam, set `steam_path` under `[settings]` in `config/shortcuts.toml`.

## Make it yours

Copy `config/shortcuts.example.toml` to `config/shortcuts.toml` and add your own sites,
search templates, and Steam game ids. Your copy is gitignored, so personal links stay private.

## Add a new command

1. Add a pattern to `PATTERNS` in `lion/router.py` (the sentence shape it should recognize).
2. Add a small function in `lion/commands.py` and register it in `HANDLERS`.
3. Add tests in `tests/`.

Unrecognized requests are saved to `logs/unknown_commands.log`. Read it weekly to decide what to add.

## Tests

```
pip install -r requirements-dev.txt
pytest
```

## Roadmap

- [x] Text command router, tests, CI
- [x] Steam library scanner with fuzzy matching
- [ ] Speech-to-text (faster-whisper)
- [ ] Wake word (openWakeWord, then a custom "hey lion")
- [ ] Mute hotkey; no audio is ever saved
- [ ] Home automation (Home Assistant / ESP32)
