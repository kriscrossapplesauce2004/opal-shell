#!/usr/bin/env bash
# Nothing takes the keyboard unasked, focus comes before fullscreen, and the watch shows a message. Offscreen. Usage: focus_ping_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
rig_up
active() { "$R" ctl -j activewindow | python3 -c "
import json,sys
try:
    c=json.load(sys.stdin); print(c.get('class') or 'nothing','fs',c.get('fullscreen'))
except Exception: print('nothing')"; }
"$R" run foot; sleep .6
open_room 8
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 9}, 180, 0)' >/dev/null; sleep .5
echo "walking: keyboard on: $(active)"
"$R" run foot; sleep 2; echo "a window opened by itself: keyboard on: $(active)"; shot 1-opened
key "tap x"; sleep .2; echo "still: $(active)"
face foot 2.5; sleep .3; echo "looking at it: $(active)"
key "down Super_L\ntap f\nup Super_L"; sleep .6; echo "Super F once (want foot, fs 0): $(active)"; shot 2-focused
key "down Super_L\ntap f\nup Super_L"; sleep 2; echo "Super F twice (want foot, fs 2): $(active)"; shot 3-fullscreen
key "down Super_L\ntap f\nup Super_L"; sleep 2; echo "Super F three times (want foot, fs 0): $(active)"
key "down Super_L\ntap Escape\nup Super_L"; sleep .5; echo "Super Esc (want nothing): $(active)"
"$R" eval 'hl.plugin.hypr3d.ping("The elevator is ready, come and try it")' >/dev/null; sleep 1.2; shot 4-ping; echo "ping: $(alive)"
sleep 5; shot 5-lowered
# After Super has been used, the room's own keys still work and nothing reaches the window.
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 9}, 180, 0)' >/dev/null; sleep .3
key "tap Tab"; sleep .6; shot 5b-tab; key "tap Tab"; sleep .4
key "down q"; sleep .7; shot 6-held
click .4; shot 7-read; key "up q"; sleep .5; shot 8-after; echo "read it: $(alive)"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 1.5; echo "closed: $(alive)"
