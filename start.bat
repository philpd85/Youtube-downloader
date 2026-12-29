@echo off
setlocal
title YouTube Downloader
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto update

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

echo First start: setting up. This takes a minute or two...
%PY% -m venv .venv
if errorlevel 1 goto failed

:update
echo Checking for updates...
".venv\Scripts\python.exe" -m pip install -q -U --disable-pip-version-check -r requirements.txt
".venv\Scripts\python.exe" -c "import yt_dlp, customtkinter, imageio_ffmpeg, PIL" >nul 2>&1
if errorlevel 1 goto failed
start "" ".venv\Scripts\pythonw.exe" app.py
exit /b 0

:nopython
echo.
echo Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/
echo Then double-click start.bat again.
pause
exit /b 1

:failed
echo.
echo Setup did not finish. Check your internet connection and try again.
echo If it keeps failing, delete the .venv folder next to this file first.
pause
exit /b 1
