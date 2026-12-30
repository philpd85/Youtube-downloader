"""Tells Chrome and related browsers where this app is, so the extension can use it."""
import json
import os
import shlex
import sys
from pathlib import Path

import updater

HOST = "local.youtube_downloader"
EXTENSION = "kkenjofciljccakldogilpalhdlnpagi"      # fixed by "key" in extension/manifest.json
WINDOWS_HOST = "YouTube Downloader Helper.exe"
WINDOWS_KEYS = [r"Google\Chrome", r"Microsoft\Edge", r"BraveSoftware\Brave-Browser",
                "Vivaldi", "Chromium"]
MAC_DIRS = ["Google/Chrome", "Microsoft Edge", "BraveSoftware/Brave-Browser",
            "Vivaldi", "Chromium"]
LINUX_DIRS = ["google-chrome", "microsoft-edge", "BraveSoftware/Brave-Browser",
              "vivaldi", "chromium"]


def _write(path, text):
    if not path.exists() or path.read_text("utf-8") != text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _program(folder):
    """The file the browser starts. Outside the packaged app it is a small script."""
    me = Path(sys.executable)
    if updater.FROZEN:
        return me.with_name(WINDOWS_HOST) if sys.platform == "win32" else me
    script = Path(__file__).with_name("app.py").resolve()
    if sys.platform == "win32":
        launcher = folder / "helper.bat"
        _write(launcher, f'@echo off\n"{me.with_name("python.exe")}" "{script}" %*\n')
    else:
        launcher = folder / "helper.sh"
        _write(launcher, f'#!/bin/sh\nexec {shlex.quote(str(me))} {shlex.quote(str(script))} "$@"\n')
        launcher.chmod(0o755)
    return launcher


def register():
    folder = updater.data_folder() / "browser"
    program = _program(folder)
    if "/AppTranslocation/" in str(program) or str(program).startswith("/Volumes/"):
        return None         # a Mac app not moved to Applications yet has no lasting path
    text = json.dumps({
        "name": HOST, "description": "YouTube Downloader", "path": str(program),
        "type": "stdio", "allowed_origins": [f"chrome-extension://{EXTENSION}/"]}, indent=2)
    if sys.platform == "win32":
        import winreg
        manifest = folder / (HOST + ".json")
        _write(manifest, text)
        for browser in WINDOWS_KEYS:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                                  rf"Software\{browser}\NativeMessagingHosts\{HOST}") as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest))
        return program
    if sys.platform == "darwin":
        base, dirs = Path.home() / "Library/Application Support", MAC_DIRS
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        dirs = LINUX_DIRS
    for browser in dirs:
        if (base / browser).is_dir():
            _write(base / browser / "NativeMessagingHosts" / (HOST + ".json"), text)
    return program
