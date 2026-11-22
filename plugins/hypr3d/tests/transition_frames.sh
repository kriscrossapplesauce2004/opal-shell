#!/usr/bin/env bash
# Frames of entering and leaving the room, for looking at the transition. Offscreen. Usage: transition_frames.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
rig_up
"$R" run foot; sleep .5
"$R" run foot; sleep 1.5
shot 00-desktop
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 9
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 3
S=$(date +%s%N)
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null
for i in 01 02 03 04 05 06 07 08; do shot in-$i; echo "in-$i $(( ($(date +%s%N)-S)/1000000 )) ms"; done
sleep 3
S=$(date +%s%N)
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null
for i in 01 02 03 04 05 06 07 08; do shot out-$i; echo "out-$i $(( ($(date +%s%N)-S)/1000000 )) ms"; done
echo "result: $(alive)"
# Landing: after a round trip every window is back on the same rectangle, and the picture matches the desktop.
geo() { "$R" ctl -j clients | python3 -c "
import json,sys
print(sorted((c['at'],c['size']) for c in json.load(sys.stdin)))"; }
sleep 1.5; before=$(geo); shot land-a
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 3; shot rest-room
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2.5; after=$(geo); shot land-b
[[ $before == "$after" ]] && echo "windows back in place" || { echo "WINDOWS MOVED"; echo "$before"; echo "$after"; }
python3 -c "
import sys
from PIL import Image, ImageChops, ImageStat
a, b = (Image.open(f).convert('L').crop((0, 60, 1920, 1080)) for f in sys.argv[1:3])
print('difference from the desktop:', round(ImageStat.Stat(ImageChops.difference(a, b)).mean[0], 2))" "$OUT/land-a.png" "$OUT/land-b.png"
# Changing your mind: turn back mid-flight, both ways, many times.
for i in 1 2 3 4; do
    "$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep .25
    "$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep .2
done
sleep 1.5; echo "turned back 4 times: $(alive), $( [[ $(geo) == "$before" ]] && echo 'windows in place' || echo 'WINDOWS MOVED')"
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 2; "$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 1.5; echo "final: $(alive)"
