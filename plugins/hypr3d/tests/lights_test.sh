#!/usr/bin/env bash
# Clicks light switches with real input and measures how much the picture changes, offscreen. Usage: lights_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; mkdir -p "$OUT"
state=${H3D_RIG_STATE:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig}; mkdir -p "$state"
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-dev-worlds/}
cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
"$R" start >/dev/null || exit 1
trap '"$R" stop >/dev/null 2>&1' EXIT
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null
sleep 1
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 &
vp=$!
ptr() { printf '%b\n' "$*" >&9; }
tp() { "$R" eval "hl.plugin.hypr3d.teleport({$1, $2, $3}, $4, $5)" >/dev/null; sleep "${6:-1}"; }
click() { ptr "down\nsleep 60\nup"; sleep 1.2; }
light() { rm -f "$state/l.txt"; "$R" eval "local f=io.open('$state/l.txt','w'); f:write(tostring(hl.plugin.hypr3d.light('$1'))); f:close()" >/dev/null; sleep 0.2; cat "$state/l.txt" 2>/dev/null; }
diffpct() { python3 -c "
import sys
from PIL import Image, ImageChops, ImageStat
a=Image.open(sys.argv[1]).convert('L');b=Image.open(sys.argv[2]).convert('L')
print('mean brightness %.1f -> %.1f'%(ImageStat.Stat(a).mean[0],ImageStat.Stat(b).mean[0]))" "$1" "$2"; }
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 13
# name switch-eye(x y z yaw pitch) wide-view(x y z yaw pitch) light
check() {
    local name=$1 light=$2; read -r sx sy sz syaw spitch <<<"$3"; read -r vx vy vz vyaw vpitch <<<"$4"
    tp "$vx" "$vy" "$vz" "$vyaw" "$vpitch"; "$R" shot "$OUT/$name-1-before.png"
    tp "$sx" "$sy" "$sz" "$syaw" "$spitch"; "$R" shot "$OUT/$name-2-aim.png"
    echo "[$name] $light before: $(light "$light")"; click; echo "[$name] $light after click: $(light "$light")"
    tp "$vx" "$vy" "$vz" "$vyaw" "$vpitch"; "$R" shot "$OUT/$name-3-after.png"
    echo "[$name] $(diffpct "$OUT/$name-1-before.png" "$OUT/$name-3-after.png")"
}
check flood bay_0 "-16.6 1.45 2.5 90 -5" "-17 2.2 0 -90 -12"
kill "$vp" 2>/dev/null; exec 9>&-; rm -f "$fifo"
[[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo "no crash" || echo CRASHED
