#!/usr/bin/env bash
# A pointer-locking game in the room: capture, keys, fullscreen, neighbours. Offscreen. Usage: games_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
LOG=$OUT/game.log; : > "$LOG"
glog() { echo "--- $1"; cat "$LOG" | grep -v "^motion" | tail -n "${2:-6}"; echo "  motion lines: $(grep -c '^motion' "$LOG"), last: $(grep '^motion' "$LOG" | tail -1)"; }
rig_up
"$R" run foot; sleep 0.5
FAKEGAME_LOG=$LOG "$R" run env FAKEGAME_LOG="$LOG" "$stage/fakegame"; sleep 1.2
open_room
face fakegame
shot 1-aim; click; echo "using: $(alive)"; shot 2-using
ptr "rel 30 0\nsleep 30\nrel 30 0"; sleep .2; glog "free pointer before lock"
key "tap r"; sleep .4; glog "pressed R: relative on"
# Far more than the window is wide: a game turning around must never lose the mouse.
ptr "$(for i in $(seq 40); do echo "rel 90 10"; echo "sleep 8"; done)"; sleep .5; glog "turned a long way while locked"; shot 3-locked
echo "   expected at least 36 more motion lines; a 'leave' above means the game lost the mouse"
click; glog "clicked while locked"
key "tap q"; key "tap w"; key "tap Tab"; sleep .2; glog "q w tab go to the game" 8; shot 4-keys
echo "--- fullscreen"; key "tap F11"; sleep 2.5; clients; glog "after F11" 6; shot 5-fs
ptr "rel 200 0\nsleep 30\nrel 0 100\nsleep 30\nrel 100 0"; sleep .3; glog "moved in fullscreen"; click; key "tap e"; sleep .2; glog "click and e in fullscreen"; shot 6-fs-moved
key "tap F11"; sleep 2.5; clients; glog "after F11 back" 6; shot 7-back
ptr "rel 80 0\nsleep 30\nrel 80 0"; sleep .3; glog "moved after coming back"; key "tap r"; sleep .3; ptr "rel 60 0"; sleep .2; glog "unlocked"
key "down Super_L\ntap Escape\nup Super_L"; sleep .4; shot 8-stopped
n=$(grep -c '^motion' "$LOG"); ptr "rel 50 0\nsleep 30\nrel 50 0"; sleep .3; echo "--- stopped using: game got $(( $(grep -c '^motion' "$LOG") - n )) motion lines (want 0)"
echo "--- a game that starts fullscreen and locked, from the room"
LOG2=$OUT/game2.log; : > "$LOG2"
"$R" run env FAKEGAME_LOG="$LOG2" "$stage/fakegame" --fullscreen --relative; sleep 4; clients; shot 8b-launched
ptr "rel 200 0\nsleep 30\nrel 100 0"; sleep .3; key "tap w"; click; sleep .3; grep -v '^motion' "$LOG2" | tail -6; echo "  motion lines: $(grep -c '^motion' "$LOG2")"; shot 8c-launched-moved
key "down Super_L\ntap f\nup Super_L"; sleep 2.5; echo "--- Super F left fullscreen:"; clients; grep -v '^motion' "$LOG2" | tail -3; shot 8d-out
key "down Super_L\ntap f\nup Super_L"; sleep 2.5; echo "--- Super F went back:"; clients; shot 8e-in
key "down Super_L\ntap Escape\nup Super_L"; sleep 2.5; echo "--- Super Esc left it:"; clients; shot 8f-esc
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 1.5; echo "closed: $(alive)"; shot 9-closed; clients
