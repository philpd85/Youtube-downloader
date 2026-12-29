#!/bin/bash
# Run on a Mac:  bash build_mac.sh
set -e
cd "$(dirname "$0")"
python3 -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || {
  echo "Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/"
  exit 1
}
[ -x .venv-build/bin/python ] || python3 -m venv .venv-build
.venv-build/bin/python -m pip install -q -U -r requirements.txt pyinstaller
.venv-build/bin/python build.py
open release
