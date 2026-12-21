@echo off
cd /d "%~dp0"
rem Starts Lion in the background with no console window. Look for its icon in the system tray.
start "" ".venv\Scripts\pythonw.exe" main.py --tray
