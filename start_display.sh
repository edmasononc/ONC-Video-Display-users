#!/bin/bash
# ===================================================================
#  Mac: starts the display for one observatory (the Mac twin of
#  start_display.bat). start_china_creek.command and
#  start_folger_pinnacle.command call this with the observatory's id
#  (from web_display/observatories.json). With no id it shows the
#  default observatory (China Creek).
# ===================================================================
cd "$(dirname "$0")" || exit 1

OBS="${1:-china_creek}"

bash ./setup_python.sh || exit 1

# Runs on in the background, so this Terminal window can be closed.
nohup .venv/bin/python3 launch.py --observatory "$OBS" >/dev/null 2>&1 &
disown

echo
echo "  The display is starting in Chrome. You can close this window."
echo
