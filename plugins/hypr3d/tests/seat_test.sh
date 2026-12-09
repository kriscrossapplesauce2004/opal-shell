#!/usr/bin/env bash
# Sits and stands with real input in the desk chair and on a cinema sofa, offscreen. Usage: seat_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; mkdir -p "$OUT"
state=${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-dev-worlds/}
cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
"$R" start >/dev/null || exit 1
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null
sleep 1
sig=$("$R" status | awk '{print $2}'); [[ -n $sig ]] || exit 1
W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
key() { printf '%b\n' "$*" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; }
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 &
vp=$!
ptr() { printf '%b\n' "$*" >&9; }
tp() { "$R" eval "hl.plugin.hypr3d.teleport({$1, $2, $3}, $4, $5)" >/dev/null; sleep "${6:-0.8}"; }
pos() { "$R" stats | tr ' ' '\n' | grep -E '^(x|y|z)=' | sed -E 's/([0-9]+\.[0-9]{2})[0-9]*/\1/' | sort | tr '\n' ' '; }
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
click() { ptr "down\nsleep 60\nup"; sleep 1; }
"$R" run foot; sleep 1.5
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 13

echo "--- desk chair"
tp 0.9 1.62 -22.9 -32 -32; "$R" shot "$OUT/01-aim-chair.png"; echo "standing: $(pos)"
click; "$R" shot "$OUT/02-seated-desk.png"; echo "seated, y must be near 1.16: $(pos) $(alive)"
key "tap space"; sleep 1; "$R" shot "$OUT/03-stood.png"; echo "stood with Space, back where they were: $(pos) $(alive)"
key "down w\nsleep 500\nup w"; sleep 0.5; echo "walks after standing, z must change: $(pos)"

echo "--- W also stands up"
tp 0.9 1.62 -22.9 -32 -32; click; echo "seated: $(pos)"
key "down w\nsleep 300\nup w"; sleep 1; echo "stood with W: $(pos) $(alive)"

echo "--- sofa in the cinema"
tp 26.2 1.62 0 -90 -22; "$R" shot "$OUT/04-aim-sofa.png"; click; "$R" shot "$OUT/05-seated-cinema.png"; echo "seated: $(pos) $(alive)"
key "tap space"; sleep 1
tp 16.5 2.6 0 90 -6; "$R" shot "$OUT/06-cinema-from-back.png"
tp 34 2.4 0 -90 -4; "$R" shot "$OUT/07-cinema-from-screen.png"

echo "--- leaving the view while seated"
tp 0.9 1.62 -22.9 -32 -32; click; "$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2; echo "closed seated: $(alive)"
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 3; echo "reopened, standing: $(pos) $(alive)"
key "down w\nsleep 400\nup w"; sleep 0.5; echo "walks: $(pos)"

echo "--- office sofa and table"
tp 7 1.62 -24.6 0 -14; "$R" shot "$OUT/08-office-sofa-behind.png"
tp 3.2 1.62 -28.5 90 -12; "$R" shot "$OUT/09-office-sofa-side.png"

kill "$vp" 2>/dev/null; exec 9>&-; rm -f "$fifo"
"$R" stop >/dev/null
[[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo "no crash" || echo CRASHED
