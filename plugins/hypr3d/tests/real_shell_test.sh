#!/usr/bin/env bash
# The room with the real Opal config and shell, which reloads the config at startup as a real login does. Offscreen.
# Checks the bar, panel and hotspot clicks, and that a reload leaves the handlers alone. Usage: real_shell_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUT=$1; mkdir -p "$OUT"
R=$here/rig.sh; T=$here/../../../tools; src=$(CDPATH= cd -- "$here/../../../src" && pwd)
state=${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig-shell; export H3D_RIG_STATE=$state; mkdir -p "$state/oplugins"
nested=${XDG_STATE_HOME:-$HOME/.local/state}/opal/nested-float
cp "${H3D_PLUGIN:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-build/build/hypr3d.so}" "$state/oplugins/hypr3d.so"
cp "$HOME/.local/share/opal/plugins/opal-windowing.so" "$state/oplugins/"
cat > "$state/test.lua" <<LUA
dofile("$src/hyprland.lua")
package.path = "$here/../lua/?.lua;" .. package.path
package.loaded["opal3d"] = nil
if hl.plugin and hl.plugin.hypr3d then require("opal3d").load("station") end
hl.on("hyprland.start", function()
    hl.exec_cmd("env OPAL_STATE_DIR='$nested' OPAL_NESTED=1 quickshell -n -p '$src/shell.qml'")
end)
LUA
export OPAL_PLUGIN_DIR=$state/oplugins/ OPAL_STATE_DIR=$nested OPAL_SHELL_PATH=$src/shell.qml H3D_STAGE=$state/oplugins
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-$HOME/.local/share/opal/hypr3d/worlds/}
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
trap '"$R" stop >/dev/null 2>&1; : > "$state/test.lua"' EXIT
"$R" start >/dev/null || exit 1
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null; sleep 6
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 & vp=$!
ptr() { printf '%b\n' "$*" >&9; }
key() { printf '%b\n' "$*" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; }
bar() { "$R" ctl -j layers | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('shown' if any('shelf' in l['namespace'] for v in d.values() for a in v['levels'].values() for l in a) else 'hidden')"; }
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
want() { [[ $2 == "$3" ]] && echo "ok    $1: $2" || { echo "FAIL  $1: $2 (want $3)"; fails=$((fails + 1)); }; }
fails=0
"$R" run foot; sleep 1
want "bar on the desktop" "$(bar)" shown
"$R" ctl reload >/dev/null; sleep 2
for round in 1 2; do
    "$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 6
    want "bar in the room, round $round" "$(bar)" hidden
    "$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 3
    want "bar after leaving, round $round" "$(bar)" shown
done
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 5
pkill -f "quickshell -n -p $src/shell.qml"; sleep 1.5
"$R" eval "hl.exec_cmd(\"env OPAL_STATE_DIR='$nested' OPAL_NESTED=1 quickshell -n -p '$src/shell.qml'\")" >/dev/null; sleep 9
want "bar after the shell restarts in the room" "$(bar)" hidden
# Clicks reach the world's script: the lab's gravity panel, pressed twice, drops the player.
pos() { "$R" eval "local p=hl.plugin.hypr3d.player(); local f=io.open('$OUT/pos','w'); f:write(string.format('%.1f',p.y)); f:close()" >/dev/null; cat "$OUT/pos"; }
"$R" eval 'hl.plugin.hypr3d.teleport({22.1, 2.4, 17.8}, -17, -23.5)' >/dev/null; sleep 2
want "floating in the lab" "$(pos)" 2.4
ptr "down\nsleep 60\nup"; sleep .25; ptr "down\nsleep 60\nup"; sleep 2.5
want "the panel changes gravity" "$(pos)" 1.6
# And Tab still opens the panels after Super has been used.
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 6}, 0, 0)' >/dev/null; sleep .5
key "down Super_L\nup Super_L"; sleep .2; key "tap Tab"; sleep .7; "$R" shot "$OUT/tab.png"; key "tap Tab"; sleep .3
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 3
want "the session survived" "$(alive)" alive
kill "$vp" 2>/dev/null; exec 9>&-; rm -f "$fifo"
echo "failures: $fails"
