@echo off
rem Opens a window on this PC that mirrors your phone. Share that window in Discord.
cd /d "%~dp0"
.venv\Scripts\python.exe -m splicesend.friends
if errorlevel 1 start "" "http://127.0.0.1:8768/"
