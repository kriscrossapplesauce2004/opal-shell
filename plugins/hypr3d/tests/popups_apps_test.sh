#!/usr/bin/env bash
# Menus and dialogs in real apps in the room: Chrome, an X11 GTK app, a GTK4 app. Offscreen. Usage: popups_apps_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
profile=$(mktemp -d)
rig_up
trap 'rig_down; rm -rf "$profile"' EXIT
LOG=$OUT/x11.log; : > "$LOG"
"$R" run env POPUP_LOG="$LOG" GDK_BACKEND=x11 "$here/popup_client.py"; sleep 1.5
"$R" run google-chrome-stable --ozone-platform=wayland --no-first-run --no-default-browser-check --disable-sync --user-data-dir="$profile" about:blank; sleep 4
"$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin): print(c['class'],c['xwayland'],c['at'],c['size'])"
open_room
face chrome 2.5; shot 1-chrome; click; shot 2-chrome-using; echo "using chrome: $(alive)"
ptr "rdown\nsleep 50\nrup"; sleep .9; shot 3-chrome-context; echo "chrome context menu: $(alive)"
"$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin): print(' ',c['class'],c['title'][:30],c['at'],c['size'],'float',c['floating'])"
ptr "rel 40 60"; sleep .3; shot 4-chrome-hover
key "tap Escape"; sleep .4; shot 5-chrome-closed
key "down Control_L\ntap o\nup Control_L"; sleep 2.5; shot 6-chrome-dialog; echo "chrome open dialog: $(alive)"
"$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin): print(' ',c['class'],c['title'][:30],c['at'],c['size'],'float',c['floating'])"
key "tap Escape"; sleep .5
key "down Super_L\ntap Escape\nup Super_L"; sleep .3
face popup 2.5; shot 7-x11; click; click .8; echo "--- x11 menu:"; cat "$LOG"; shot 8-x11-menu
"$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin): print(' ',c['class'],c['title'][:30],c['at'],c['size'],'float',c['floating'])"
echo "result: $(alive)"
