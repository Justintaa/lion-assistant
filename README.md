# Lion

A small voice assistant for my PC that opens the things I ask for ("open Warframe on Steam",
"pull up hand warmers on Amazon"). It starts simple and grows: whenever I ask for something
it can't do, it writes the request to a log, and I teach it that command next.

**Status:** text mode, push-to-talk, and always-listening wake word mode, with automatic Steam game detection.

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

## Voice mode

```
pip install -r requirements.txt
python main.py --voice
```

Press Enter, say a command ("open Warframe on Steam"), press Enter again, and Lion does it.
Speech recognition runs locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper).
The first run downloads the speech model (about 150 MB). Nothing is recorded until you press
Enter, audio lives in memory only, and it is thrown away after it is transcribed.

Use Python 3.13 or 3.14. If Lion mishears you, set `stt_model = "small.en"` under `[settings]`
in `config/shortcuts.toml`. Anything it hears but can't do is saved to `logs/unknown_commands.log`.

## Running in the background

```
python main.py --tray
```

or double-click `start-lion-background.bat`. Lion runs with no console window and puts an icon in the system
tray (the arrow near the clock): **green** while listening, **grey** while muted. Click the icon to mute or
unmute; right-click for the menu (mute, open the Lion folder, open the log, quit). Muting closes the microphone
completely. Output goes to `logs/lion.log`.

To start Lion automatically when you sign in to Windows:

```
python main.py --install-startup
```

and `python main.py --remove-startup` to undo it. Only one copy runs at a time.

## Controlling the PC

| Say | Does |
|---|---|
| "volume up" / "volume down" | changes volume by 10% |
| "set volume to 40" | sets the volume |
| "mute" | toggles mute |
| "pause" / "play" / "next song" / "previous song" | media keys (Spotify, YouTube, and so on) |
| "lock the computer" | locks the screen |
| "take a screenshot" | saves a PNG to Pictures\\Screenshots |
| "show desktop" | minimizes everything |
| "what time is it" / "what's the date" | answers out loud |

These are deliberately harmless: nothing that shuts down, closes programs, or deletes files, so a
misheard command can't do real damage.

## Spoken replies

In voice and wake word modes Lion answers out loud with the voice built into Windows (nothing to install,
works offline). Use `--quiet` to turn it off, or set `speak = false`, `speech_rate` and `speech_voice` under `[settings]`.
Run `python main.py --voices` to see which Windows voices your PC has.

Lion answers its name with a short phrase; set your own list with `wake_replies`, or `wake_replies = []` for a beep.

Tune the voice without starting Lion: `python main.py --say` speaks a sample sentence with your current settings
(`--say "any text"` for your own). Change `piper_voice`, `speech_pitch` and `speech_rate`, then run it again.

By default Lion uses a more natural voice from [Piper](https://github.com/rhasspy/piper). The first run downloads it
(about 60 MB, into the gitignored `voices` folder); after that it works offline. Pick another with `piper_voice`,
or set `speech_engine = "windows"`. If the natural voice fails for any reason, Lion falls back to the Windows one.
Replies are shortened for speaking, and Lion finishes talking before it listens again, so it never hears itself.

## Opening programs

Add programs under `[apps]` in `config/shortcuts.toml` (your private file), then say "open VS Code" or
"launch Discord". "Open X" checks your apps first, then websites, then installed Steam games. Anything
it can't find is written to `logs/unknown_commands.log` so you know what to teach it next.
Say "what can you do" to hear what it knows.

Apps only ever start from paths you wrote in your own config; speech just picks a name from that list.

## Wake word mode

```
python main.py --listen
```

Say **"hey Jarvis"**, wait for Lion to answer ("Yes?", "Go ahead."), then say a command. Lion records until you stop talking,
does it, and goes back to listening. Press Ctrl+C to quit.

The wake word model runs locally ([openWakeWord](https://github.com/dscripka/openWakeWord)).
Audio is only looked at in tiny pieces and dropped, except for the few seconds after the wake word,
which are kept in memory for transcription and then discarded. Nothing is ever saved to disk.

Settings (under `[settings]` in `config/shortcuts.toml`): `wake_word` (`hey_jarvis`, `alexa`,
`hey_mycroft`, `hey_rhasspy`), `wake_threshold` (lower wakes more easily), and `input_device`
(which microphone to use). A custom "hey Lion" would need its own trained model; that's on the roadmap.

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
- [x] Push-to-talk speech-to-text (faster-whisper)
- [x] Wake word mode (openWakeWord, "hey jarvis")
- [ ] Custom "hey lion" wake word
- [ ] Mute hotkey (audio is already never saved)
- [ ] Home automation (Home Assistant / ESP32)
