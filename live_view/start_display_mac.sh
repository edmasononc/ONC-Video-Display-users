#!/bin/bash
# ===================================================================
#  BMSC live view (Mac) - starts the display for one observatory (the
#  Mac twin of start_display_windows.bat). start_china_creek_mac.command
#  and start_folger_pinnacle_mac.command call this with the
#  observatory's id (from web_display/observatories.json). With no id
#  it shows the default observatory (China Creek).
# ===================================================================
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || exit 1

OBS="${1:-china_creek}"

bash ./setup_python_mac.sh || exit 1

# Runs on in the background, so this Terminal window can be closed.
nohup .venv/bin/python3 "$HERE/launch.py" --observatory "$OBS" >/dev/null 2>&1 &
disown

echo
echo "  The display is starting in Chrome. You can close this window."
echo
