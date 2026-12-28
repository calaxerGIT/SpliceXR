@echo off
rem Double-click to compare two ways of taking pictures of a window. It never touches the running Splice XR.
cd /d "%~dp0"
echo Splice XR capture test
echo.
echo It compares today's way of taking pictures with a faster one, on a moving test
echo window of its own. It looks at nothing else on this PC.
echo.
if exist env\ready.txt goto run
echo The first time it downloads 52 MB from pypi.org into the "env" folder here:
echo   windows-capture 2.0.1, NumPy 2.2.6 and OpenCV 4.12.0.88
echo Splice XR itself does not get them. To undo it, delete this folder.
echo.
echo Press a key to go on, or close this window to stop.
pause >nul
set "PY="
if exist ..\senders\.venv\Scripts\python.exe set "PY=..\senders\.venv\Scripts\python.exe"
if not defined PY set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
"%PY%" -m venv env
if errorlevel 1 goto failed
env\Scripts\python.exe -m pip install --disable-pip-version-check --only-binary=:all: --no-deps --require-hashes -r capture-requirements.txt
if errorlevel 1 goto failed
echo ok> env\ready.txt
:run
echo.
echo Two tests of about 15 seconds. Leave the moving window open and do not minimize it.
env\Scripts\python.exe capture_bench.py 960x540 capture-test.txt
if errorlevel 1 goto failed
env\Scripts\python.exe capture_bench.py 1600x900 capture-test.txt
if errorlevel 1 goto failed
echo.
echo Done. The numbers are in capture-test.txt. Tell Claude it has finished.
if not defined CI pause
exit /b 0
:failed
echo.
echo It did not finish. The message above says why.
if not defined CI pause
exit /b 1
