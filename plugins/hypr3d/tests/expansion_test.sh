#!/usr/bin/env bash
# Tours the expansion and rides the tram and a lift with real clicks. Offscreen. Usage: expansion_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
rig_up
open_room 8
echo "opened: $(alive)"
stats() { "$R" eval "local p=hl.plugin.hypr3d.player(); local f=io.open('$OUT/pos','w'); f:write(string.format('%.1f %.1f %.1f',p.x,p.y,p.z)); f:close()" >/dev/null; cat "$OUT/pos"; echo; }
H3D_TOUR_WAIT=${H3D_TOUR_WAIT:-1.0} "$R" tour "$OUT/tour.png" \
    "60 1.62 -16 -90 2" "66 1.62 -30 0 0" "66 1.62 -74 0 -4" "100 7 2 180 -8" \
    "131 1.62 -27 0 8" "131 -14.4 -38 0 8" "19 11 -14 0 0" "0 1.62 3.8 0 -3"
echo "toured: $(alive)"
# The capsule: walk up to the Office hatch, watch it rise, step in, choose the Cargo stop.
"$R" eval 'hl.plugin.hypr3d.teleport({8, 1.62, -25}, 180, -5)' >/dev/null; sleep .5; shot p0-hatch
"$R" eval 'hl.plugin.hypr3d.teleport({8, 1.62, -23.2}, 180, -5)' >/dev/null; sleep .4; shot p1-rising
sleep 1; shot p2-open; echo "capsule up: $(alive)"
"$R" eval 'hl.plugin.hypr3d.teleport({8, 1.62, -20.5}, 180, 0)' >/dev/null; sleep .5; shot p3-inside
"$R" eval 'hl.plugin.hypr3d.teleport({8, 1.62, -20.5}, 180, -12.5)' >/dev/null; sleep .4; shot p4-aim
click .3; shot p5-closing; stats; sleep 1; shot p6-going; stats; sleep 2; shot p7-travel; stats; sleep 2.5; shot p8-arrived; stats; echo "ride: $(alive)"
key "down s"; sleep 1.2; key "up s"; stats; shot p9-stepped-out; echo "walks after the ride: $(alive)"
# The gravity panel by the lab door, clicked for real. Things in the room float until it is pressed.
"$R" eval 'hl.plugin.hypr3d.teleport({22.1, 2.4, 17.8}, -17, -23.5)' >/dev/null; sleep 2; echo "floating after 2 s: $(stats)"; shot g1-float
"$R" eval 'hl.plugin.hypr3d.teleport({24, 6, 28}, 0, 0)' >/dev/null; sleep 1; shot g0-room
"$R" eval 'hl.plugin.hypr3d.teleport({22.1, 2.4, 17.8}, -17, -23.5)' >/dev/null; sleep .5
click .25; shot g2-low; click .25; shot g3-normal; sleep 2; echo "after two presses, fell to: $(stats)"; shot g4-fell
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 1.5; echo "closed: $(alive)"
