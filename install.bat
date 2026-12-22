@echo off
rem Sets up Lion on a new PC. Double-click it once, then use start-lion.bat.
cd /d "%~dp0"
title Installing Lion

echo [1/5] Checking Python...
python -c "import sys; sys.exit(sys.version_info[:2] not in [(3, 13), (3, 14)])" 2>nul
if errorlevel 1 goto nopython

echo [2/5] Making Lion's own Python folder...
python -m venv .venv
if errorlevel 1 goto failed

echo [3/5] Installing Lion's libraries. This can take a few minutes...
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo [4/5] Making your settings file...
if not exist config\shortcuts.toml (
    copy config\shortcuts.example.toml config\shortcuts.toml
)
if errorlevel 1 goto failed

echo [5/5] Setup questions...
.venv\Scripts\python main.py --setup
if errorlevel 1 goto failed

echo.
echo Lion is ready! Double-click start-lion.bat, wait for it to load, then say "hey Lion".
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
