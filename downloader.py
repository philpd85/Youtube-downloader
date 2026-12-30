"""Download engine: a thin wrapper around yt-dlp. No UI code in here."""
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from yt_dlp.utils import DownloadCancelled, DownloadError

FULL_HD = 1080
NAMES = {1080: "Full HD", 1440: "2K", 2160: "4K", 4320: "8K"}
TIERS = [144, 240, 360, 480, 720, 1080, 1440, 2160, 4320]
HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")


# set when running as a standalone app, where ffmpeg and Deno sit in bin/
BUNDLE = getattr(sys, "_MEIPASS", None)


def _bundled(name):
    return next((str(p) for p in Path(BUNDLE, "bin").glob(name + "*")), None)


class AppError(Exception):
    """An error whose message can be shown to the user as is."""


@dataclass
class Choice:
    label: str
    selector: str          # yt-dlp format selector
    tag: str               # added to the file name
    size: int = 0          # estimated bytes, 0 if unknown
    height: int = 0        # 1080 for 1080p, 0 for audio
    codec: str = ""        # "mp3" or "m4a" for audio only, empty for video

    @property
    def audio_only(self):
        return bool(self.codec)


@dataclass
class Video:
    url: str
    title: str
    channel: str
    duration: int
    thumbnail: bytes | None
    choices: list


