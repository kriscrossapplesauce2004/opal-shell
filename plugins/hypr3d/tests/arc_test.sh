#!/usr/bin/env bash
# The panels and the watch with real keys, the wheel and clicks. Offscreen. It never clicks volume or music, which act on the real PC.
# Usage: arc_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
rig_up
"$R" run foot; sleep .6
"$R" run env POPUP_LOG=/dev/null "$here/popup_client.py"; sleep 1.2
open_room 7
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 2}, 0, 0)' >/dev/null; sleep .6
key "tap Tab"; sleep .5; shot 1-panels; echo "panels open: $(alive)"
ptr "rel 18 0"; sleep .4; shot 2-hover
key "tap p"; sleep .3; echo "pinned: $(alive)"
key "tap Tab"; sleep .4; shot 3-closed-with-pin
ptr "rel -18 0"; sleep .3
key "tap q"; sleep .5; shot 4-tap-q; echo "a tap: $(alive)"
# Super + Q is closing a window. It must never bring the watch up, however long it is held, and the order of release must not matter.
key "down Super_L\ndown q\nsleep 700"; shot 4b-super-q-held
key "up Super_L\nsleep 500"; shot 4c-super-up-q-held
key "up q"; sleep .4; echo "super q: $(alive)"
key "down q"; sleep .9; shot 5-watch; echo "watch up: $(alive)"
ptr "scroll 15"; sleep .4; shot 6-watch-page2
ptr "scroll 15"; sleep .4; shot 7-watch-page3
key "up q"; sleep .6; shot 8-watch-down
# Go somewhere through the panels: aim down at the places, click one, and see the player arrive.
pos() { "$R" eval "local p=hl.plugin.hypr3d.player(); local f=io.open('$OUT/pos','w'); f:write(string.format('%.1f %.1f %.1f',p.x,p.y,p.z)); f:close()" >/dev/null; cat "$OUT/pos"; echo; }
key "tap Tab"; sleep .4; ptr "rel 30 84"; sleep .4; shot 9-place-aim; echo "before: $(pos)"
click .7; echo "after clicking a place: $(pos)"; shot 10-arrived
key "tap Tab"; sleep .4; key "tap Escape"; sleep .3; echo "escape: $(alive)"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 1.5; echo "closed: $(alive)"
