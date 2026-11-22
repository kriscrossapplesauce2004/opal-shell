#!/usr/bin/env bash
# Rehearses activate.sh in the rig: open and close the room, unload, load, reload, three times. Offscreen.
set -uo pipefail
OUT=${1:-/tmp}; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
rig_up
"$R" run foot; sleep .5
open_room 5; "$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2
for i in 1 2 3; do
    "$R" ctl plugin unload "$stage/hypr3d.so"; sleep .5; echo "unloaded $i: $(alive)"
    "$R" ctl plugin load "$stage/hypr3d.so"; sleep .5; echo "loaded $i: $(alive)"
    "$R" ctl reload >/dev/null; sleep 1; echo "reloaded $i: $(alive)"
    open_room 4; echo "opened $i: $(alive)"; "$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2; echo "closed $i: $(alive)"
done
