@echo off
rem Sets up Lion on a new PC. Double-click it once, then use start-lion.bat.
cd /d "%~dp0"
title Installing Lion

echo [1/4] Checking Python...
python -c "import sys; sys.exit(sys.version_info[:2] not in [(3, 13), (3, 14)])" 2>nul
if errorlevel 1 goto nopython

echo [2/4] Making Lion's own Python folder...
rem TODO 1: make the .venv folder (the command is in the README)
if errorlevel 1 goto failed

echo [3/4] Installing Lion's libraries. This can take a few minutes...
rem TODO 2: install requirements.txt using the .venv Python (also in the README)
if errorlevel 1 goto failed

echo [4/4] Making your settings file...
rem TODO 3: copy the example settings, but ONLY if config\shortcuts.toml doesn't exist yet
rem         hint: if not exist FILE copy FROM TO
if errorlevel 1 goto failed

echo.
echo Lion is ready! Double-click start-lion.bat, wait for it to load, then say "hey Jarvis".
pause
exit /b 0

:nopython
echo.
echo Lion needs Python 3.13 or 3.14, and this PC doesn't have it, or can't find it.
echo Get it from https://www.python.org/downloads/ and then run this file again.
pause
exit /b 1

:failed
echo.
echo Something went wrong. The message above says what. Fix it, then run this file again.
pause
exit /b 1
