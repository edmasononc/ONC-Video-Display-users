#!/bin/bash
# Mac: double-click to stop every display (browser windows, web servers and any download).
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python3 ] || exit 0
.venv/bin/python3 launch.py --stop
