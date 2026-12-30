"""Build the standalone app for the system this runs on.

Windows: release/YouTube-Downloader-Windows.zip
macOS:   release/YouTube-Downloader-Mac-<chip>.dmg
"""
import json
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path

NAME = "YouTube Downloader"
here = Path(__file__).resolve().parent
dist, release = here / "dist", here / "release"
report = here / "build" / "self-test.json"

subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                "--log-level", "WARN", "app.spec"], cwd=here, check=True)

if sys.platform == "darwin":
    program = dist / f"{NAME}.app/Contents/MacOS/{NAME}"
else:
    program = dist / NAME / (NAME + (".exe" if sys.platform == "win32" else ""))

print("Checking the finished app...")
report.unlink(missing_ok=True)
try:
    code = subprocess.run([str(program), "--self-test", str(report)], timeout=180).returncode
except subprocess.TimeoutExpired:
    code = 1
result = json.loads(report.read_text("utf-8")) if report.exists() else {}
print(json.dumps(result, indent=2))
if code or not result.get("ok"):
    sys.exit("The finished app did not pass its check.")

print("Checking the part the browser extension uses...")
helper = dist / NAME / f"{NAME} Helper.exe" if sys.platform == "win32" else program
question = b"".join(struct.pack("=I", len(m)) + m for m in [b'{"cmd": "hello"}'])
answer = subprocess.run([str(helper), "chrome-extension://check/"], input=question,
                        stdout=subprocess.PIPE, timeout=180).stdout
if len(answer) < 4 or struct.unpack("=I", answer[:4])[0] != len(answer) - 4:
    sys.exit(f"The browser helper gave a wrong answer: {answer[:300]!r}")
print(answer[4:].decode())

shutil.rmtree(release, ignore_errors=True)
release.mkdir()
if sys.platform == "darwin":
    chip = "Apple-Silicon" if platform.machine() == "arm64" else "Intel"
    stage = here / "build" / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir()
    subprocess.run(["ditto", str(dist / f"{NAME}.app"), str(stage / f"{NAME}.app")], check=True)
    (stage / "Applications").symlink_to("/Applications")
    out = release / f"YouTube-Downloader-Mac-{chip}.dmg"
    subprocess.run(["hdiutil", "create", "-volname", NAME, "-srcfolder", str(stage),
                    "-ov", "-format", "UDZO", str(out)], check=True)
else:
    system = "Windows" if sys.platform == "win32" else "Linux"
    out = Path(shutil.make_archive(str(release / f"YouTube-Downloader-{system}"),
                                   "zip", dist, NAME))
print(f"\nDone: {out}  ({out.stat().st_size / 1e6:.0f} MB)")
