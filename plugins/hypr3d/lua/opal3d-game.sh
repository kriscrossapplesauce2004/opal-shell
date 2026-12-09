#!/bin/sh
# Starts and stops the network helper, and handles invite links. It runs as its own program, because the world's script
# runs inside the compositor. A link from the clipboard is used only after it matches the exact shape of a link.
# Usage: opal3d-game.sh host|join|newlink|copy|peek SOCKET LINK_FILE IDENTITY RELAY_FILE NAME_FILE NET_BINARY CLIP_FILE
action=$1 sock=$2 link=$3 identity=$4 relay=$5 name_file=$6 net=$7 clip=$8
pid_file="$sock.pid"

is_link() {
    printf '%s' "$1" | grep -Eq '^opal3d://[A-Za-z0-9.:_-]+(/[0-9a-f]{32})?#[0-9a-f]{64}$'
}

stop_helper() {
    [ -f "$pid_file" ] || return 0
    pid=$(cat "$pid_file")
    rm -f "$pid_file"
    case $pid in ''|*[!0-9]*) return 0 ;; esac
    # Only ever signal our own helper, never whatever now has that number.
    grep -q opal3d-net "/proc/$pid/cmdline" 2>/dev/null || return 0
    kill "$pid" 2>/dev/null
    n=0
    while kill -0 "$pid" 2>/dev/null && [ "$n" -lt 30 ]; do
        sleep 0.05
        n=$((n + 1))
    done
}

player_name() {
    head -c 24 "$name_file" 2>/dev/null | tr -d '\n'
}

host() {
    stop_helper
    rm -f "$link"
    if [ -s "$relay" ]; then
        setsid "$net" host --socket "$sock" --name "$(player_name)" --identity "$identity" --link-file "$link" --relay-file "$relay" --voice >/dev/null 2>&1 &
    else
        setsid "$net" host --socket "$sock" --name "$(player_name)" --identity "$identity" --link-file "$link" --voice >/dev/null 2>&1 &
    fi
    echo $! > "$pid_file"
    n=0
    while [ ! -s "$link" ] && [ "$n" -lt 60 ]; do
        sleep 0.05
        n=$((n + 1))
    done
    [ -s "$link" ] && wl-copy < "$link"
}

case $action in
    host) host ;;
    newlink)
        stop_helper
        rm -f "$identity"
        host
        ;;
    copy) [ -s "$link" ] && wl-copy < "$link" ;;
    join)
        found=$(wl-paste -n 2>/dev/null | head -c 300)
        is_link "$found" || exit 1
        stop_helper
        setsid "$net" join "$found" --socket "$sock" --name "$(player_name)" --voice >/dev/null 2>&1 &
        echo $! > "$pid_file"
        ;;
    peek)
        found=$(wl-paste -n 2>/dev/null | head -c 300)
        if is_link "$found"; then echo 1 > "$clip.tmp"; else echo 0 > "$clip.tmp"; fi
        mv -f "$clip.tmp" "$clip"
        ;;
esac
