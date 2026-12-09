#!/usr/bin/env bash
# Two offscreen copies of Hypr3D in one station through the real helper, plus an intruder with the wrong key. Usage: two_players_test.sh OUT_DIR
set -uo pipefail
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
R=$here/rig.sh; OUT=$1; mkdir -p "$OUT"
NET=$here/../net/target/release/opal3d-net
cache=${XDG_CACHE_HOME:-$HOME/.cache}/opal
export OPAL_3D_WORLDS=${OPAL_3D_WORLDS:-$cache/hypr3d-dev-worlds/}
a=$cache/hypr3d-rig-a; b=$cache/hypr3d-rig-b; mkdir -p "$a" "$b"
sa=$XDG_RUNTIME_DIR/h3d-test-a.sock; sb=$XDG_RUNTIME_DIR/h3d-test-b.sock; sc=$XDG_RUNTIME_DIR/h3d-test-c.sock
for d in "$a" "$b"; do cat > "$d/test.lua" <<LUA
package.path = "$here/../lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
done
ra() { H3D_RIG_STATE=$a "$R" "$@"; }
rb() { H3D_RIG_STATE=$b "$R" "$@"; }
pids=()
cleanup() { kill "${pids[@]}" 2>/dev/null; ra stop >/dev/null 2>&1; rb stop >/dev/null 2>&1; rm -f "$sa" "$sb" "$sc" "$sa.plugin" "$sb.plugin"; }
trap cleanup EXIT
n0=$(ls "$HOME/.cache/hyprland" | wc -l)
ra start >/dev/null || exit 1; rb start >/dev/null || exit 1
for r in ra rb; do $r eval 'hl.monitor({ output = "WAYLAND-1", mode = "1920x1080@60", position = "0x0", scale = 1 })' >/dev/null; $r eval 'hl.plugin.hypr3d.open()' >/dev/null; done
"$NET" host --socket "$sa" --name Ada --port 47399 --address 127.0.0.1 > "$a/link.txt" & pids+=($!)
sleep 0.4; link=$(cat "$a/link.txt"); echo "link looks like: ${link%%#*}#<key>"
"$NET" join "$link" --socket "$sb" --name Bo & pids+=($!)
# The intruder knows the address but not the key.
"$NET" join "${link%%#*}#$(printf 'ab%.0s' {1..32})" --socket "$sc" --name Intruder & pids+=($!)
sleep 11
ra eval "hl.plugin.hypr3d.net('$sa')" >/dev/null; rb eval "hl.plugin.hypr3d.net('$sb')" >/dev/null
ra eval 'hl.plugin.hypr3d.teleport({0, 1.62, 3.5}, 0, 0)' >/dev/null
rb eval 'hl.plugin.hypr3d.teleport({0.8, 1.62, 0.5}, 180, 0)' >/dev/null
sleep 2
ra shot "$OUT/a-sees-b.png"; rb shot "$OUT/b-sees-a.png"
list() { local d=$1 r=$2; rm -f "$d/p.txt"; $r eval "local f=io.open('$d/p.txt','w'); for _,p in ipairs(hl.plugin.hypr3d.players()) do f:write(p.name,' at ',string.format('%.2f %.2f %.2f',p.x,p.y,p.z),'; ') end f:close()" >/dev/null; sleep 0.2; cat "$d/p.txt"; echo; }
echo "A sees: $(list "$a" ra)"; echo "B sees: $(list "$b" rb)"
rb eval 'hl.plugin.hypr3d.teleport({-1.5, 1.62, 1.0}, 150, 0)' >/dev/null; sleep 1
echo "after B moved, A sees: $(list "$a" ra)"; ra shot "$OUT/a-sees-b-moved.png"
kill "${pids[1]}" 2>/dev/null; sleep 7
echo "after B quit and the timeout, A sees: $(list "$a" ra)"
[[ $(ls "$HOME/.cache/hyprland" | wc -l) == "$n0" ]] && echo "no crash" || echo CRASHED
