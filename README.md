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

Nothing here shuts down, restarts or deletes anything, so a misheard command can't do real damage.

## Timers, alarms and reminders

| Say | Does |
|---|---|
| "set a timer for 5 minutes" / "5 minute timer" | counts down, then chimes and speaks |
| "set an alarm for 7 AM" / "wake me up at 6:30" | goes off at that time (tomorrow if it already passed) |
| "remind me to call mom at 5 PM" | speaks "Reminder: call your mom." |
| "remind me about dinner tomorrow" | tomorrow with no time means 9 AM |
| "what timers do I have" / "how much time is left" | tells you |
| "cancel the timer" / "cancel all timers" | cancels the next one, or every one |

Say the whole thing in one go (what and when). Lion repeats the time it picked, so you can check it.
Everything is saved in `data/reminders.json` (private, never committed). If Lion was closed when something
went off, it tells you the next time it starts. Alerts still sound while listening is muted.

## Browser, weather and repeating

| Say | Does |
|---|---|
| "next tab" / "previous tab" / "close tab" / "new tab" / "reopen the closed tab" | tab control |
| "refresh" / "go back" / "go forward" / "scroll down" / "scroll up" / "zoom in" / "full screen" | page control |
| "what's the weather" / "weather tomorrow" / "is it going to rain" | answered out loud |
| "lower my volume by 10" / "raise the volume by 20" | changes the volume by that many percent |
| "open a private tab in opera" | opens a private window (Opera, Chrome, Edge, Firefox) |
| "say that again" / "repeat that" | repeats the last reply |
| "never mind" / "forget it" / "that's all" | Lion says "Okay." and goes back to waiting for its name |

Browser keys are only sent when a browser (Chrome, Opera, Edge, Firefox, Brave, Vivaldi) is the window in front.
For spoken weather, set `weather_city` (and `weather_region`) under `[settings]`; it uses Open-Meteo, which is free
and needs no account. Without a city, Lion opens Google's weather instead.

## Opening things your way

| Say | Does |
|---|---|
| "open gmail on opera" | opens that site in a specific app (it must be in `[sites]` and `[apps]`) |
| "open a new tab on opera" | opens a new window in that browser |
| "open example.tv on opera" / "on google" | a site you haven't saved: opens a Google search for it instead |
| "open my screenshots" / "open my downloads from my files" | opens the folder |
| "open my latest screenshot" / "latest download" / "last video" | opens the newest file in that folder |
| "run my gaming routine" / "gaming mode" | does a list of steps you chose, in order |

Downloads, Documents, Desktop, Pictures, Videos, Music and Screenshots are found automatically. Add your own
folders under `[folders]` and your own routines under `[routines]` in `config/shortcuts.toml`; see the example file.

## Questions

Ask Lion a question it has no command for ("how big is America?", "who won the Super Bowl?") or say
"google <thing>" and it opens the Google results in your browser. It doesn't answer out loud; it just does the
typing for you. Real commands always win, so "what time is it" is still answered directly. To use a different
search engine, change the `google` line under `[search]` in your shortcuts file.

## Spotify and closing apps

- "search Bruno Mars on Spotify" opens Spotify's search page.
- "play Bruno Mars on Spotify" starts playing it. This needs a one-time setup (Spotify Premium plus a free
  developer app): run `.\.venv\Scripts\python main.py --spotify-login` and follow the steps it prints. Lion uses
  Spotify's official API with PKCE login, so it never stores your password or a client secret; the login token
  lives in `data/spotify.json`, which is never committed. "Play thriller by michael jackson" picks that exact song.
  Until it's set up, "play" just opens the search page instead.
- "close Spotify" works for apps in your `[apps]` list. Lion asks "Close Spotify?" and does nothing unless you say
  yes (silence counts as no). It asks Windows to close the app politely and never forces it. Windows itself is
  protected, and "close everything" is refused.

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

**Choosing your own wake phrase.** Set `wake_engine = "vosk"` and `wake_phrase = "hey lion"` under `[settings]`.
Vosk is a small offline speech recognizer limited to your phrase, so there is nothing to train; the first run downloads
a 40 MB model. It is a little less precise than a model trained for one phrase, so use two clear words and adjust
if it misfires. `wake_mode = "careful"` (the default) only wakes when the phrase stands alone, so singing or music with
similar sounds rarely triggers it; set `wake_mode = "fast"` if it ever feels slow to react. If you train an [openWakeWord](https://github.com/dscripka/openWakeWord) model, point `wake_word` at the `.onnx` file.

Settings (under `[settings]` in `config/shortcuts.toml`): `wake_word` (`hey_jarvis`, `alexa`,
`hey_mycroft`, `hey_rhasspy`), `wake_threshold` (lower wakes more easily), and `input_device`
(which microphone to use). 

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
- [x] Custom "hey lion" wake phrase (Vosk)
- [x] Timers, alarms and reminders
- [x] Safe "close app" with confirmation
- [ ] Mute hotkey (audio is already never saved)
- [ ] Home automation (Home Assistant / ESP32)
