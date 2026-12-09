#!/usr/bin/env bash
# Checks that the room holds windows from every workspace, and that leaving it changes nothing. Usage: workspaces_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; mkdir -p "$OUT"
state=${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig
cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
snapshot() { "$R" ctl -j clients | python3 -c "import json,sys; print(sorted((c['class'],c['workspace']['id'],c['floating'],tuple(c['size'])) for c in json.load(sys.stdin)))"; }
go() { "$R" eval "hl.dispatch(hl.dsp.focus({ workspace = \"$1\" }))" >/dev/null; }
count() { "$R" stats | tr ' ' '\n' | grep '^windows=' | cut -d= -f2; }
"$R" start >/dev/null || exit 1
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null; sleep 1
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
"$R" run foot; sleep 1
go 2; sleep 0.5; "$R" run foot; sleep 1; "$R" run foot; sleep 1
go 3; sleep 0.5; "$R" run foot; sleep 1
go 1; sleep 0.8
before=$(snapshot); echo "before:  $before"
[[ $before == *"2, "* && $before == *"3, "* ]] || { echo "TEST INVALID: windows are not on several workspaces"; "$R" stop >/dev/null; exit 1; }
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 11
echo "in room on workspace 1: $(count) windows of 4, $(alive)"
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 6}, 0, 0)' >/dev/null; sleep 0.8; "$R" shot "$OUT/w1.png"
for ws in 2 3 7 1 3; do
    go $ws; sleep 0.9
    echo "after switching to $ws: $(count) windows of 4, $(alive)"
done
"$R" shot "$OUT/w3.png"
echo "--- use a window that lives on another workspace"
printf 'down\nsleep 60\nup\nsleep 700\n' | WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" >/dev/null 2>&1
sleep 0.8; "$R" shot "$OUT/using.png"; echo "active workspace: $("$R" ctl activeworkspace | head -1 | cut -c1-24), $(alive)"
printf 'down Super_L\nsleep 40\ntap Escape\nsleep 40\nup Super_L\n' | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; sleep 0.8
echo "stepped back: $(count) windows, $(alive)"
go 1; sleep 0.8
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2.5
after=$(snapshot); echo "after:   $after"
[[ $before == "$after" ]] && echo "windows unchanged after leaving" || echo "WINDOWS CHANGED"
echo "after close: $(alive)"
"$R" shot "$OUT/closed.png"
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 4; echo "reopened: $(count) windows, $(alive)"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2
"$R" stop >/dev/null
