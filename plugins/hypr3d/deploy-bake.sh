#!/usr/bin/env bash
# Installs the baked station once the bake is done, if the safety tests pass. Nothing changes in the running session:
# run plugins/hypr3d/activate.sh or log in again to get it. The old world stays where it is, as the fallback.
#   deploy-bake.sh freeze   copies the code as it stands now. This is the code that gets tested and installed.
#   deploy-bake.sh arm      starts waiting for the bake, as a user service.
#   deploy-bake.sh status   says where things stand.
#   deploy-bake.sh run      does it now. The service calls this.
set -uo pipefail
work=${HOME}/.cache/opal/hypr3d-work
repo=$(CDPATH= cd -- "$(dirname -- "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)
frozen=$work/deploy-src
cache=$work/deploy-cache
stage=$work/deploy-stage
baked_root=$HOME/.cache/opal/hypr3d-dev-worlds
baked=$baked_root/station
log=$work/logs/deploy.log
bake_log=$work/logs/bake.log
live_worlds=$HOME/.local/share/opal/hypr3d/worlds
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}

say() { echo "$(date +%H:%M:%S) $*" | tee -a "$log"; }

# The live session's signature, found only here and only for this message. Rigs never see it.
tell_user() {
    local sig="" lock pid
    for lock in "$XDG_RUNTIME_DIR"/hypr/*/hyprland.lock; do
        pid=$(head -1 "$lock" 2>/dev/null)
        [[ -n $pid && -d /proc/$pid ]] && sig=$(basename "$(dirname "$lock")")
    done
    DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus HYPRLAND_INSTANCE_SIGNATURE=$sig "$repo/ping.sh" "$1" >>"$log" 2>&1 ||
        DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus notify-send "Opal 3D" "$1" >>"$log" 2>&1
}

stop_here() {
    say "STOPPED: $1. Nothing was installed."
    tell_user "The new station finished baking but was not installed: $1. Details are in $log"
    exit 1
}

freeze() {
    mkdir -p "$frozen/plugins" "$cache/opal/hypr3d-build"
    rsync -a --delete --exclude target --exclude '__pycache__' "$repo/" "$frozen/plugins/hypr3d.new/"
    rm -rf "$frozen/plugins/hypr3d"
    mv "$frozen/plugins/hypr3d.new" "$frozen/plugins/hypr3d"
    # Tests find the input tools and the Opal shell by relative path.
    ln -sfn "$repo/../../tools" "$frozen/tools"
    ln -sfn "$repo/../../src" "$frozen/src"
    echo "$(date '+%F %T')" > "$frozen/frozen-at"
    echo "Froze the code at $(cat "$frozen/frozen-at")."
}

# One test, under a time limit. It passes only if it finished, reported no failure and really ended alive.
gate() {
    local name=$1 limit=$2 must=$3; shift 3
    local out=$work/logs/deploy-$name.txt
    say "testing: $name"
    timeout --kill-after=20 "$limit" "$@" > "$out" 2>&1
    local code=$?
    if (( code != 0 )) || grep -Eq 'CRASHED|FAIL |THE LAUNCHER DID NOT OPEN' "$out" || ! grep -Fq -- "$must" "$out"; then
        tail -n 20 "$out" >> "$log"
        stop_here "the $name test failed"
    fi
    say "passed: $name"
}

run() {
    local here=$frozen/plugins/hypr3d
    [[ -f $frozen/frozen-at ]] || stop_here "no frozen code"
    say "start, using code frozen at $(cat "$frozen/frozen-at")"
    grep -q 'world written' "$bake_log" || stop_here "the bake did not finish"
    if grep -q Traceback "$bake_log"; then stop_here "the bake reported an error"; fi

    # The build has its own folder, so it can never collide with work in the source tree.
    if [[ ! -d $cache/opal/hypr3d-build/upstream ]]; then
        mkdir -p "$cache/opal/hypr3d-build"
        cp -a "$HOME/.cache/opal/hypr3d-build/upstream" "$cache/opal/hypr3d-build/upstream"
    fi
    say "building"
    XDG_CACHE_HOME=$cache H3D_JOBS=6 "$here/build.sh" --stage "$stage" >>"$log" 2>&1 || stop_here "the plugin did not build"
    cargo build --release --locked --quiet --manifest-path "$here/net/Cargo.toml" >>"$log" 2>&1 || stop_here "the network helper did not build"
    cargo build --release --locked --quiet --manifest-path "$here/net/relay/Cargo.toml" >>"$log" 2>&1 || stop_here "the relay did not build"
    gate network 120 "all good" python3 "$here/net/tests/e2e.py" "$here/net/target/release/opal3d-net" "$here/net/relay/target/release/opal3d-relay"

    say "shrinking textures"
    if [[ ! -f $baked/.shrunk ]]; then
        python3 "$here/worlds/shrink_textures.py" "$baked" >>"$log" 2>&1 || stop_here "the textures could not be shrunk"
        touch "$baked/.shrunk"
    fi

    export H3D_STAGE=$stage OPAL_3D_WORLDS=$baked_root/ H3D_PLUGIN=$stage/hypr3d.so
    local n0
    n0=$(ls "$HOME/.cache/hyprland" 2>/dev/null | wc -l)

    # Opening the world once works out its reflections and keeps them beside it.
    if [[ ! -s $baked/probes.cache || $baked/probes.cache -ot $baked/world.lua ]]; then
        rm -f "$baked/probes.cache"
        say "working out reflections"
        (
            export H3D_RIG_STATE=$work/deploy-rig
            mkdir -p "$H3D_RIG_STATE"
            cat > "$H3D_RIG_STATE/test.lua" <<LUA
package.path = "$here/lua/?.lua;" .. package.path
require("opal3d").load("station")
LUA
            trap '"$here/tests/rig.sh" stop >/dev/null 2>&1' EXIT INT TERM
            "$here/tests/rig.sh" start >/dev/null || exit 1
            "$here/tests/rig.sh" eval 'hl.plugin.hypr3d.open()' >/dev/null
            for _ in $(seq 240); do
                [[ -s $baked/probes.cache ]] && exit 0
                "$here/tests/rig.sh" status | grep -q running || exit 2
                sleep 10
            done
            exit 3
        ) >>"$log" 2>&1 || stop_here "the reflections could not be worked out"
    fi

    local out=$work/out/deploy; rm -rf "$out"; mkdir -p "$out"
    gate portal 300 "failures: 0" env H3D_RIG_STATE="$work/deploy-rig" "$here/tests/portal_test.sh" "$out/portal"
    gate real-shell 400 "failures: 0" "$here/tests/real_shell_test.sh" "$out/shell"
    gate monitor-open 400 "closed: alive" "$here/tests/monitor_open_test.sh" "$out/monitor" "$stage/hypr3d.so"
    local situation
    for situation in floating docked using; do
        gate "fullscreen-$situation" 300 "closed: alive" "$here/tests/fullscreen_test.sh" "$out/fs-$situation" "$stage/hypr3d.so" "$situation"
    done
    [[ $(ls "$HOME/.cache/hyprland" 2>/dev/null | wc -l) == "$n0" ]] || stop_here "Hyprland left a new crash report during the tests"
    unset H3D_STAGE OPAL_3D_WORLDS H3D_PLUGIN

    say "installing"
    local backup=$HOME/.local/state/opal/backups/hypr3d-deploy-$(date +%Y%m%d-%H%M%S)
    mkdir -p "$backup"
    cp -a "$HOME/.local/share/opal/plugins/hypr3d.so" "$HOME/.local/share/opal/hypr3d/lua" "$backup/" 2>>"$log"
    # Beside the old world, under a name only the new plugin looks for, so the running session reads the same files as ever.
    rm -rf "$live_worlds/station.next.tmp"
    cp -a "$baked" "$live_worlds/station.next.tmp" || stop_here "the world could not be copied"
    [[ -d $live_worlds/station.next ]] && mv "$live_worlds/station.next" "$backup/station.next"
    mv "$live_worlds/station.next.tmp" "$live_worlds/station.next"
    XDG_CACHE_HOME=$cache "$here/build.sh" >>"$log" 2>&1 || {
        rm -rf "$live_worlds/station.next"
        stop_here "the install step failed"
    }
    say "DONE. Backup in $backup. Waiting for activate.sh or a new login."
    tell_user "The new station is installed and passed its tests. To get it, leave the room and run plugins/hypr3d/activate.sh, or log in again."
}

watch_bake() {
    say "waiting for the bake"
    while :; do
        if grep -q 'world written' "$bake_log" 2>/dev/null; then
            exec "$frozen/plugins/hypr3d/deploy-bake.sh" run
        fi
        if ! systemctl --user is-active --quiet opal-bake; then
            sleep 20
            grep -q 'world written' "$bake_log" 2>/dev/null && continue
            stop_here "the bake stopped before it finished"
        fi
        sleep 60
    done
}

case ${1:-} in
    freeze) freeze ;;
    arm)
        [[ -f $frozen/frozen-at ]] || freeze
        # It runs from a copy that sits beside the frozen code, so edits in the source tree cannot reach it.
        systemd-run --user --unit=opal-bake-deploy --collect --property=MemoryMax=11G --setenv=PATH="$PATH" --setenv=HOME="$HOME" --setenv=XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" \
            "$frozen/plugins/hypr3d/deploy-bake.sh" watch
        ;;
    watch) watch_bake ;;
    run) run ;;
    status)
        systemctl --user is-active opal-bake-deploy || true
        echo "code frozen at: $(cat "$frozen/frozen-at" 2>/dev/null)"
        echo "rooms baked: $(grep -c '^baked' "$bake_log" 2>/dev/null) of 18"
        tail -n 5 "$log" 2>/dev/null
        ;;
    *) sed -n 2,8p "${BASH_SOURCE[0]}" >&2; exit 2 ;;
esac
