#!/bin/sh
# Set PYTHON to a Tk-enabled interpreter if python3.13 isn't on PATH.
set -eu
cd "$(dirname "$0")"
"${PYTHON:-python3.13}" -c "import tkinter" || {
    echo "Use Python 3.13 with Tk installed. See README.md." >&2
    exit 1
}
"${PYTHON:-python3.13}" -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python fetch_model.py "$@"
.venv/bin/python recognize.py --check
