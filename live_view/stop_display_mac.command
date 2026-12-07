#!/bin/bash
# Mac: double-click to stop every display (browser windows, web servers and any download).
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || exit 1
[ -x .venv/bin/python3 ] || exit 0
.venv/bin/python3 "$HERE/launch.py" --stop
