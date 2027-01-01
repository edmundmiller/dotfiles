#!/usr/bin/env bash
set -euo pipefail
[[ $1 == emiller && $2 == ssh-ed25519 && $3 =~ ^[A-Za-z0-9+/]{68}$ ]] || exit 0
read -r local_ip port peer peer_port <<< "$4"
[[ $port == 22 && $peer =~ ^100\.[0-9]+\.[0-9]+\.[0-9]+$ && $peer_port =~ ^[0-9]+$ ]] || exit 0
timeout 5 tailscale status --json | jq -e --arg ip "$local_ip" '
  .Self | .Tags == ["tag:nuc-lab"] and (.TailscaleIPs | index($ip) != null)' >/dev/null || exit 0
identity=$(timeout 5 tailscale whois --json "$peer:$peer_port" |
  jq -er --arg ip "$peer/32" '.Node | select((.Addresses | index($ip) != null) and (.Tags | length == 1)) | [.Tags[0], .Name] | @tsv') || exit 0
IFS=$'\t' read -r tag name <<< "$identity"
if [[ $tag == tag:github-wearables && $name =~ ^open-wearables-review-[1-9][0-9]*\.cinnamon-rooster\.ts\.net\.$ ]]; then
  printf 'from="%s",restrict,command="%s" ssh-ed25519 %s\n' "$peer" "${recovery:?}" "$3"
  exit 0
fi
[[ $tag == tag:github-nuc-deploy ]] || exit 0
[[ $name =~ ^lab-(system|revert|reboot)-([1-9][0-9]*)\.cinnamon-rooster\.ts\.net\.$ ]] || exit 0
printf 'from="%s",restrict,command="%s %s %s" ssh-ed25519 %s\n' "$peer" "${command:?}" "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "$3"
