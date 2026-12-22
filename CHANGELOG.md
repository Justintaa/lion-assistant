# Changelog

## 0.16.1
- **Weather works if you type "USA" or "UK"** for the country in the setup questions. Before, Lion couldn't find your city.

## 0.16.0
- **Setup questions.** `install.bat` now asks for your city, a gaming routine and whether to start Lion when you sign in, so you
  don't have to edit the settings file. Press Enter to skip a question. Run `main.py --setup` to change your answers later.

## 0.15.0
- **Voice volume slider.** Right-click the tray icon and choose Voice volume, or run `main.py --volume`. It changes only Lion's
  voice, works right away, and is remembered after a restart. It doesn't affect the backup Windows voice.

## 0.14.0
- **Finds your apps automatically.** "Open Discord" or "open IntelliJ" works with no setup if the app is in your Start Menu.
  Uninstallers and web links are skipped. Restart Lion after you install something new.
- **One-click setup:** double-click `install.bat`, then `start-lion.bat`.
- **"Hey Lion" is the default for new installs.** "Hey Jarvis" is still there as a setting. Existing settings aren't changed.
- The setup steps no longer need `activate`, which PowerShell blocks by default.

## 0.13.5
- "Close GitHub Desktop" is understood when the app is set up with `"github desktop" = "x-github-client://"` under `[apps]`.

## 0.13.4
- **Fewer false wake-ups while you sing or talk** (custom "hey lion" phrase). New `wake_mode` setting under `[settings]`:
  `"careful"` (the new default) ignores Vosk's early guesses and only wakes when you say the phrase on its own and pause;
  `"fast"` is the old behavior, which reacts mid-word but can mistake lyrics or conversation for the phrase.
- "set my volume to 50", "skip this song", a bare "private tab" (opens a private window in the browser in front), and
  "play X and Spotify" (a common mishearing of "on Spotify").

## 0.13.3
Fixes from the unknown-commands log.
- **Volume by an amount:** "lower my volume by 10", "raise the volume by 20 percent", "volume up by 10". "My volume" works like "the volume".
- **Private windows:** "open a private tab in Opera" (also incognito; uses the right flag for Opera, Chrome, Edge, Firefox).
- **"Open X in Spotify"** now plays X, like "play X on Spotify".
- **Whisper quirks:** "openexample.tv" (open glued to the address) works, "video that again" counts as "say that again", a
  leading "and" / "also" / "then" is ignored, and just saying "my downloads folder" opens it.

## 0.13.2
- **"Never mind" / "forget it".** After "hey lion", say "never mind", "forget it", "scratch that", "cancel that", "that's all" or
  "stop listening" and Lion answers with a short "Okay." / "Alright." / "No problem." and goes straight back to waiting for its
  name. It also cancels a waiting "Close Spotify?" question.

## 0.13.1
- **Sites Lion doesn't know now go to Google.** "Open example.tv on Opera" opens a Google search for it in Opera, and "open
  example.tv on Google" does the same in your default browser. Plain "open example.tv" (a web address) works too. Sites you
  saved always win, and only browsers get this fallback ("open reddit on vs code" still says it doesn't know that).

## 0.13.0
- **Spoken weather**: "what's the weather", "what's the weather tomorrow", "is it going to rain", "do I need an umbrella".
  Uses Open-Meteo (free, no account). Set `weather_city` (and `weather_region`) in your settings; without them Lion opens
  Google's weather instead, and it also falls back to Google if the service is down.
- **Browser control**: "next tab", "previous tab", "close tab", "new tab", "reopen the closed tab", "refresh", "go back",
  "go forward", "scroll down/up", "zoom in/out", "full screen". These are only sent when a web browser is the window in
  front, so "close tab" can never hit another program.
- **"Say that again"** / "repeat that" repeats Lion's last reply, in full.

## 0.12.0
- **Pick the app**: "open gmail on opera", "open youtube in opera", "open a new tab on opera". Only web links from your
  `[sites]` list are ever handed to a browser.
- **Folders**: "open my screenshots", "open my downloads from my files". Downloads, Documents, Desktop, Pictures, Videos,
  Music and Screenshots are found for you (OneDrive-moved ones too). Add your own under `[folders]`.
- **Latest file**: "open my latest screenshot / download / photo / video" opens the newest one (skips unfinished downloads).
- **Routines**: define steps under `[routines]`, then say "run my gaming routine" or just "gaming mode". Each step is a normal
  command, a failing step doesn't stop the others, and a routine can't start another routine.

## 0.11.1
- Questions Lion has no command for ("how big is America?", "who won the Super Bowl") and "google ..." now open a Google
  search in your browser. Only things that start like a question (how, what, who, why, when, where, is, can, ...) and
  have at least three words. Everything else is still logged to `logs/unknown_commands.log`.

## 0.11.0
- **"Play <song or artist> on Spotify" now really plays** (Spotify Premium). One-time setup: `main.py --spotify-login`
  walks you through making a free Spotify developer app and logging in. Uses Spotify's official API with PKCE login, so
  no client secret and no password are ever stored. "Play X by Y" picks that exact song. If Spotify is closed, Lion opens it.
  Without the setup, "play" still falls back to opening Spotify's search. "Search X on Spotify" always just searches.

## 0.10.1
- "Search <song or artist> on Spotify" works the same as "play <it> on Spotify"

## 0.10.0
- **Timers, alarms and reminders** by voice: "set a timer for 5 minutes", "set an alarm for 7 AM", "wake me up at 6:30",
  "remind me to call mom at 5 PM", "remind me about dinner tomorrow". Also "what timers do I have", "how much time is left",
  "cancel the timer", "cancel all timers". Lion chimes and speaks when one goes off, even while listening is muted.
  They are saved in `data/reminders.json` (private, gitignored), so a restart doesn't lose them. Anything that went off
  while Lion was closed is announced the next time it starts.
- **"Play <song> on Spotify"** opens Spotify's search for it (Spotify doesn't let other programs press play).
- **"Close <app>"** for apps in your `[apps]` list. Lion always asks "Close X?" and waits for a yes. It asks Windows to
  close the app politely, never forces it, and refuses Windows itself ("close everything" is not allowed).
