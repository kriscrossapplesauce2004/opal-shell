#!/usr/bin/env bash
# Plays real input through the room offscreen and takes a picture at each step. Usage: interact_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; mkdir -p "$OUT"
state=${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig
cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
reports() { ls "$HOME/.cache/hyprland" | wc -l; }
n0=$(reports)
"$R" start >/dev/null || exit 1
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null
sleep 1
sig=$("$R" status | awk '{print $2}'); [[ -n $sig ]] || exit 1
W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
key() { printf '%b\n' "$*" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; }
# One long-lived pointer, because a device that goes away takes its held buttons with it.
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 &
vp=$!
ptr() { printf '%b\n' "$*" >&9; }
tp() { "$R" eval "hl.plugin.hypr3d.teleport({$1, $2, $3}, $4, $5)" >/dev/null; sleep "${6:-0.7}"; }
shot() { "$R" shot "$OUT/$1.png"; }
pos() { "$R" stats | tr ' ' '\n' | grep -E '^(x|y|z)=' | sed -E 's/([0-9]+\.[0-9]{2})[0-9]*/\1/' | sort | tr '\n' ' '; }
alive() { "$R" status | grep -q running && [[ $(reports) == "$n0" ]] && echo alive || echo "CRASHED"; }
click() { ptr "down\nsleep 60\nup"; sleep 0.6; }

"$R" run foot; sleep 1.5
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 11
shot 01-open-hint
tp 0 1.62 3.5 0 0; shot 02-aim-window
echo "before use: $(pos)"
click; sleep 0.6; shot 03-using
echo "using by click, the view must not move: $(pos) $(alive)"
key "down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L"; sleep 0.8; shot 04-stepped-back
echo "stepped back: $(pos) $(alive)"
key "tap f"; sleep 0.8; shot 04b-centred; echo "pressed F, the view must move: $(pos) $(alive)"
key "down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L"; sleep 0.8; echo "back from F: $(pos) $(alive)"
click; sleep 0.4; key "down Super_L\nsleep 40\ntap c\nsleep 40\nup Super_L"; sleep 0.8; echo "Super+C while using, the view must move: $(pos) $(alive)"
key "down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L"; sleep 0.8; echo "back from Super+C: $(pos) $(alive)"
key "tap F1"; sleep 0.4; shot 05-help; key "tap F1"; sleep 0.3
key "tap Tab"; sleep 0.4; shot 06-free-mouse; key "tap Tab"; sleep 0.3
tp 0 1.62 -24 0 -3; shot 07-empty-screen
tp 10.6 1.5 -21 90 -8; shot 08-stereo
tp 10.7 1.45 -18.2 90 -8; shot 09-switch; click; sleep 0.5
"$R" eval "local f=io.open('$state/light.txt','w'); f:write(tostring(hl.plugin.hypr3d.light('office_desk'))); f:close()" >/dev/null
echo "desk light after click: $(cat "$state/light.txt") (false means the switch worked)"
tp 0.9 1.62 -23.6 0 -52; shot 10-prop; ptr "down"; sleep 0.8; shot 11-holding; ptr "up"; sleep 1; shot 12-dropped
echo "after drop: $(alive)"
tp 0.9 1.62 -23.6 0 -52; sleep 0.4; shot 13a-aim; ptr "down"; sleep 0.6; ptr "rdown\nsleep 40\nrup"; sleep 0.2; ptr "up"; sleep 1.2; shot 13-thrown
echo "after throw: $(alive)"
echo "--- carry a window to a screen"
tp 0 1.62 -20 0 0; "$R" run foot; sleep 2; shot 14-new-window
ptr "down"; sleep 0.6; tp 0 1.62 -23.8 0 -6 0.5; shot 15-carrying; ptr "up"; sleep 1.2; shot 16-docked
click; sleep 0.8; shot 17-using-docked; echo "using docked: $(pos) $(alive)"
key "down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L"; sleep 0.8; shot 18-back
tp 0 1.62 -8 180 0; sleep 1; echo "behind: $(alive)"
echo "--- walking on the flat floor"
tp 0 1.62 -19 0 0 1
( printf "down w\nsleep 2500\nup w\n" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" ) >/dev/null 2>&1 &
walker=$!
ys=""; for _ in $(seq 16); do ys="$ys $("$R" stats | tr " " "\n" | grep "^y=" | cut -d= -f2)"; done; wait "$walker"
python3 -c "
import sys
v=[float(x) for x in sys.argv[1:]]
print('eye height while walking: min %.3f max %.3f, range %.1f cm' % (min(v),max(v),(max(v)-min(v))*100))" $ys
"$R" stats | tr ' ' '\n' | grep -E '^(frame_ms|worst_frame_ms|gpu_ms|update_ms)=' | sed -E 's/([0-9]+\.[0-9])[0-9]*/\1/' | tr '\n' ' '; echo
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2; echo "closed: $(alive)"
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 3; echo "reopened: $(alive)"
kill "$vp" 2>/dev/null; exec 9>&-; rm -f "$fifo"
"$R" stop >/dev/null
