#!/usr/bin/env bash
# Replaces the running Hypr3D with the installed build, without a new login. A crash here ends the desktop session, so save work first.
set -uo pipefail
plugin="${OPAL_PLUGIN_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/opal/plugins}/hypr3d.so"
[[ -f $plugin ]] || { echo "Hypr3D is not installed." >&2; exit 1; }
# In safe mode a reload replaces the user's config with the recovery config, so this must wait for a normal login.
if [[ -e "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/hypr/${HYPRLAND_INSTANCE_SIGNATURE:-}/recoverycfg.lua" ]]; then
    echo "Hyprland is in safe mode. Log out and in; the installed Hypr3D loads then." >&2
    exit 1
fi
hyprctl eval 'if hl.plugin and hl.plugin.hypr3d and hl.plugin.hypr3d.active() then hl.plugin.hypr3d.close() end' >/dev/null
sleep 1
hyprctl plugin unload "$plugin"
sleep 0.5
hyprctl plugin load "$plugin"
sleep 0.5
hyprctl reload
echo "Hypr3D is active. Press Super+F12."
