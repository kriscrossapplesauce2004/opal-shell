#!/usr/bin/env bash
# Opal game mode in a nested Hyprland window, from the working tree. It shows this computer's real library.
# The nested shell has its own state folder, its own DBus session and its own Quickshell instance, so the live shell is not changed.
# Play starts the real game, and Steam shows it on the live desktop.
set -euo pipefail
source_dir=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../src" && pwd)
state=${OPAL_NESTED_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/opal/nested-console}
mkdir -p "$state"
python3 - "$HOME/.local/state/opal/preferences.json" "$state/preferences.json" <<'PY'
import json, pathlib, sys
source = json.loads(pathlib.Path(sys.argv[1]).read_text())
keys = ('palette', 'light', 'dynamicColors', 'dynamicPalette', 'colorScheme', 'glass', 'look', 'lookEdges', 'lookShadows', 'lookSurfaces', 'lookBlur', 'iconStyle',
        'gamePins', 'gameProfiles', 'gameProfileNext', 'consoleWidgets', 'controllerLayout', 'quickAccessGuide', 'aiEnabled')
prefs = {k: source[k] for k in keys if k in source}
prefs.update(mode='console', linkEnabled=False, themeExport=[], onboarded=True)
pathlib.Path(sys.argv[2]).write_text(json.dumps(prefs, indent=1))
PY
cp -n "$HOME/.local/state/opal/games.json" "$state/games.json" 2>/dev/null || true
icon_theme=${QS_ICON_THEME:-$(gsettings get org.gnome.desktop.interface icon-theme 2>/dev/null | tr -d "'" || true)}
cat > "$state/hyprland.lua" <<EOF
hl.monitor({ output = "WAYLAND-1", mode = "${OPAL_NESTED_SIZE:-1600x900}", position = "0x0", scale = 1 })
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })
hl.config({
    decoration = { blur = { enabled = true, size = 6, passes = 2 } },
    cursor = { no_warps = true },
    misc = { disable_hyprland_logo = true, disable_splash_rendering = true },
})
hl.on("hyprland.start", function()
    -- Services started on the private bus must draw in this window, not on the live screen.
    hl.exec_cmd("dbus-update-activation-environment WAYLAND_DISPLAY")
    hl.exec_cmd("env OPAL_STATE_DIR='$state' OPAL_NESTED=1 QS_ICON_THEME='${icon_theme}' quickshell -n -p '$source_dir/shell.qml' > '$state/shell.log' 2>&1")
end)
EOF
exec env -u HYPRLAND_INSTANCE_SIGNATURE dbus-run-session -- Hyprland -c "$state/hyprland.lua" > "$state/hyprland.out" 2>&1
