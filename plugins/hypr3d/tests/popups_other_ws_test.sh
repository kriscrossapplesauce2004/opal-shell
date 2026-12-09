#!/usr/bin/env bash
# A menu in an app that lives on another workspace, used from the room. Offscreen. Usage: popups_other_ws_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
LOG=$OUT/popup.log; : > "$LOG"
rig_up
# A neighbour stands in the room next to the app, and covers the corner where its menu opens.
"$R" run foot; sleep .5
"$R" eval 'hl.dispatch(hl.dsp.focus({ workspace = "2" }))' >/dev/null; sleep .3
"$R" run env POPUP_LOG="$LOG" "$here/popup_client.py"; sleep 1.5
"$R" eval 'hl.dispatch(hl.dsp.focus({ workspace = "1" }))' >/dev/null; sleep .4
open_room
face popup 2.5
shot 1-aim; click; echo "using: $(alive)"; shot 2-using
"$R" ctl -j monitors | grep -E 'activeWorkspace' -A1 | head -2
click 0.8; echo "--- opened:"; cat "$LOG"; shot 3-menu
ptr "rel -590 272"; sleep .4; shot 4-hover
click 0.5; echo "--- chose:"; cat "$LOG"; shot 5-chosen
echo "result: $(alive)"
