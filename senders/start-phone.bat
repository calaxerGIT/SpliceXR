@echo off
rem Double-click to share this PC's screens with your own phone. View only.
cd /d "%~dp0"
set "PY=py -3"
where py >nul 2>nul
if errorlevel 1 set "PY="
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY (
  echo Python is not installed. Get it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Setup failed. The message above says why.
  pause
  exit /b 1
)
rem Replace a Splice XR that is still running, and the phone link it opened. Nothing else matches.
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'python.exe' -and $_.CommandLine -match 'python\.exe.{0,3}phone\.py') -or ($_.Name -eq 'tailscale.exe' -and $_.CommandLine -match 'serve (8767|--https=8447 8769)$') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
.venv\Scripts\python.exe get_hands.py
.venv\Scripts\python.exe phone.py %*
pause
