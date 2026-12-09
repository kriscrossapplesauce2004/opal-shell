#!/usr/bin/env bash
# The real Opal shell and config: click an empty monitor, the launcher opens, an app lands on the monitor.
# Usage: monitor_open_test.sh OUT_DIR PLUGIN.so
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; PLUGIN=$2; mkdir -p "$OUT"
src=$(CDPATH= cd -- "$here/../../../src" && pwd)
state=${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig
nested=${XDG_STATE_HOME:-$HOME/.local/state}/opal/nested-float
mkdir -p "$state/oplugins"
cp "$PLUGIN" "$state/oplugins/hypr3d.so"
cp "$HOME/.local/share/opal/plugins/opal-windowing.so" "$state/oplugins/"
for b in "$HOME/.local/share/opal/plugins/hyprbars.so" "$HOME/.local/share/vibeshell/plugins/hyprbars.so"; do [[ -f $b ]] && { cp "$b" "$state/oplugins/"; break; }; done
cat > "$state/test.lua" <<LUA
dofile("$src/hyprland.lua")
hl.on("hyprland.start", function()
    hl.exec_cmd("env OPAL_STATE_DIR='$nested' OPAL_NESTED=1 quickshell -n -p '$src/shell.qml'")
end)
LUA
export OPAL_PLUGIN_DIR=$state/oplugins/ OPAL_STATE_DIR=$nested OPAL_SHELL_PATH=$src/shell.qml H3D_STAGE=$state/oplugins
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
finish() { kill "${vp:-0}" 2>/dev/null; exec 9>&- 2>/dev/null; rm -f "${fifo:-}"; "$R" stop >/dev/null 2>&1; : > "$state/test.lua"; }
trap finish EXIT
"$R" start >/dev/null || exit 1
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null; sleep 6
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
echo "shell layers: $("$R" ctl layers | grep -c 'namespace'), plugins: $("$R" ctl plugin list | grep -c '^Plugin')"
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 & vp=$!
ptr() { printf '%b\n' "$*" >&9; }
key() { printf '%b\n' "$*" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; }
"$R" run foot; sleep 1.5
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 12
# A different empty monitor each round: the main one, then the left and right ones.
views=("0, 1.62, -23.8}, 0, -6" "-1.1, 1.5, -24.6}, -24, -8" "1.1, 1.5, -24.6}, 24, -8")
for round in 1 2 3; do
    "$R" eval "hl.plugin.hypr3d.teleport({${views[$((round - 1))]})" >/dev/null; sleep 0.8
    "$R" shot "$OUT/r$round-a-aim.png"
    "$R" stats >/dev/null
    ptr "down\nsleep 60\nup"; sleep 1.5
    echo "round $round, clicked the monitor: $(alive)"; [[ $(alive) == alive ]] || exit 2
    "$R" shot "$OUT/r$round-b-launcher.png"
    # The shell keeps its layers open, so only the picture shows whether the launcher came up.
    changed=$(python3 -c "
import sys
from PIL import Image, ImageChops, ImageStat
a, b = (Image.open(f).convert('L') for f in sys.argv[1:3])
print(int(ImageStat.Stat(ImageChops.difference(a, b)).mean[0]))" "$OUT/r$round-a-aim.png" "$OUT/r$round-b-launcher.png")
    (( changed >= 4 )) || echo "round $round: THE LAUNCHER DID NOT OPEN"
    "$R" run foot; sleep 2.5
    echo "round $round, app opened: $(alive), windows $("$R" stats | tr ' ' '\n' | grep '^windows=' | cut -d= -f2)"; [[ $(alive) == alive ]] || exit 2
    "$R" shot "$OUT/r$round-c-app.png"
    key "tap Escape"; sleep 1.2
    echo "round $round, launcher closed: $(alive)"; [[ $(alive) == alive ]] || exit 2
    "$R" shot "$OUT/r$round-d-done.png"
done
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2; echo "closed: $(alive)"
