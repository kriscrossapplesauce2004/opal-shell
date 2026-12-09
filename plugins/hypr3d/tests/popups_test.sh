#!/usr/bin/env bash
# Menus in an app in the room: they open, show, take clicks, and close. Offscreen. Usage: popups_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
LOG=$OUT/popup.log; : > "$LOG"
rig_up
"$R" run env POPUP_LOG="$LOG" GDK_BACKEND=wayland "$here/popup_client.py"; sleep 1.5
"$R" ctl -j clients | head -30 | grep -E '"class"|"at"|"size"'
open_room
face popup 2.5
shot 1-aim; click; echo "using: $(alive)"; shot 2-using
click 0.6; echo "--- second click opens the menu:"; cat "$LOG"; shot 3-menu
# The menu opens at the lower left of this window, so walk the cursor onto its second item.
ptr "rel -590 272"; sleep .4; shot 4-hover
click 0.5; echo "--- chose an item:"; cat "$LOG"; shot 5-chosen
ptr "rel 590 -272"; sleep .3; click 0.6; echo "--- menu again:"; tail -3 "$LOG"; shot 6-menu2
ptr "rel 500 200"; sleep .2; click 0.5; echo "--- click outside closes it:"; tail -3 "$LOG"; shot 7-outside
ptr "rel -500 -200"; sleep .2; click .6; echo "--- menu third time:"; tail -2 "$LOG"; shot 8-menu3
key "tap Escape"; sleep .4; echo "--- escape closes it:"; tail -1 "$LOG"; shot 9-esc
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2; echo "--- room closed: $(alive)"
ptr "move 960 500 1920 1080"; sleep .3; click .6; echo "--- on the desktop, the menu:"; tail -2 "$LOG"; shot 10-desktop
key "tap Escape"; sleep .3; tail -1 "$LOG"
echo "result: $(alive)"
