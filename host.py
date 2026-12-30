"""The app's side of the browser extension.

The browser starts this and talks over stdin/stdout: each message is JSON with
its length in front (Chrome's "native messaging").
"""
import base64
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import updater


def _private_pipes():
    """Keep the browser's pipes to ourselves, so no other output can end up in them."""
    if sys.platform == "win32":
        import msvcrt
        msvcrt.setmode(0, os.O_BINARY)
        msvcrt.setmode(1, os.O_BINARY)
    incoming, outgoing = os.fdopen(os.dup(0), "rb"), os.fdopen(os.dup(1), "wb")
    null = os.open(os.devnull, os.O_RDWR)
    os.dup2(null, 0)
    os.dup2(null, 1)
    sys.stdout = sys.stderr
    return incoming, outgoing


def _picture(data):
    from PIL import Image, ImageOps
    try:
        img = ImageOps.fit(Image.open(io.BytesIO(data)).convert("RGB"), (320, 180))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=82)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return None


def _app_command():
    """How to start the app itself, for the folder window."""
    me = Path(sys.executable)
    if not updater.FROZEN:
        return [str(me), str(Path(__file__).with_name("app.py").resolve())]
    return [str(me.with_name("YouTube Downloader.exe") if sys.platform == "win32" else me)]


class Host:
    def __init__(self, incoming, outgoing):
        self.incoming, self.outgoing = incoming, outgoing
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.busy = False
        self.video = None
        self.saved = None

    def send(self, kind, **data):
        body = json.dumps({"type": kind, **data}).encode()
        with self.lock:
            try:
                self.outgoing.write(struct.pack("=I", len(body)) + body)
                self.outgoing.flush()
            except OSError:
                self.cancel.set()       # the browser has gone

    def read(self):
        head = self.incoming.read(4)
        if len(head) < 4:
            return None
        return json.loads(self.incoming.read(struct.unpack("=I", head)[0]))

    def work(self, job, *args):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()

        def run():
            result = None
            try:
                result = job(*args)
            except dl.DownloadCancelled:
                result = ("cancelled", {})
            except dl.AppError as e:
                result = ("error", {"message": str(e)})
            except Exception as e:
                result = ("error", {"message": f"Something went wrong: {dl.friendly(e)}"})
            self.busy = False
            self.send(result[0], **result[1])
        threading.Thread(target=run, daemon=True).start()

    def fetch(self, url):
        self.video = v = dl.fetch(dl.clean_url(url))
        return "video", {
            "title": v.title, "channel": v.channel, "duration": v.duration,
            "picture": _picture(v.thumbnail) if v.thumbnail else None,
            "choices": [{"label": c.label, "size": c.size, "height": c.height,
                         "audio": c.audio_only} for c in v.choices]}

    def download(self, index, folder):
        folder = Path(folder)
        if not folder.is_absolute():
            raise dl.AppError("Choose a folder to save to.")
        last = [None, 0.0]

        def progress(stage, fraction, speed, eta):
            now = time.monotonic()
            if stage != last[0] or now - last[1] > 0.2:
                last[:] = stage, now
                self.send("progress", stage=stage, fraction=fraction, speed=speed, eta=eta)
        self.saved = dl.download(self.video, self.video.choices[index], folder,
                                 progress, self.cancel.is_set)
        return "saved", {"name": self.saved.name}

    def pick_folder(self, current):
        fd, answer = tempfile.mkstemp()
        os.close(fd)
        try:
            subprocess.run(_app_command() + ["--pick-folder", answer, current],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            chosen = Path(answer).read_text("utf-8")
        finally:
            os.unlink(answer)
        return "folder", {"path": chosen or current}

    def handle(self, m):
        cmd = m.get("cmd")
        if cmd == "hello":
            self.send("hello", folder=str(Path.home() / "Downloads"),
                      engine=dl.yt_dlp.version.__version__)
        elif cmd == "fetch":
            self.work(self.fetch, str(m["url"]))
        elif cmd == "download" and self.video:
            self.work(self.download, int(m["choice"]), str(m["folder"]))
        elif cmd == "pick_folder":
            self.work(self.pick_folder, str(m["folder"]))
        elif cmd == "cancel":
            self.cancel.set()
        elif cmd == "open_folder" and self.saved:
            dl.open_folder(self.saved.parent)

    def run(self):
        while (message := self.read()) is not None:
            self.handle(message)
        self.cancel.set()


def _update():
    try:
        updater.fetch_update()
    except Exception:
        pass                # try again next time


def main():
    global dl
    pipes = _private_pipes()
    updater.activate()      # must come before yt-dlp is loaded
    import downloader as dl
    threading.Thread(target=_update, daemon=True).start()
    Host(*pipes).run()
    return 0
