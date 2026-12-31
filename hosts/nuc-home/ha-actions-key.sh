#!/usr/bin/env bash
# OpenSSH %C is one argument: local IP/port, then remote IP/port. Trust the
# live tailnet identity, never a hostname, a reusable runner IP or a LAN peer.
set -euo pipefail
[[ $1 == emiller && $2 == ssh-ed25519 && $3 =~ ^[A-Za-z0-9+/]{68}$ ]] || exit 0
read -r local_ip port peer peer_port <<< "$4"
[[ $local_ip == 100.91.49.46 && $port == 22 && $peer =~ ^100\.[0-9]+\.[0-9]+\.[0-9]+$ && $peer_port =~ ^[0-9]+$ ]] || exit 0
name=$(timeout 5 tailscale whois --json "$peer:$peer_port" |
  jq -er --arg ip "$peer/32" '.Node | select(.Tags == ["tag:github-nuc-deploy"] and (.Addresses | index($ip) != null)) | .Name') || exit 0
[[ $name =~ ^ha-home-(custody|release|rollback|system|revert)-([0-9]+)\.cinnamon-rooster\.ts\.net\.$ ]] || exit 0
direction=${BASH_REMATCH[1]}
if [[ $direction == system || $direction == revert ]]; then
  direction+=" ${BASH_REMATCH[2]}"
fi
printf 'from="%s",restrict,command="%s %s" ssh-ed25519 %s\n' "$peer" "${command:?}" "$direction" "$3"
