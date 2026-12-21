# Changelog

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
