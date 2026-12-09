#!/usr/bin/env bash
# Opens UDP 47373 in saturn's Oracle network security group, so players outside the tailnet can reach the relay.
# Adds this one rule and changes nothing else. Undo it with: oci network nsg rules remove --nsg-id <nsg> --security-rule-ids '["<id it prints>"]'
set -euo pipefail
ssh -o BatchMode=yes ubuntu@saturn bash -s <<'REMOTE'
export PATH=$HOME/bin:$PATH
NSG=ocid1.networksecuritygroup.oc1.uk-london-1.aaaaaaaae6ysi5b3ffksfrpwj4qwvkb2ghwc4oz4hynotlxk6s2gwzda4gfq
cat > /tmp/o3d-rule.json <<'J'
[{"direction":"INGRESS","protocol":"17","source":"0.0.0.0/0","sourceType":"CIDR_BLOCK","isStateless":false,"description":"Opal 3D relay","udpOptions":{"destinationPortRange":{"min":47373,"max":47373}}}]
J
oci network nsg rules add --nsg-id "$NSG" --security-rules file:///tmp/o3d-rule.json
rm -f /tmp/o3d-rule.json
REMOTE
