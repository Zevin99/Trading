#!/bin/sh
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Install Python 3 from python.org first"; exit 1; }
[ -d venv ] || python3 -m venv venv
. venv/bin/activate && pip install -q -r requirements.txt && python app.py
