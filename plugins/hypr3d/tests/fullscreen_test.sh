#!/usr/bin/env bash
# The real Opal shell and config: fullscreen a window in the room, in one named situation.
# Usage: fullscreen_test.sh OUT_DIR PLUGIN.so floating|docked|using|otherworkspace|app
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools; OUT=$1; PLUGIN=$2; CASE=$3; mkdir -p "$OUT"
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
finish() { kill "${vp:-0}" 2>/dev/null; rm -f "${fifo:-}"; "$R" stop >/dev/null 2>&1; : > "$state/test.lua"; }
trap finish EXIT
"$R" start >/dev/null || exit 1
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null; sleep 6
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 & vp=$!
ptr() { printf '%b\n' "$*" >&9; }
go() { "$R" eval "hl.dispatch(hl.dsp.focus({ workspace = \"$1\" }))" >/dev/null; }
fs() { "$R" eval "$FS_CMD" 2>&1 | head -1 | cut -c1-100; }
FS_CMD='hl.dispatch(hl.dsp.window.fullscreen({ action = "toggle" }))'
"$R" run foot; sleep 1.5
if [[ $CASE == otherworkspace ]]; then go 2; sleep 0.4; "$R" run foot; sleep 1.2; go 1; sleep 0.6; fi
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 11
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 6}, 0, 0)' >/dev/null; sleep 0.8
case $CASE in
    floating|otherworkspace) "$R" eval 'hl.dispatch(hl.dsp.focus({ window = "class:foot" }))' >/dev/null 2>&1 ;;
    using) ptr "down\nsleep 60\nup"; sleep 1 ;;
    docked)
        "$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, 3.5}, 0, 0)' >/dev/null; sleep 0.5
        ptr "down"; sleep 0.6
        "$R" eval 'hl.plugin.hypr3d.teleport({0, 1.62, -23.8}, 0, -6)' >/dev/null; sleep 0.5
        ptr "up"; sleep 1.2
        ptr "down\nsleep 60\nup"; sleep 1 ;;
esac
"$R" shot "$OUT/$CASE-a.png"
echo "[$CASE] before fullscreen: $(alive)"
for i in 1 2 3; do
    echo "toggle $i: $(fs)"; sleep 2.2
    echo "[$CASE] fullscreen on $i: $(alive)"; [[ $(alive) == alive ]] || exit 2
    [[ $i == 1 ]] && "$R" shot "$OUT/$CASE-b.png"
    fs >/dev/null; sleep 2.2
    echo "[$CASE] fullscreen off $i: $(alive)"; [[ $(alive) == alive ]] || exit 2
done
"$R" shot "$OUT/$CASE-c.png"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2; echo "[$CASE] closed: $(alive)"
