#!/bin/bash
# ===================================================================
#  Mac: puts start_china_creek, start_folger_pinnacle and stop_display
#  on this Mac's Desktop. Run it once after copying or moving the
#  BMSCDisplay folder (the shortcuts point at where the folder is now).
# ===================================================================
cd "$(dirname "$0")" || exit 1
HERE="$(pwd)"

for name in start_china_creek start_folger_pinnacle stop_display; do
    target="$HOME/Desktop/$name.command"
    printf '#!/bin/bash\nexec "%s/%s.command"\n' "$HERE" "$name" > "$target"
    chmod +x "$target"
    echo "  Created: $target"
done
echo
read -r -p "  Press Return to close this window. "
