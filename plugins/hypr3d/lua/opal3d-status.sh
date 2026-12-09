#!/bin/sh
# Runs for as long as the room is open: keeps the shell's bar away, and writes what the panels and the watch show to one small file.
# It is its own program, so the compositor never waits on any of this.
# Usage: opal3d-status.sh OUT_FILE SHELL_PATH OPEN_FLAG
out=$1; shell=$2; flag=$3; tmp=$out.$$
socket=${XDG_RUNTIME_DIR:-/tmp}/hypr/${HYPRLAND_INSTANCE_SIGNATURE:-x}/.socket.sock
while [ -e "$flag" ] && [ -S "$socket" ]; do
    {
        wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>/dev/null | awk '{ print "volume=" $2; print "muted=" ($3 == "[MUTED]" ? 1 : 0) }'
        if state=$(timeout 1 playerctl status 2>/dev/null); then
            [ "$state" = Playing ] && echo playing=1 || echo playing=0
            echo "title=$(timeout 1 playerctl metadata title 2>/dev/null | tr -d '\n')"
            echo "artist=$(timeout 1 playerctl metadata artist 2>/dev/null | tr -d '\n')"
        fi
        # The answer is the last line. The lines before it are the shell's own log.
        echo "unread=$(timeout 1 quickshell ipc -p "$shell" call opal unread 2>/dev/null | tail -n 1 | tr -dc 0-9)"
    } > "$tmp"
    mv -f "$tmp" "$out"
    timeout 1 quickshell ipc -p "$shell" call opal immersive true >/dev/null 2>&1
    sleep 2
done
rm -f "$tmp" "$flag"
