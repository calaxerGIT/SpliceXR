@echo off
rem Installs Python 3.13 and Tailscale from Microsoft's winget catalog. Nothing else.
where winget >nul 2>nul
if errorlevel 1 (
  echo winget is not available. Install Python from python.org and Tailscale from tailscale.com/download.
  pause
  exit /b 1
)
echo Installing Python 3.13...
winget install --id Python.Python.3.13 --exact --source winget --scope user
echo.
echo Installing Tailscale. Windows will ask for permission...
winget install --id Tailscale.Tailscale --exact --source winget
echo.
echo Next: sign in to Tailscale, then run Start Splice XR.
pause
