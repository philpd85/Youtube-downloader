# YouTube Downloader

Saves YouTube videos as MP4 in 1080p Full HD, or up to 4K and 8K when the video has it, or only the sound as MP3 or M4A.

For sound only, find the video, then set **Save as** to **Audio only**.

## Make the standalone app

The result needs no Python and can be given to other people. Each system has to
build its own version: a Windows PC can't build the Mac app, or the reverse.

**Windows:** install Python 3.10 or newer, then double-click `build_windows.bat`.
You get `release/YouTube-Downloader-Windows.zip`. Unzip it anywhere and open
`YouTube Downloader.exe`. Keep the exe together with its `_internal` folder.

**Mac:** install Python 3.10 or newer from python.org, then run
`bash build_mac.sh` in Terminal. You get a `.dmg` in `release`. It runs on the
same kind of Mac that built it (Apple silicon or Intel).

**Both, without owning a Mac:** put this folder in a GitHub repository, including
the hidden `.github` folder. GitHub then builds Windows, Apple silicon and Intel
versions. Open Actions > Build apps > the latest run, and download them under
Artifacts.

### First launch

The apps aren't signed with a paid developer certificate, so both systems warn:

- Windows: More info > Run anyway.
- Mac: try to open it once, then System Settings > Privacy & Security > Open Anyway.

### Updates

The app fetches new versions of its download engine (yt-dlp) by itself and uses
them from the next start. To renew ffmpeg, Deno or the app itself, build again.

## Run it without building

**Windows:** install Python 3.10 or newer, then double-click `start.bat`. It
installs what it needs into `.venv` and checks for updates each time.

**macOS or Linux:**

    python3 -m venv .venv
    .venv/bin/pip install -U -r requirements.txt
    .venv/bin/python app.py

Linux may also need the `python3-tk` package.

## If something fails

- **"YouTube refused the download"**: close the app, wait a moment, and open it again to update.
- **A 2K, 4K or 8K file won't play**: YouTube offers these sizes only in newer
  video formats. Use VLC, or choose 1080p.
- **No 1080p in the list**: the video wasn't uploaded in Full HD, or YouTube is
  still processing it.
- Private, members-only and age-restricted videos, live streams and whole
  playlists aren't supported.

Download only videos you own or have permission to save. YouTube's terms
restrict downloading outside its own features.
