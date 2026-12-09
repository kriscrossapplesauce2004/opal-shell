#!/usr/bin/env bash
# Builds Opal's copy of Hypr3D and installs it to Opal's plugin folder. Opal loads it on the next config reload.
# Usage: plugins/hypr3d/build.sh [--remove | --stage DIR]
# --stage puts the build in DIR and does not change the installed plugin. Use it for offscreen tests.
set -euo pipefail

# Third-party sources come from this upstream commit. Opal's plugin source starts from the same commit.
commit=9301dcf6d0625daf632d5be04f2a3cefabec1769
root=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
plugin_dir="${OPAL_PLUGIN_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/opal/plugins}"
cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}/opal/hypr3d-build"
upstream="$cache_dir/upstream"
stage=""

if [[ ${1:-} == --remove ]]; then
    rm -f -- "$plugin_dir/hypr3d.so"
    echo "Removed Hypr3D. Run 'hyprctl reload' to unload it."
    exit 0
fi
if [[ ${1:-} == --stage ]]; then
    stage=${2:?--stage needs a directory}
fi

[[ -f /usr/include/hyprland/src/desktop/view/window/Window.hpp ]] || { echo "This Hypr3D source needs the Hyprland 0.57 headers." >&2; exit 1; }

mkdir -p "$upstream"
if [[ $(git -C "$upstream" rev-parse HEAD 2>/dev/null) != "$commit" ]]; then
    git -C "$upstream" init -q
    git -C "$upstream" fetch -q --depth 1 https://github.com/samine825/Hypr3D.git "$commit"
    git -C "$upstream" checkout -q --force "$commit"
fi
cmake -S "$root" -B "$cache_dir/build" -DHYPRLAND_HEADERS=/usr -DH3D_THIRD_PARTY="$upstream/third_party" >/dev/null
cmake --build "$cache_dir/build" -j"${H3D_JOBS:-6}" >/dev/null

target=${stage:-$plugin_dir}
mkdir -p "$target"
# The world loader sits beside the worlds, so the config does not depend on this checkout.
# A staged build leaves it alone, because the running plugin may not understand a newer loader.
if [[ -z $stage ]]; then
    data_dir="${XDG_DATA_HOME:-$HOME/.local/share}/opal/hypr3d"
    mkdir -p "$data_dir/lua"
    install -m 0644 "$root/lua/opal3d.lua" "$data_dir/lua/opal3d.lua"
    install -m 0755 "$root/lua/opal3d-status.sh" "$data_dir/lua/opal3d-status.sh"
    install -m 0755 "$root/ping.sh" "$data_dir/lua/ping.sh"
    install -m 0755 "$root/lua/opal3d-game.sh" "$data_dir/lua/opal3d-game.sh"
    if command -v cargo >/dev/null; then
        cargo build --release --locked --quiet --manifest-path "$root/net/Cargo.toml"
        install -m 0755 "$root/net/target/release/opal3d-net" "$data_dir/lua/opal3d-net"
    fi
fi
install -m 0644 "$cache_dir/build/hypr3d.so" "$target/hypr3d.so.tmp"
mv -- "$target/hypr3d.so.tmp" "$target/hypr3d.so"
echo "Installed Hypr3D to $target/hypr3d.so"
