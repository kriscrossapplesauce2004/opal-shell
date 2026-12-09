#!/usr/bin/env bash
# Films the 2D to 3D and 3D to 2D transitions with tiled windows, and checks that every window lands back on its tile. Offscreen.
# Usage: morph_test.sh OUT_DIR [SLOWMO]   SLOWMO stretches the transition (H3D_TRANSITION_SCALE) so the frames show the path.
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; OUT=$1; SLOW=${2:-1}; mkdir -p "$OUT"; rm -f "$OUT"/*.png
state=${H3D_RIG_STATE:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig}; mkdir -p "$state"
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-dev-worlds/}
export H3D_TRANSITION_SCALE=$SLOW
cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
"$R" start >/dev/null || exit 1
trap '"$R" stop >/dev/null 2>&1' EXIT
"$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null
sleep 1
sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
boxes() { "$R" ctl -j clients | python3 -c '
import json,sys
for c in sorted(json.load(sys.stdin), key=lambda c: c["address"]):
    print(c["address"][-6:], c["class"][:10].ljust(10), "ws", c["workspace"]["id"], "float" if c["floating"] else "tile ", c["at"], c["size"])'; }
burst() { local name=$1 n=$2 gap=$3; for i in $(seq -w 1 "$n"); do WAYLAND_DISPLAY=$W grim -s 0.5 "$OUT/$name-$i.png"; sleep "$gap"; done; }
for _ in 1 2 3; do "$R" run foot; sleep 0.8; done
sleep 1
boxes > "$OUT/before.txt"; cat "$OUT/before.txt"
WAYLAND_DISPLAY=$W grim -s 0.5 "$OUT/0-2d.png"
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null
burst enter 10 "$(python3 -c "print(0.04*$SLOW)")"
sleep $((3 + SLOW)); WAYLAND_DISPLAY=$W grim -s 0.5 "$OUT/1-room.png"; echo "in the room: $(alive)"
boxes > "$OUT/room.txt"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null
burst exit 10 "$(python3 -c "print(0.04*$SLOW)")"
sleep 1.5; WAYLAND_DISPLAY=$W grim -s 0.5 "$OUT/2-back.png"; echo "back in 2D: $(alive)"
boxes > "$OUT/after.txt"
echo "--- after"; cat "$OUT/after.txt"
if diff -q "$OUT/before.txt" "$OUT/after.txt" >/dev/null; then echo "TILES RESTORED"; else echo "TILES DIFFER"; diff "$OUT/before.txt" "$OUT/after.txt"; fi
# Also test opening a 4th window while inside 3D, docking on a monitor screen, exiting 3D, and unloading the plugin cleanly.
"$R" eval 'hl.plugin.hypr3d.open()' >/dev/null
sleep $((3 + SLOW))
"$R" eval 'hl.plugin.hypr3d.teleport({0, 1.36, -24.6}, 0, 0)' >/dev/null; sleep 0.3
"$R" eval 'hl.plugin.hypr3d.use()' >/dev/null; sleep 0.2
"$R" run foot; sleep 1.2
WAYLAND_DISPLAY=$W grim -s 0.5 "$OUT/3-monitor-dock.png"
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null
sleep $((3 + SLOW))
echo "--- after 4th window in 3D"; boxes
"$R" ctl plugin unload "${H3D_STAGE:-$HOME/.cache/opal/hypr3d-dev}/hypr3d.so" >/dev/null
sleep 0.5
echo "after plugin unload: $(alive)"
python3 - "$OUT" <<'PY'
import glob,sys
from PIL import Image
d=sys.argv[1]
for kind in ("enter","exit"):
    fs=sorted(glob.glob(f"{d}/{kind}-*.png"))
    if not fs: continue
    ims=[Image.open(f).convert("RGB") for f in fs]
    w,h=ims[0].size; cols=5; rows=(len(ims)+cols-1)//cols
    s=Image.new("RGB",(w*cols,h*rows))
    for i,im in enumerate(ims): s.paste(im,((i%cols)*w,(i//cols)*h))
    s.save(f"{d}/{kind}-sheet.png")
PY
