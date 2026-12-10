#!/usr/bin/env bash
set -eu

config="$HOME/.ssh/config"
include='Include ~/.ssh/1password-quiet-hours.conf'
# Home Manager's generated config gets the policy from modules/shell/ssh.nix.
if [ -L "$config" ]; then
  exit 0
fi
if [ -f "$config" ] && [ "$(head -n 1 "$config")" = "$include" ]; then
  exit 0
fi
mkdir -p "$HOME/.ssh"
tmp="$(mktemp "$HOME/.ssh/config.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
chmod 600 "$tmp"
{ printf '%s\n\n' "$include"; if [ -f "$config" ]; then cat "$config"; fi; } > "$tmp"
mv "$tmp" "$config"
