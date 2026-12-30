"""YouTube Downloader: desktop window."""
import sys

if len(sys.argv) > 1 and sys.argv[1].startswith("chrome-extension://"):
    import host             # started by the browser extension: no window
    sys.exit(host.main())

import io
import json
import os
import queue
import subprocess
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image, ImageOps

import register
import updater

updater.activate()          # must come before yt-dlp is loaded
import downloader as dl  # noqa: E402

BG = ("#F4F5F2", "#15181A")
CARD = ("#FFFFFF", "#1F2427")
LINE = ("#D9DDD6", "#31383C")
TEXT = ("#15181A", "#EEF1EC")
SELECTED = ("#FFFFFF", "#5A6864")
MUTED = ("#5C6663", "#98A3A0")
ACCENT = ("#0B7A5C", "#2FBF94")
ACCENT_HOVER = ("#086249", "#4FD0A9")
ON_ACCENT = ("#FFFFFF", "#0C1B16")
ERROR = ("#B3261E", "#FF9A8F")
THUMB = (208, 117)


def human_size(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{max(n / 1e6, 0.1):.1f} MB"


def human_time(s):
    s = int(s)
    h, m = divmod(s // 60, 60)
    return f"{h}:{m:02}:{s % 60:02}" if h else f"{m}:{s % 60:02}"


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        self.title("YouTube Downloader")
        self.geometry("680x550")
        self.minsize(600, 550)
        if sys.platform == "win32":
            icon = Path(__file__).with_name("icon.ico")
            if icon.exists():
                self.iconbitmap(str(icon))
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.busy = None            # None, "fetch" or "download"
        self.video = None
        self.saved = None
        self.folder = Path.home() / "Downloads"

        font = "Segoe UI" if sys.platform == "win32" else None
        self.f_big = ctk.CTkFont(font, 16, "bold")
        self.f = ctk.CTkFont(font, 14)
        self.f_small = ctk.CTkFont(font, 12)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_link_row()
        self._build_card()
        self._build_footer()
        self._set_controls()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(80, self._drain)
        self.entry.focus()
        threading.Thread(target=self._check_update, daemon=True).start()

    def _check_update(self):
        try:
            if updater.fetch_update():
                self.events.put(("updated", None))
        except Exception:
            pass            # offline, or PyPI is down: try again next start

    def _on_updated(self, _):
        if self.busy is None and not self.status.cget("text"):
            self.say("An update is ready. Restart the app to use it.")

    # ---------- layout ----------
    def _button(self, parent, text, command, primary=False, **kw):
        style = (dict(fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=ON_ACCENT)
                 if primary else
                 dict(fg_color="transparent", hover_color=LINE, text_color=TEXT,
                      border_width=1, border_color=LINE))
        return ctk.CTkButton(parent, text=text, command=command, height=40,
                             corner_radius=8, font=self.f, **{**style, **kw})

    def _build_link_row(self):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 14))
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(row, text="Video link", font=self.f, text_color=TEXT).grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        self.entry = ctk.CTkEntry(row, height=40, corner_radius=8, font=self.f,
                                  fg_color=CARD, border_color=LINE, border_width=1,
                                  text_color=TEXT)
        self.entry.grid(row=1, column=0, sticky="ew")
        self.entry.bind("<Return>", lambda _e: self.find())
        self.paste_btn = self._button(row, "Paste", self.paste, width=76)
        self.paste_btn.grid(row=1, column=1, padx=8)
        self.find_btn = self._button(row, "Find video", self.find, True, width=110)
        self.find_btn.grid(row=1, column=2)

    def _build_card(self):
        self.card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12,
                                 border_width=1, border_color=LINE)
        self.card.grid(row=1, column=0, sticky="nsew", padx=24)
        self.card.grid_columnconfigure(1, weight=1)
        self.card.grid_rowconfigure(4, weight=1)
        self.hint = ctk.CTkLabel(self.card, font=self.f, text_color=MUTED,
                                 text="Paste a YouTube link and choose Find video.")
        self.hint.place(relx=.5, rely=.5, anchor="center")

        self.thumb = ctk.CTkLabel(self.card, text="", width=THUMB[0], height=THUMB[1])
        self.title_lbl = ctk.CTkLabel(self.card, font=self.f_big, text_color=TEXT,
                                      justify="left", anchor="nw", wraplength=370)
        self.meta = ctk.CTkLabel(self.card, font=self.f_small, text_color=MUTED, anchor="w")
        self.kind_lbl = ctk.CTkLabel(self.card, text="Save as", font=self.f, text_color=TEXT)
        self.kind = ctk.CTkSegmentedButton(
            self.card, values=["Video", "Audio only"], height=40, corner_radius=8,
            font=self.f, command=lambda _v: self._show_choices(), fg_color=LINE,
            unselected_color=LINE, unselected_hover_color=BG, text_color=TEXT,
            selected_color=SELECTED, selected_hover_color=SELECTED, dynamic_resizing=False)
        self.kind.set("Video")
        self.quality_lbl = ctk.CTkLabel(self.card, text="Quality", font=self.f, text_color=TEXT)
        self.quality = ctk.CTkOptionMenu(
            self.card, height=40, corner_radius=8, font=self.f, dropdown_font=self.f,
            command=lambda _v: self._quality_hint(),
            fg_color=BG, button_color=LINE, button_hover_color=LINE, text_color=TEXT,
            dropdown_fg_color=CARD, dropdown_text_color=TEXT, dropdown_hover_color=LINE)

    def _show_video(self):
        self.hint.place_forget()
        self.thumb.grid(row=0, column=0, rowspan=2, padx=18, pady=(18, 12))
        self.title_lbl.grid(row=0, column=1, sticky="new", padx=(0, 18), pady=(18, 2))
        self.meta.grid(row=1, column=1, sticky="nw", padx=(0, 18))
        self.kind_lbl.grid(row=2, column=0, sticky="w", padx=18, pady=(6, 0))
        self.kind.grid(row=2, column=1, sticky="ew", padx=(0, 18), pady=(6, 0))
        self.quality_lbl.grid(row=3, column=0, sticky="w", padx=18, pady=(12, 18))
        self.quality.grid(row=3, column=1, sticky="ew", padx=(0, 18), pady=(12, 18))

    def _show_choices(self):
        """List the video qualities or the audio formats, depending on the switch."""
        if all(c.audio_only for c in self.video.choices):
            self.kind.set("Audio only")
        audio = self.kind.get() == "Audio only"
        shown = [c for c in self.video.choices if c.audio_only == audio]
        self.by_label = {
            c.label + (f"   about {human_size(c.size)}" if c.size else ""): c
            for c in shown}
        labels = list(self.by_label)
        self.quality_lbl.configure(text="Format" if audio else "Quality")
        self.quality.configure(values=labels)
        # start on Full HD; anything higher is there for the picking
        self.quality.set(next((label for label, c in self.by_label.items()
                               if c.height <= dl.FULL_HD), labels[0]))
        self._quality_hint()

    def _quality_hint(self):
        choice = self.by_label[self.quality.get()]
        best = max(c.height for c in self.video.choices)
        if choice.height > dl.FULL_HD:
            self.say("Above Full HD, some older players and TVs can't play the file. VLC can.")
        elif choice.height and best < dl.FULL_HD:
            self.say(f"The best quality available for this video is {best}p.")
        else:
            self.say("")

    def _build_footer(self):
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", padx=24, pady=(14, 22))
        foot.grid_columnconfigure(0, weight=1)
        self.folder_lbl = ctk.CTkLabel(foot, font=self.f, text_color=TEXT, anchor="w")
        self.folder_lbl.grid(row=0, column=0, sticky="ew")
        self.folder_btn = self._button(foot, "Change folder", self.pick_folder, width=120)
        self.folder_btn.grid(row=0, column=1, padx=8)
        self.go = self._button(foot, "Download", self.start, True, width=120)
        self.go.grid(row=0, column=2)
        self.bar = ctk.CTkProgressBar(foot, height=8, progress_color=ACCENT, fg_color=LINE)
        self.bar.set(0)
        self.bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(16, 6))
        self.status = ctk.CTkLabel(foot, text="", font=self.f_small, text_color=MUTED,
                                   anchor="w", justify="left", wraplength=480, height=36)
        self.status.grid(row=2, column=0, columnspan=2, sticky="w")
        self.open_btn = self._button(foot, "Open folder", self.open_folder, width=120)
        self._show_folder()

    # ---------- small helpers ----------
    def _show_folder(self):
        s = str(self.folder)
        self.folder_lbl.configure(text="Save to  " + (s if len(s) < 38 else "…" + s[-36:]))

    def say(self, text, error=False):
        self.status.configure(text=text, text_color=ERROR if error else MUTED)

    def _set_controls(self):
        idle = self.busy is None
        for w in (self.entry, self.paste_btn, self.find_btn, self.folder_btn, self.kind, self.quality):
            w.configure(state="normal" if idle else "disabled")
        if self.busy == "download":
            self.go.configure(text="Cancel", command=self.stop, state="normal")
        else:
            self.go.configure(text="Download", command=self.start,
                              state="normal" if idle and self.video else "disabled")

    def _stop_bar(self, value):
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar.set(value)

    def _run(self, kind, work):
        """Run work() off the UI thread; its result comes back through the queue."""
        self.busy = kind
        self.saved = None
        self.open_btn.grid_forget()
        self._set_controls()

        def job():
            try:
                self.events.put((kind, work()))
            except dl.DownloadCancelled:
                self.events.put(("cancelled", None))
            except dl.AppError as e:
                self.events.put(("error", str(e)))
            except Exception as e:
                self.events.put(("error", f"Something went wrong: {dl.friendly(e)}"))
        threading.Thread(target=job, daemon=True).start()

    # ---------- actions ----------
    def paste(self):
        try:
            text = self.clipboard_get().strip()
        except Exception:
            return
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        self.find()

    def find(self):
        if self.busy:
            return
        try:
            url = dl.clean_url(self.entry.get())
        except dl.AppError as e:
            return self.say(str(e), True)
        self.say("Looking up the video…")
        self.bar.configure(mode="indeterminate")
        self.bar.start()
        self._run("fetch", lambda: dl.fetch(url))

    def start(self):
        if self.busy or not self.video:
            return
        choice = self.by_label[self.quality.get()]
        video, folder = self.video, self.folder
        self.cancel.clear()
        self.bar.set(0)
        self.say("Starting…")
        self._run("download", lambda: dl.download(
            video, choice, folder,
            lambda *p: self.events.put(("progress", p)), self.cancel.is_set))

    def stop(self):
        self.cancel.set()
        self.go.configure(state="disabled")
        self.say("Cancelling…")

    def pick_folder(self):
        chosen = filedialog.askdirectory(initialdir=self.folder, title="Save videos to")
        if chosen:
            self.folder = Path(chosen)
            self._show_folder()

    def open_folder(self):
        if self.saved:
            dl.open_folder(self.saved.parent)

    def close(self):
        self.cancel.set()
        self.destroy()

    # ---------- results from the worker ----------
    def _drain(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                getattr(self, "_on_" + kind)(data)
        except queue.Empty:
            pass
        self.after(80, self._drain)

    def _finish(self, bar):
        self.busy = None
        self._stop_bar(bar)
        self._set_controls()

    def _on_fetch(self, video):
        self.video = video
        self._finish(0)
        title = video.title if len(video.title) <= 110 else video.title[:108] + "…"
        self.title_lbl.configure(text=title)
        self.meta.configure(text="  ·  ".join(filter(None, [
            video.channel, human_time(video.duration) if video.duration else ""])))
        img = Image.new("RGB", THUMB, "#31383C")
        if video.thumbnail:
            try:
                img = ImageOps.fit(Image.open(io.BytesIO(video.thumbnail)).convert("RGB"),
                                   (THUMB[0] * 2, THUMB[1] * 2))
            except Exception:
                pass
        self.thumb_img = ctk.CTkImage(img, size=THUMB)
        self.thumb.configure(image=self.thumb_img)
        self._show_choices()
        self._show_video()

    def _on_progress(self, p):
        if self.cancel.is_set():
            return
        stage, fraction, speed, eta = p
        if fraction is None:        # joining or converting
            self.bar.configure(mode="indeterminate")
            self.bar.start()
            self.go.configure(state="disabled")
            return self.say(stage + "…")
        self.bar.set(fraction)
        bits = [f"{stage}  {fraction:.0%}"]
        if speed:
            bits.append(human_size(speed) + "/s")
        if eta:
            bits.append(human_time(eta) + " left")
        self.say("  ·  ".join(bits))

    def _on_download(self, path):
        self.saved = path
        self._finish(1)
        self.say(f"Saved {path.name}")
        self.open_btn.grid(row=2, column=2)

    def _on_cancelled(self, _):
        self._finish(0)
        self.say("Cancelled. Download again to pick up where it stopped.")

    def _on_error(self, message):
        self._finish(0)
        self.say(message, True)


def pick_folder(answer, current):
    """Folder window for the browser extension."""
    root = ctk.CTk()
    root.withdraw()
    root.attributes("-topmost", True)
    chosen = filedialog.askdirectory(parent=root, initialdir=current, title="Save videos to")
    Path(answer).write_text(str(Path(chosen)) if chosen else "", encoding="utf-8")


def self_test(report):
    """Used by build.py: prove that the packaged app has all of its parts."""
    out = {"ok": False}
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out["ffmpeg"] = subprocess.run(
            [dl.find_ffmpeg(), "-version"], capture_output=True, text=True, check=True,
            stdin=subprocess.DEVNULL, creationflags=flags).stdout.splitlines()[0]
        out["engine"] = dl.yt_dlp.version.__version__
        with dl.yt_dlp.YoutubeDL(dl._options()) as ydl:
            deno = ydl._js_runtimes["deno"].info
        out["deno"] = deno.version
        import yt_dlp_ejs
        out["ejs"] = yt_dlp_ejs.version
        window = App()
        window.update()
        window.destroy()
        if os.environ.get("CI"):    # leave the browsers on a real computer alone
            out["helper"] = str(register.register())
            assert Path(out["helper"]).exists()
        out["ok"] = deno.supported
    except Exception as e:
        out["error"] = repr(e)
    Path(report).write_text(json.dumps(out), encoding="utf-8")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    if len(sys.argv) == 4 and sys.argv[1] == "--pick-folder":
        sys.exit(pick_folder(*sys.argv[2:]))
    try:
        register.register()
    except OSError:
        pass                # only the browser extension needs this
    App().mainloop()
