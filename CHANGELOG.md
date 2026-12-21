# Changelog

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