def find_ffmpeg():
    """1080p arrives as separate picture and sound, so ffmpeg is required."""
    if BUNDLE:
        return _bundled("ffmpeg")
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def open_folder(path):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def clean_url(text):
    url = text.strip()
    if url and "://" not in url:
        url = "https://" + url
    try:
        parts = urlparse(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        parts, host = None, ""
    if (not parts or parts.scheme not in ("http", "https")
            or not any(host == h or host.endswith("." + h) for h in HOSTS)):
        raise AppError("That doesn't look like a YouTube link.")
    return url


def tier(fmt):
    """Quality label for a format, e.g. 1080. Handles vertical and widescreen video."""
    m = re.match(r"(\d{3,4})p", fmt.get("format_note") or "")
    if m:
        return int(m.group(1))
    w, h = fmt.get("width") or 0, fmt.get("height") or 0
    if not h:
        return 0
    size = max(min(w, h) or h, round(max(w, h) * 9 / 16))
    return min(TIERS, key=lambda t: abs(t - size))


def _size(fmt):
    return fmt.get("filesize") or fmt.get("filesize_approx") or 0


def build_choices(info):
    formats = [f for f in info.get("formats") or [] if not f.get("has_drm")]
    audio = [f for f in formats
             if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    m4a = [f for f in audio if f.get("ext") == "m4a"]
    # yt-dlp sorts worst to best, original language last
    audio_size = _size((m4a or audio)[-1]) if audio else 0

    best = {}
    for f in formats:
        if f.get("vcodec") in (None, "none"):
            continue
        t = tier(f)
        if not t:
            continue
        # smoothest first, then normal colour over HDR, then the codec that plays
        # in most places (H.264, which YouTube has up to 1080p, then VP9), then bitrate
        codec = str(f["vcodec"])
        rank = (round(f.get("fps") or 0),
                f.get("dynamic_range") in (None, "SDR"),
                2 if codec.startswith(("avc", "h264")) else codec.startswith("vp"),
                f.get("tbr") or 0)
        if t not in best or rank > best[t][0]:
            best[t] = (rank, f)

    choices = []
    for t in sorted(best, reverse=True):
        f = best[t][1]
        fid, h = f["format_id"], f.get("height") or t
        fallback = f"bv*[height<={h}]+ba/b[height<={h}]"
        if f.get("acodec") not in (None, "none"):
            selector, size = f"{fid}/{fallback}", _size(f)
        else:
            selector = f"{fid}+ba[ext=m4a]/{fid}+ba/{fallback}/{fid}"
            size = _size(f) + audio_size if _size(f) else 0
        fps = round(f.get("fps") or 0)
        label = f"{t}p" + (f" {fps} fps" if fps > 30 else "")
        if t in NAMES:
            label += "  " + NAMES[t]
        choices.append(Choice(label, selector, f"{t}p", size, t))
    if audio or best:
        selector = "ba[ext=m4a]/ba/b"
        choices.append(Choice("MP3  plays everywhere", selector, "audio", audio_size, codec="mp3"))
        choices.append(Choice("M4A  original sound, no quality loss" if m4a else "M4A",
                              selector, "audio", audio_size, codec="m4a"))
    return choices


def friendly(err):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(err))
    low = msg.lower()
    rules = [
        ("private video", "This video is private."),
        ("confirm your age", "This video is age-restricted, so it needs a signed-in account."),
        ("not a bot", "YouTube is asking for a sign-in to rule out bots. Wait a while and try again."),
        ("members-only", "This video is for channel members only."),
        ("join this channel", "This video is for channel members only."),
        ("video unavailable", "This video isn't available."),
        ("not available in your country", "This video isn't available in your country."),
        ("no space left", "The disk is full."),
        ("permission denied", "Can't write to that folder. Choose another one."),
        ("http error 403", "YouTube refused the download. Restart the app to update it, then try again."),
        ("getaddrinfo", "No internet connection."),
        ("name resolution", "No internet connection."),
    ]
    for key, text in rules:
        if key in low:
            return text
    return re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?", "", msg).split("; please report")[0][:300]


def _options(**extra):
    if BUNDLE:
        extra["js_runtimes"] = {"deno": {"path": _bundled("deno")}}
    return {"quiet": True, "no_warnings": True, "noprogress": True,
            "noplaylist": True, "color": "never", **extra}


def fetch(url):
    """Look a video up without downloading it."""
    try:
        with yt_dlp.YoutubeDL(_options()) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") in ("playlist", "multi_video"):
                raise AppError("That's a playlist or channel. Paste the link of a single video.")
            if info.get("live_status") in ("is_live", "is_upcoming"):
                raise AppError("Live and upcoming streams can't be downloaded. Try after it ends.")
            thumb = None
            if info.get("thumbnail"):
                try:
                    thumb = ydl.urlopen(info["thumbnail"]).read()
                except Exception:
                    pass  # a missing picture shouldn't stop the download
    except DownloadError as e:
        raise AppError(friendly(e)) from e
    choices = build_choices(info)
    if not choices:
        raise AppError("No downloadable formats were found for this video.")
    return Video(url, info.get("title") or "Untitled",
                 info.get("channel") or info.get("uploader") or "",
                 int(info.get("duration") or 0), thumb, choices)


def download(video, choice, folder, on_progress, cancelled):
    """Download and return the finished file's path.

    on_progress(stage, fraction, speed, eta); fraction, speed and eta may be None.
    """
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise AppError("ffmpeg is missing. Reinstall the app, or start it with start.bat.")
    totals, done = {}, {}
    highest = 0.0

    def hook(d):
        nonlocal highest
        if cancelled():
            raise DownloadCancelled()
        name = d.get("filename")
        done[name] = d.get("downloaded_bytes") or 0
        totals[name] = d.get("total_bytes") or d.get("total_bytes_estimate") or done[name]
        # picture and sound are two files; show them as one bar
        total = max(choice.size, sum(totals.values()))
        if total:
            highest = max(highest, min(sum(done.values()) / total, 1.0))
        is_audio = (d.get("info_dict") or {}).get("vcodec") == "none"
        on_progress("Downloading audio" if is_audio else "Downloading video",
                    highest, d.get("speed"), d.get("eta"))

    def post_hook(d):
        if d.get("status") == "started" and d.get("postprocessor") in ("Merger", "ExtractAudio"):
            on_progress("Preparing the audio file" if choice.audio_only
                        else "Joining picture and sound", None, None, None)

    opts = _options(
        format=choice.selector,
        outtmpl=str(Path(folder)).replace("%", "%%")
        + f"/%(title).120B [%(id)s] {choice.tag}.%(ext)s",
        windowsfilenames=True,
        ffmpeg_location=ffmpeg,
        progress_hooks=[hook],
        postprocessor_hooks=[post_hook],
        concurrent_fragment_downloads=4,
    )
    if choice.audio_only:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                   "preferredcodec": choice.codec, "preferredquality": "192"}]
    else:
        opts["merge_output_format"] = "mp4"
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(video.url, download=True)
            return Path(info["requested_downloads"][0]["filepath"])
    except DownloadCancelled:
        raise
    except (DownloadError, OSError) as e:
        raise AppError(friendly(e)) from e
