@echo off
cd /d "%~dp0"
title Lion
".venv\Scripts\python.exe" main.py --listen
echo.
echo Lion stopped. Press any key to close.
pause >nul
