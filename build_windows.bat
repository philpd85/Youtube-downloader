@echo off
setlocal
title Build YouTube Downloader
cd /d "%~dp0"
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

echo Building the app. This takes a few minutes...
if not exist ".venv-build\Scripts\python.exe" %PY% -m venv .venv-build
if errorlevel 1 goto failed
".venv-build\Scripts\python.exe" -m pip install -q -U --disable-pip-version-check -r requirements.txt pyinstaller
if errorlevel 1 goto failed
".venv-build\Scripts\python.exe" build.py
if errorlevel 1 goto failed
start "" release
pause
exit /b 0

:nopython
echo Python 3.10 or newer is needed to build. Get it from https://www.python.org/downloads/
pause
exit /b 1

:failed
echo.
echo The build did not finish. The message above says why.
pause
exit /b 1
