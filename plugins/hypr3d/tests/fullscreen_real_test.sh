#!/usr/bin/env bash
# Fullscreens a real browser with real keys, next to other windows on the same and another workspace, and records every window's size. Offscreen.
# Usage: fullscreen_real_test.sh OUT_DIR same|other
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; CASE=${2:-same}; mkdir -p "$OUT"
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
go() { "$R" eval "hl.dispatch(hl.dsp.focus({ workspace = \"$1\" }))" >/dev/null; }
clients() { "$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin):
    print('   ',c['class'][:14].ljust(14),'ws',c['workspace']['id'],'at',c['at'],'size',c['size'],'floating',c['floating'],'fs',c['fullscreen'],'hidden',c['hidden'])"; }
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
step() { echo "--- $1: $(alive)"; clients; "$R" shot "$OUT/$CASE-$1.png"; }
chrome="google-chrome-stable --ozone-platform=wayland --no-first-run --no-default-browser-check --disable-sync --user-data-dir=$profile about:blank"
"$R" run foot; sleep 0.6
"$R" run foot; sleep 0.6
[[ $CASE == other ]] && { go 2; sleep 0.5; }
"$R" run $chrome; sleep 4
[[ $CASE == other ]] && { go 1; sleep 0.6; }
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 13
step 1-room
# Stand in front of the browser and click it.
"$R" eval 'local h=hl.plugin.hypr3d; for _,e in ipairs(h.windows()) do if e.class:find("chrome") then h.teleport({e.x+e.nx*2.5, e.y+e.ny*2.5, e.z+e.nz*2.5}, math.deg(math.atan(-e.nx, e.nz)), math.deg(math.asin(-e.ny))) end end' >/dev/null; sleep 0.8
ptr "down\nsleep 60\nup"; sleep 0.8
step 2-aimed
key "tap F11"; sleep 2.5; step 3-fullscreen
key "tap F11"; sleep 2.5; step 4-back
kill "$vp" 2>/dev/null; exec 9>&-; rm -f "$fifo"
echo "result: $(alive)"
