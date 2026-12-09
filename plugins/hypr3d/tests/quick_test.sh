#!/usr/bin/env bash
# A short look at the last fixes: windows fan out, fullscreen and back, leaving the view while seated. Offscreen. Usage: quick_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; mkdir -p "$OUT"
state=${H3D_RIG_STATE:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig}; mkdir -p "$state"
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-dev-worlds/}
profile=$(mktemp -d)
cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
"$R" start >/dev/null || exit 1
trap '"$R" stop >/dev/null 2>&1; rm -rf "$profile"' EXIT
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null
sleep 1
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
key() { printf '%b\n' "$*" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; }
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 &
vp=$!
ptr() { printf '%b\n' "$*" >&9; }
pos() { "$R" stats | tr ' ' '\n' | grep -E '^(x|y|z)=' | sed -E 's/([0-9]+\.[0-9]{2})[0-9]*/\1/' | sort | tr '\n' ' '; }
clients() { "$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin):
    print('   ',c['class'][:14].ljust(14),'size',c['size'],'fs',c['fullscreen'])"; }
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
"$R" run foot; sleep 0.6
"$R" run foot; sleep 0.6
"$R" run google-chrome-stable --ozone-platform=wayland --no-first-run --no-default-browser-check --disable-sync "--user-data-dir=$profile" about:blank; sleep 4
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 11
"$R" shot "$OUT/1-fanned.png"
"$R" eval 'local h=hl.plugin.hypr3d; for _,e in ipairs(h.windows()) do if e.class:find("chrome") then h.teleport({e.x+e.nx*2.5, e.y+e.ny*2.5, e.z+e.nz*2.5}, math.deg(math.atan(-e.nx, e.nz)), math.deg(math.asin(-e.ny))) end end' >/dev/null; sleep 0.7
ptr "down\nsleep 60\nup"; sleep 0.7; "$R" shot "$OUT/2-using.png"
key "tap F11"; sleep 2.2; echo "fullscreen: $(alive)"; clients; "$R" shot "$OUT/3-fullscreen.png"
key "tap F11"; sleep 2.2; echo "back: $(alive)"; clients; "$R" shot "$OUT/4-back.png"
key "tap F11"; sleep 2.2; echo "fullscreen again: $(alive)"; clients
key "tap F11"; sleep 2.2; echo "back again: $(alive)"; clients; "$R" shot "$OUT/5-back-again.png"
key "down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L"; sleep 0.5
"$R" eval 'hl.plugin.hypr3d.teleport({0.9, 1.62, -22.9}, -32, -32)' >/dev/null; sleep 0.7; echo "before sitting: $(pos)"
ptr "down\nsleep 60\nup"; sleep 0.9; echo "seated: $(pos)"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 1.5; "$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 2.5; echo "after leaving while seated, must match before sitting: $(pos) $(alive)"
kill "$vp" 2>/dev/null; exec 9>&-; rm -f "$fifo"
echo "result: $(alive)"
