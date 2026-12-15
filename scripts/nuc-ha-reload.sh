#!/usr/bin/env bash
set -euo pipefail
sha=$1
[[ $(hostname -s) == nuc && $sha =~ ^[0-9a-f]{40}$ ]]
runtime() {
  systemctl show home-assistant.service -p MainPID -p ExecMainStartTimestampMonotonic
}
verified_domains() {
  local manifest
  systemctl is-active --quiet hass-reload-config.service || return 1
  test "$(systemctl show hass-reload-config.service -p Result --value)" = success || return 1
  manifest=$(grep -oE '/nix/store/[a-z0-9]+-hass-reload-domains.json' \
    /run/current-system/etc/systemd/system/hass-reload-config.service) || return 1
  [[ $(systemctl show hass-reload-config.service -p ExecStart --value) == *"$manifest"* ]] || return 1
  # Only an accepted service POST advances the private receipt. Never replay
  # pending actions or mistake an older successful invocation for this change.
  sudo -n jq -ce --slurpfile desired "$manifest" '
    select(.pending == null and .applied == $desired[0].domains) | .applied
  ' /var/lib/hass-reload-config/applied.json
}

before=$(runtime)
previous=$(verified_domains)
printf 'HA before:\n%s\n' "$before"
guard=$(sudo -n nix-private-github nix build --no-link --print-out-paths --accept-flake-config \
  "github:edmundmiller/dotfiles/$sha#nixosConfigurations.nuc.config.system.build.nix-private-github")
sudo -n "$guard/bin/nix-private-github" --nuc-deploy-ha-domains "--nuc-deploy-published=$sha" \
  --nuc-deploy-source-owner=github-ha-reload nixos-rebuild switch --flake "github:edmundmiller/dotfiles/$sha#nuc"

current=$(verified_domains)
jq -nr --argjson old "$previous" --argjson new "$current" '
  $new | keys[] as $key | select(.[$key] != $old[$key]) | "ha_config_reload=\($key) accepted"'
for unit in home-assistant.service hass-health.timer tailscaled.service sshd.service; do
  systemctl is-active --quiet "$unit"
done
curl -fsS --max-time 10 http://127.0.0.1:8123/manifest.json >/dev/null
after=$(runtime)
printf 'HA after:\n%s\n' "$after"
test "$after" = "$before"
