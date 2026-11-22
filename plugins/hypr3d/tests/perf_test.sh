#!/usr/bin/env bash
# Times each action in the room: the worst frame while it happens. Offscreen. Usage: perf_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
rig_up
"$R" run foot; sleep .5
"$R" run env POPUP_LOG=/dev/null "$here/popup_client.py"; sleep 1
worst() { "$R" eval "local s=hl.plugin.hypr3d.stats(); local f=io.open('$OUT/w','w'); f:write(string.format('%5.0f ms | capture %5.1f service %5.1f update %5.1f avg %5.2f gpu %4.1f probes %d', s.worst_frame_ms, s.worst_capture_ms, s.worst_service_ms, s.worst_update_ms, s.update_ms, s.gpu_ms, s.probes_done)); f:close()" >/dev/null; cat "$OUT/w"; }
act() { worst >/dev/null; sleep .3; worst >/dev/null; eval "$2"; sleep "${3:-1.5}"; printf '%-30s %s\n' "$1" "$(worst)"; }
tele() { "$R" eval "hl.plugin.hypr3d.teleport({$1}, ${2:-0}, 0)" >/dev/null; }
S=$(date +%s%N); "$R" eval 'hl.plugin.hypr3d.open()' >/dev/null; sleep 1; printf '%-30s %s\n' "open, first second" "$(worst)"; sleep 8; printf '%-30s %s\n' "open, settling" "$(worst)"
act "idle in the hub" ':' 2
act "walk 2 s" 'key "down w"; sleep 2; key "up w"' .3
act "go to office" 'tele "0,1.62,-22"' 2
act "go to quarters" 'tele "66,1.62,-40"' 2
act "go to my room" 'tele "66,1.62,-70"' 2
act "go to docks" 'tele "100,1.62,20" 180' 2
act "go to cargo" 'tele "131,1.62,-40"' 2
act "go to reactor" 'tele "131,-14.4,-40"' 2
act "go to bridge" 'tele "19,11,-14"' 2
act "go to lab (props float)" 'tele "24,2,24"' 3
act "idle in the lab" ':' 3
act "back to hub" 'tele "0,1.62,5"' 2
act "Tab, first time" 'key "tap Tab"' 1.5
act "Tab closed" 'key "tap Tab"' 1
act "Tab, second time" 'key "tap Tab"' 1.5
act "Tab closed" 'key "tap Tab"' 1
act "watch, first time" 'key "down q"; sleep 1; key "up q"' .6
act "watch, second time" 'key "down q"; sleep 1; key "up q"' .6
act "capsule rises" 'tele "0,1.62,2.7" 180' 2
act "capsule sinks" 'tele "0,1.62,8"' 2
act "room close" '"$R" eval "hl.plugin.hypr3d.close()" >/dev/null' 1.5
echo "result: $(alive)"
