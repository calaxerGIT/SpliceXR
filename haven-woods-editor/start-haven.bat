@echo off
cd /d %~dp0
start "Haven Woods daemon" cmd /c "node daemon\server.mjs"
start "Haven Woods UI" cmd /c "node designer-ui\server.mjs"
timeout /t 1 /nobreak >nul
start "Haven Woods Pipeline Editor" msedge --app=http://127.0.0.1:5173
