#!/usr/bin/env bash
# Builds the relay on the server and runs it as a locked-down service. Usage: deploy.sh [ssh-target]
# The token stays on this machine and the server, and is passed over ssh on stdin, never on a command line.
set -euo pipefail
target=${1:-ubuntu@saturn}
public=${OPAL3D_RELAY_ADDRESS:-130.162.170.207:47373}
here=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
config=${XDG_CONFIG_HOME:-$HOME/.config}/opal/hypr3d-relay
mkdir -p "$(dirname "$config")"
if [[ ! -s $config ]]; then
    (umask 077; printf '%s %s\n' "$public" "$(od -An -tx1 -N32 /dev/urandom | tr -d ' \n')" > "$config")
fi
token=$(awk '{print $2}' "$config")

tar -C "$here" --exclude=target -cf - Cargo.toml Cargo.lock src opal3d-relay.service | ssh -o BatchMode=yes "$target" 'bash -c "mkdir -p ~/opal3d-relay-src && tar -xf - -C ~/opal3d-relay-src"'
printf '%s\n' "$token" | ssh -o BatchMode=yes "$target" 'bash -c "
set -e
read -r token
cd ~/opal3d-relay-src
cargo build --release --locked 2>&1 | tail -1
sudo -n install -m 0755 target/release/opal3d-relay /usr/local/bin/opal3d-relay
sudo -n install -d -m 0700 /etc/opal3d-relay
printf \"%s\n\" \"\$token\" | sudo -n tee /etc/opal3d-relay/token >/dev/null
sudo -n chmod 0600 /etc/opal3d-relay/token
sudo -n install -m 0644 opal3d-relay.service /etc/systemd/system/opal3d-relay.service
sudo -n systemctl daemon-reload
sudo -n systemctl enable opal3d-relay >/dev/null 2>&1
sudo -n systemctl restart opal3d-relay
sleep 1
systemctl is-active opal3d-relay
"'
echo "Relay config for hosting: $config"
