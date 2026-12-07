#!/bin/bash
# ===================================================================
#  BMSC analog view (Mac) - double-click to make a Folger Pinnacle
#  video for a TV with no computer attached. It ends up in the
#  analog_view/usb folder (Finder opens it at the end), ready to copy
#  to a USB stick and play on a loop. The clock, observatory name,
#  logo and map are part of the picture.
# ===================================================================
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.." || exit 1

bash ./setup_python_mac.sh || exit 1

echo
echo "  Making the Folger Pinnacle video for USB."
echo "  It downloads the newest clips, then adds the clock, logo and map."
echo "  This can take a while: please leave this window open until it"
echo "  says Done."
echo
.venv/bin/python3 "$HERE/make_usb_video.py" --observatory folger_pinnacle
echo
read -r -p "  Press Return to close this window. "
