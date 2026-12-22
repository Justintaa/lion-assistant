# Lion

[![CI](https://github.com/Justintaa/lion-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/Justintaa/lion-assistant/actions/workflows/ci.yml)

Lion is a voice assistant for my Windows PC. I say "hey Lion", it answers, and then it does what I ask: opens a game, plays a song, sets a timer, or checks the weather. Speech recognition runs on my own computer, and audio is never saved.

When I ask for something it can't do, it logs the request so I know what to teach it next.

Built with Claude as an AI coding assistant.

## Demo

![Lion demo: opening Discord and Steam, setting a timer, playing music, opening YouTube in Opera, then running the tests](docs/demo.gif)

*About a minute of real use: Discord and Steam by voice, a timer, Spotify, YouTube in Opera, Windows Terminal, and the full test suite passing at the end.*

**[Watch the full video on YouTube](https://youtu.be/lXN2KcgnMgY)**

## What it can do

| Area | Examples |
| --- | --- |
| **Open things** | "open Warframe on Steam", "open VS Code", "open my latest screenshot" |
| **Search** | "pull up hand warmers on Amazon", "how big is America?" (opens Google) |
| **Music** | "play Bruno Mars on Spotify", "next song", "set volume to 40" |
| **Timers** | "set a timer for 5 minutes", "remind me to call mom at 5 PM" |
| **Weather** | "what's the weather", "is it going to rain" |
| **Browser** | "next tab", "close tab", "scroll down", "refresh" |
| **PC controls** | "take a screenshot", "lock the computer", "show desktop" |
| **Routines** | "run my gaming routine" does a list of steps in order |

## How it works

```text
microphone
  -> wake word          Vosk ("hey Lion") or openWakeWord ("hey Jarvis")
  -> record             stops when you stop talking
  -> speech to text     faster-whisper, running locally
  -> router             matches the sentence to a command
  -> handler            a small function that does the action
  -> spoken reply       Piper, with the built-in Windows voice as a backup
```

A few design choices:

* **The router only does text matching.** It opens nothing itself, so it can be tested without a microphone.
* **Speech never runs arbitrary programs.** It can only pick from the apps in your Start Menu, your installed Steam games, and the apps, sites and folders in your config. Uninstallers are left out.
* **Closing an app needs a yes.** Lion asks first, treats silence as no, and never forces an app to close.
* **There are no shutdown, restart or delete commands,** so a misheard sentence can't trigger one.

## Getting started

You need Windows and [Python 3.13 or 3.14](https://www.python.org/downloads/). If the Python installer shows an **Add python.exe to PATH** box, check it.

1. Click the green **Code** button on this page, choose **Download ZIP**, and unzip it.
2. Double-click `install.bat`. It asks a few quick questions at the end, and you can press Enter to skip any of them.
3. Double-click `start-lion.bat`.

> **Seeing "Windows protected your PC"?** Windows shows this for files downloaded from the internet that it doesn't recognize. Click **More info**, then **Run anyway**. Both `.bat` files are short, so you can open them in Notepad first to see exactly what they do.

Say **"hey Lion"**, pause, wait for Lion to answer, then give a command. The first run downloads the speech and voice models, so it takes longer.

Lion's libraries live in `.venv`, so wherever this page says `python`, type `.venv\Scripts\python` instead.

<details>
<summary><b>Prefer to type the commands yourself?</b></summary>

```
git clone https://github.com/Justintaa/lion-assistant.git
cd lion-assistant
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy config\shortcuts.example.toml config\shortcuts.toml
.venv\Scripts\python main.py --listen
```

</details>

To try Lion without a microphone, run `python main.py` and type your commands. Text mode works on Python 3.11 or newer and doesn't need `requirements.txt`.

## Ways to run it

| Command | What it does |
| --- | --- |
| `python main.py` | Text mode: type commands |
| `python main.py --voice` | Push-to-talk: press Enter, speak, press Enter again |
| `python main.py --listen` | Waits for the wake word |
| `python main.py --tray` | Runs in the background with a tray icon |
| `python main.py --install-startup` | Starts Lion when you sign in (`--remove-startup` undoes it) |
| `python main.py --spotify-login` | Connects Spotify, one time |
| `python main.py --voices` | Lists the Windows voices on your PC |
| `python main.py --say "hello"` | Tests your voice settings |
| `python main.py --setup` | Asks a few questions to set up weather, a gaming routine and auto-start |
| `python main.py --volume` | Opens a slider for how loud Lion talks |

Add `--quiet` to turn off spoken replies. In tray mode, the icon is green while listening and grey while muted. Click it to mute, which closes the microphone. Right-click it and choose **Voice volume** to make Lion louder or quieter without changing the rest of your PC.

## Make it yours

Your settings live in `config/shortcuts.toml`, which Git ignores. The [example file](config/shortcuts.example.toml) explains every option. You can add your own:

* Websites, folders and search pages
* Apps, if they aren't in your Start Menu or you want a nickname (the rest are found automatically)
* Nicknames for Steam games (installed games are found automatically)
* Routines, such as `gaming = ["open steam", "open discord"]`

Lion wakes to "hey Lion". To use "hey Jarvis" instead, change these under `[settings]`:

```toml
wake_engine = "openwakeword"
wake_word = "hey_jarvis"
```

<details>
<summary><b>Common settings</b></summary>

All of these go under `[settings]`.

| Setting | What it does |
| --- | --- |
| `wake_phrase` | What wakes Lion (default `hey lion`), with `wake_engine = "vosk"` |
| `wake_word` | Built-in wake word, with `wake_engine = "openwakeword"`: `hey_jarvis`, `alexa`, `hey_mycroft` or `hey_rhasspy` |
| `wake_threshold` | Lower wakes more easily, higher means fewer false alarms (default `0.5`) |
| `wake_mode` | For Vosk: `careful` (default) has fewer false wake-ups, `fast` reacts sooner |
| `wake_replies` | What Lion says when it hears its name; `[]` gives a beep |
| `stt_model` | `base.en` is faster, `small.en` is more accurate |
| `input_device` | Which microphone to use |
| `speech_engine` | `piper` (natural voice) or `windows` |
| `piper_voice` | Which Piper voice to use |
| `speech_rate`, `speech_pitch` | Speed and pitch of the voice |
| `weather_city`, `weather_region` | Needed for spoken weather; without a city, Lion opens Google |
| `steam_path` | Only needed if Lion can't find Steam |

</details>

<details>
<summary><b>More voice commands</b></summary>

| Say | Does |
| --- | --- |
| "volume up", "lower my volume by 10", "mute" | Changes the volume |
| "pause", "next song", "previous song" | Controls whatever is playing |
| "what time is it", "what's the date" | Answers out loud |
| "wake me up at 6:30" | Sets an alarm |
| "what timers do I have", "cancel all timers" | Manages timers |
| "open gmail on opera" | Opens a saved site in a specific browser |
| "open a private tab in opera" | Opens a private window |
| "new tab", "reopen the closed tab", "zoom in", "full screen" | Controls the browser in front |
| "open my downloads", "open my latest download" | Opens a folder or its newest file |
| "close Spotify" | Asks first, then closes the app |
| "rescan games" | Finds newly installed Steam games |
| "say that again" | Repeats the last reply |
| "never mind" | Cancels and goes back to waiting |
| "what can you do" | Lists what Lion knows |

</details>

<details>
<summary><b>Spotify setup</b></summary>

Playing a song by name needs Spotify Premium and a free Spotify developer app. Run `python main.py --spotify-login` and follow the steps it prints. Without the setup, Lion opens Spotify's search page instead.

Lion uses Spotify's official login, so it never sees your password. The login token stays in `data/spotify.json`, which Git ignores.

</details>

## Privacy

* **Audio is never saved.** Lion checks for the wake word in tiny pieces and drops them. Your command is held in memory until it's transcribed, then discarded.
* **Some text is saved on your PC.** Requests Lion doesn't understand go in `logs/unknown_commands.log`, and tray mode writes its output, including the text of what it heard, to `logs/lion.log`. Reminders are kept in `data/`. Git ignores both folders.
* **Some features go online.** Speech is processed locally, but web searches, weather, Spotify and first-time model downloads use the internet.

## Tests

```
pip install -r requirements-dev.txt
pytest
```

The suite has 611 tests. They use stand-ins for the microphone, speech models, Spotify and Windows controls, so they run without any of them. GitHub Actions runs the suite on every push to `main` and on every pull request.

## Adding a command

1. Add a pattern to `PATTERNS` in `lion/router.py` for the sentence it should recognize.
2. Add a small function in `lion/commands.py` and register it in `HANDLERS`.
3. Add tests in `tests/`.

## Roadmap

- [x] Text commands, tests and CI
- [x] Steam game detection with partial names
- [x] Push-to-talk speech-to-text
- [x] "Hey Jarvis" wake word
- [x] Custom "hey Lion" wake phrase
- [x] Spoken replies
- [x] Background mode with a tray icon
- [x] Timers, alarms and reminders
- [x] Spotify playback and spoken weather
- [x] Closing apps with confirmation
- [ ] Keyboard shortcut to mute
- [ ] Home automation (Home Assistant or ESP32)

See the [changelog](CHANGELOG.md) for the full history.
