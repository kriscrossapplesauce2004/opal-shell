# Shared by the offscreen tests. Source it, then call rig_up. Needs OUT set.
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; T=$here/../../../tools
state=${H3D_RIG_STATE:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-rig}; mkdir -p "$state"
stage=${H3D_STAGE:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-dev}
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-dev-worlds/}
rig_up() {
    cat > "$state/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
    n0=$(ls "$HOME/.cache/hyprland" | wc -l)
    "$R" start >/dev/null || exit 1
    trap rig_down EXIT
    "$R" eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "'"${H3D_RIG_POS:-0x0}"'", scale = 1 })' >/dev/null
    sleep 0.8
    sig=$("$R" status | awk '{print $2}'); W=$(sed -n 2p "$XDG_RUNTIME_DIR/hypr/$sig/hyprland.lock")
    fifo=$(mktemp -u); mkfifo "$fifo"; exec 9<>"$fifo"
    WAYLAND_DISPLAY=$W "$T/vpointer/vpointer" <&9 >/dev/null 2>&1 &
    vp=$!
}
rig_down() {
    kill "$vp" 2>/dev/null; exec 9>&- ; rm -f "$fifo"
    "$R" stop >/dev/null 2>&1
}
key() { printf '%b\n' "$*" | WAYLAND_DISPLAY=$W "$T/vkey/vkey" >/dev/null 2>&1; }
ptr() { printf '%b\n' "$*" >&9; }
alive() { "$R" status | grep -q running && [[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo alive || echo CRASHED; }
open_room() { "$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep "${1:-6}"; }
# Stands in front of the first window whose class matches, at a distance, looking at its middle.
face() { "$R" eval "local h=hl.plugin.hypr3d; for _,e in ipairs(h.windows()) do if e.class:find('$1') then h.teleport({e.x+e.nx*${2:-2.5}, e.y+e.ny*${2:-2.5}, e.z+e.nz*${2:-2.5}}, math.deg(math.atan(-e.nx, e.nz)), math.deg(math.asin(-e.ny))) end end" >/dev/null; sleep 0.6; }
click() { ptr "down\nsleep 60\nup"; sleep "${1:-0.4}"; }
shot() { "$R" shot "$OUT/$1.png"; }
clients() { "$R" ctl -j clients | python3 -c "
import json,sys
for c in json.load(sys.stdin):
    print('   ',c['class'][:14].ljust(14),'ws',c['workspace']['id'],'at',c['at'],'size',c['size'],'floating',c['floating'],'fs',c['fullscreen'],'hidden',c['hidden'],'focus',c['focusHistoryID'])"; }
