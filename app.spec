# PyInstaller recipe, run by build.py
import os
import sys
import deno
import imageio_ffmpeg
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

NAME = "YouTube Downloader"
os.environ.pop("IMAGEIO_FFMPEG_EXE", None)  # always the portable ffmpeg from pip
a = Analysis(
    ["app.py"],
    binaries=[(imageio_ffmpeg.get_ffmpeg_exe(), "bin"), (deno.find_deno_bin(), "bin")],
    datas=[("icon.ico", ".")] + collect_data_files("customtkinter")
    + collect_data_files("yt_dlp_ejs") + copy_metadata("yt-dlp"),
    hiddenimports=collect_submodules("yt_dlp") + collect_submodules("yt_dlp_ejs"),
    excludes=["imageio_ffmpeg", "deno", "numpy"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=NAME,
          console=False, upx=False, icon="icon.png")
programs = [exe]
if sys.platform == "win32":
    # Windows gives a windowed program no pipes, so the browser needs a console one
    programs.append(EXE(PYZ(a.pure), a.scripts, exclude_binaries=True,
                        name="YouTube Downloader Helper", console=True, upx=False,
                        icon="icon.png"))
coll = COLLECT(*programs, a.binaries, a.datas, name=NAME, upx=False)
if sys.platform == "darwin":
    app = BUNDLE(coll, name=NAME + ".app", icon="icon.png",
                 bundle_identifier="local.youtube-downloader",
                 info_plist={"NSHighResolutionCapable": True,
                             "CFBundleShortVersionString": "1.0.0"})