- Understands "1.5 hours", "7 a.m." and stray dashes in what Whisper hears.

## 0.9.1
- Polite phrasing works: "can you check the date?", "could you please open Discord", "lock my computer please"
- "check the date/time" and "locked computer" (a common mishearing) are understood
- "Start", "launch", "run", "load", "fire up", "boot up" and "bring up" now work like "open" for apps, sites and games
  ("start VS Code", "fire up Discord")

## 0.9.0
- Custom wake phrase with no training: `wake_engine = "vosk"` and `wake_phrase = "hey lion"` (Vosk offline recognition limited to your phrase)
- `wake_word` can also point at your own trained openWakeWord model file (`.onnx`)
- Default is still "hey jarvis"; switch back any time by removing the two lines

## 0.8.1
- When it hears its name Lion now says a short phrase ("Yes?", "Yes, sir?", "What's up?", "Go ahead.") instead of beeping
- The phrases are prepared at startup so they play instantly; set your own with `wake_replies`, or `[]` for the old beep
- Falls back to the beep if speech isn't available

## 0.8.0
- Background mode: `python main.py --tray` (or double-click `start-lion-background.bat`) runs Lion with no
  console window and a system tray icon: green while listening, grey while muted
- Tray menu: mute listening, open the Lion folder, open the log, quit. Muting closes the microphone completely
- Output goes to `logs/lion.log` instead of a console
- `--install-startup` starts Lion in the background when you sign in to Windows; `--remove-startup` undoes it
- Only one copy runs at a time, and a missing or unplugged microphone is retried instead of crashing

## 0.7.2
- `python main.py --say` speaks a sample sentence with your current voice settings, for tuning the voice
  (`--say "any text"` speaks your own sentence)

## 0.7.1
- Fixed the last word of spoken replies being cut off: speech now has a little silence before and after it
- New `speech_pitch` setting makes the natural voice deeper (negative) or higher (positive)

## 0.6.0
- Natural-sounding voice with Piper, offline after a one-time voice download (about 60 MB)
- Falls back to the Windows voice automatically if the natural voice can't load or fails
- New settings: `speech_engine` and `piper_voice`

## 0.5.0
- Spoken replies in `--voice` and `--listen` modes, using the voice built into Windows (no install, works offline)
- Replies are shortened for speaking, and Lion finishes talking before it starts listening again
- `--quiet` flag, and `speak` / `speech_rate` / `speech_voice` settings
- `--voices` lists the voices installed on the PC

## 0.4.0
- Open programs on your PC: add them under `[apps]` in `config/shortcuts.toml`, then say "open VS Code"
- "Open X" now checks apps, then websites, then your installed Steam games, so "launch Minecraft" works for Steam games without saying "on Steam"
- Names match loosely: "vscode" and "vs code" are the same thing
- Anything Lion can't find for "open X" is saved to `logs/unknown_commands.log`, so you can see what to add
- New "what can you do" / "help" command lists your apps, sites and games
- Speech hints now include your app names

## 0.3.0
- Wake word mode: `python main.py --listen`. Say "hey jarvis", wait for the beep, then say a command
- Local wake word detection with openWakeWord; no audio leaves the PC
- Records until you stop talking (ends after about a second of silence, 8 seconds at most)
- Keeps listening if a command fails
- New settings: `wake_word`, `wake_threshold`, `input_device`

## 0.2.0
- Voice mode: `python main.py --voice` (push-to-talk: Enter to start, Enter to stop)
- Local speech-to-text with faster-whisper; audio stays in memory and is never saved
- Whisper is given hints (your game and site names) so it hears them correctly
- What Lion hears is shown on screen, and mishearings land in the unknown-commands log
- Optional `stt_model` setting ("base.en" or "small.en")

## 0.1.0
- Steam scanner: finds every installed game on every Steam library drive automatically
- Fuzzy game matching ("spider man", "war frame", words in any order); asks which one when several match
- `rescan games` command; scan also runs at startup
- shortcuts.toml entries still win, so nicknames like "cs2" keep working
- Optional `steam_path` setting for non-standard Steam installs

## 0.0.1 (unreleased)
- Text-only command router with tests
- Commands: open a site, open a Steam game, search a site
- Unknown commands are logged to logs/unknown_commands.log
- Personal shortcuts live in a gitignored config file
