#!/usr/bin/env bash
# Pictures of a real text window at fixed views, to compare sharpness between builds. Offscreen. Usage: clarity_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; mkdir -p "$OUT"
state=${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig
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
stat1() { "$R" stats | tr ' ' '\n' | grep "^$1=" | cut -d= -f2; }
"$R" run foot -e sh -c "cat '$here/../src/World/Camera.hpp'; sleep 600"; sleep 1.5
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 11
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 3.5}, 0, 0)' >/dev/null; sleep 1
key "tap f"; sleep 1.5
x=$(stat1 x); y=$(stat1 y); z=$(stat1 z)
echo "F went to: x=$x y=$y z=$z"
"$R" shot "$OUT/f-view.png"
key "down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L"; sleep 1
view() { # name dx dz yaw
    "$R" eval "hl.plugin.hypr3d.teleport({$(python3 -c "print($x+$2)"), $y, $(python3 -c "print($z+$3)")}, $4, 0)" >/dev/null; sleep 1
    "$R" shot "$OUT/$1.png"
}
view near 0 0 0
view mid 0 1.5 0
view far 0 4 0
view oblique 2.2 1.2 -45
"$R" stats | tr ' ' '\n' | grep -E '^(gpu_ms|update_ms|frame_ms)=' | tr '\n' ' '; echo
"$R" stop >/dev/null
[[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo "no crash" || echo "CRASHED"
