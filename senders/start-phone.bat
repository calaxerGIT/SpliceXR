@echo off
rem Double-click to share this PC's screens with your own phone. View only.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. Get it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Setup failed. The message above says why.
  pause
  exit /b 1
)
.venv\Scripts\python.exe phone.py %*
pause
