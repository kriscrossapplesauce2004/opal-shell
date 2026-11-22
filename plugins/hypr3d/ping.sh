#!/usr/bin/env bash
# Sends the player a message. In the room it comes up on their watch; anywhere else it is an ordinary notification.
# Usage: plugins/hypr3d/ping.sh "message"
set -euo pipefail
text=${1:?a message}
state=$(mktemp)
trap 'rm -f "$state"' EXIT
hyprctl eval "local h=hl.plugin and hl.plugin.hypr3d; local f=io.open('$state','w'); f:write(tostring(h and h.ping and h.active())); f:close()" >/dev/null
if [[ $(cat "$state") == true ]]; then
    lua=${text//\\/\\\\}; lua=${lua//\"/\\\"}
    hyprctl eval "hl.plugin.hypr3d.ping(\"$lua\")" >/dev/null
else
    notify-send "Claude" "$text"
fi
