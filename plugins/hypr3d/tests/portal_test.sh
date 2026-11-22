#!/usr/bin/env bash
# The portal gun with real keys: places two portals, walks through one, and checks the player comes out of the other
# still standing on a floor. Usage: portal_test.sh OUT_DIR
set -uo pipefail
OUT=$1; mkdir -p "$OUT"
source "$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
rig_up
trap rig_down EXIT INT TERM
fails=0
want() { [[ $2 == "$3" ]] && echo "ok    $1: $2" || { echo "FAIL  $1: $2 (want $3)"; fails=$((fails + 1)); }; }
open_room 50
want "the room opened" "$(alive)" alive

read_lua() { rm -f "$OUT/r"; "$R" eval "$1" >/dev/null; sleep 0.3; cat "$OUT/r" 2>/dev/null; }
# Looks around from a few spots until both portals land on two different walls.
placed=$(read_lua "
local h = hl.plugin.hypr3d
h.gun(true)
local function count(which)
    local n = 0
    for _, p in ipairs(h.portals()) do if p.which == which then n = n + 1 end end
    return n
end
for _, spot in ipairs({ {0, 1.62, 0}, {0, 1.62, -25}, {26, 1.62, 0} }) do
    for yaw = 0, 345, 15 do
        h.teleport(spot, yaw, 0)
        if count(0) == 0 then h.fire(0) elseif count(1) == 0 then
            local a = h.portals()[1]
            local sx, sz = math.sin(math.rad(yaw)), -math.cos(math.rad(yaw))
            if sx * a.nx + sz * a.nz > 0.5 then h.fire(1) end
        end
    end
    if count(0) == 1 and count(1) == 1 then break end
end
local f = io.open('$OUT/r', 'w')
f:write(#h.portals())
f:close()")
want "two portals placed" "$placed" 2

# Faces the first portal from a few metres back. Both views go in the report for a look.
"$R" eval "
local h = hl.plugin.hypr3d
for _, p in ipairs(h.portals()) do
    if p.which == 0 then h.teleport({p.x + p.nx * 2.6, 1.62, p.z + p.nz * 2.6}, math.deg(math.atan(-p.nx, p.nz)), 0) end
end" >/dev/null
sleep 1.5
shot before
"$R" stats | cut -c1-300 > "$OUT/stats.txt"

key "down w\nsleep 2200\nup w"; sleep 0.6
shot after
result=$(read_lua "
local h = hl.plugin.hypr3d
local me, a, b = h.player()
for _, p in ipairs(h.portals()) do
    if p.which == 0 then a = p else b = p end
end
local function near(p) return math.sqrt((me.x - p.x) ^ 2 + (me.z - p.z) ^ 2) end
local front = (me.x - b.x) * b.nx + (me.z - b.z) * b.nz
local f = io.open('$OUT/r', 'w')
f:write(near(b) < near(a) and front > 0 and 'through' or string.format('stayed a=%.1f b=%.1f front=%.1f', near(a), near(b), front))
f:close()")
want "walked out of the other portal" "$result" through
sleep 1.5
floor=$(read_lua "local f = io.open('$OUT/r', 'w'); f:write(math.abs(hl.plugin.hypr3d.player().y - 1.62) < 0.5 and 'standing' or ('at ' .. hl.plugin.hypr3d.player().y)); f:close()")
want "still on a floor afterwards" "$floor" standing

# Taking them down works too.
"$R" eval "hl.plugin.hypr3d.teleport({0, 1.62, 3}, 0, 0)" >/dev/null; sleep 0.3
key "tap r"; sleep 0.4
gone=$(read_lua "local f = io.open('$OUT/r', 'w'); f:write(#hl.plugin.hypr3d.portals()); f:close()")
want "R takes both down" "$gone" 0
"$R" eval 'hl.plugin.hypr3d.close()' >/dev/null; sleep 2
want "the session survived" "$(alive)" alive
echo "failures: $fails"
