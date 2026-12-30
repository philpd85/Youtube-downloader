"""Keeps yt-dlp current inside the standalone app.

YouTube changes often, so a bundled yt-dlp stops working after a while. The app
fetches newer releases from PyPI into the user's data folder and uses them from
the next start. If a release turns out not to load, the bundled copy is used.
"""
import hashlib
import importlib
import importlib.metadata
import io
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
NAME = "YouTube Downloader"


def data_folder():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / NAME


def _root():
    return data_folder() / "engine"


def _key(version):
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _forget():
    for name in [m for m in sys.modules if m.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")]:
        del sys.modules[name]


def activate():
    """Use the newest downloaded engine. Must run before yt_dlp is imported."""
    if not FROZEN or not _root().is_dir():
        return
    bundled = _key(importlib.metadata.version("yt-dlp"))
    found = sorted((p for p in _root().iterdir() if re.fullmatch(r"[\d.]+", p.name)),
                   key=lambda p: _key(p.name), reverse=True)
    active = False
    for folder in found:
        if _key(folder.name) <= bundled or folder in found[2:]:
            shutil.rmtree(folder, ignore_errors=True)
            continue
        if active:
            continue        # the window or the browser helper may still be using it
        sys.path.insert(0, str(folder))
        importlib.invalidate_caches()
        try:
            importlib.import_module("yt_dlp")
            importlib.import_module("yt_dlp_ejs")
            active = True
        except Exception:
            sys.path.remove(str(folder))
            _forget()
            shutil.rmtree(folder, ignore_errors=True)


def _get(url):
    import certifi
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(certifi.where())
    with urllib.request.urlopen(url, timeout=30, context=ctx) as r:
        return r.read()


def _unpack_wheel(meta, target):
    wheel = next(u for u in meta["urls"] if u["filename"].endswith("-none-any.whl"))
    data = _get(wheel["url"])
    if hashlib.sha256(data).hexdigest() != wheel["digests"]["sha256"]:
        raise ValueError("The update did not download correctly")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(target)


def fetch_update():
    """Download a newer engine if there is one. Returns its version or None."""
    if not FROZEN:
        return None         # start.bat updates that setup
    import yt_dlp.version
    meta = json.loads(_get("https://pypi.org/pypi/yt-dlp/json"))
    version = meta["info"]["version"]
    if _key(version) <= _key(yt_dlp.version.__version__) or (_root() / version).exists():
        return None
    # yt-dlp works only with the exact yt-dlp-ejs release it asks for
    ejs = next(m.group(1) for r in meta["info"]["requires_dist"]
               if (m := re.match(r"yt-dlp-ejs==([\d.]+)", r)))
    _root().mkdir(parents=True, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="incoming-", dir=_root())
    try:
        _unpack_wheel(meta, tmp)
        _unpack_wheel(json.loads(_get(f"https://pypi.org/pypi/yt-dlp-ejs/{ejs}/json")), tmp)
        os.replace(tmp, _root() / version)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return version
