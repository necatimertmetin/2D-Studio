#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .launcher-venv/bin/python ]; then
  python3 -m venv .launcher-venv
  .launcher-venv/bin/python -m pip install -r launcher/requirements.txt
fi
exec .launcher-venv/bin/python launcher/main.py
