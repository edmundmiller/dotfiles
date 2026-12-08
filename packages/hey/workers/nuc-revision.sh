#!/usr/bin/env bash
set -euo pipefail
expected_host=$1
expected_revision=$2
service_one=$3
service_two=$4
disabled_timer=$5
expected_platform=$6
privilege=$7
guard_revision=$8
home_assistant_flag=$9
shift 9
hostname=$(hostname -s)
printf 'hostname=%s\n' "$hostname"
uname -a
test "$hostname" = "$expected_host"
platform=$(uname -s)
test "$platform" = "$expected_platform"
# Build the dispatching source's packaged guard; the installed wrapper and the
# selected rollout target may predate it. Do not bypass its pinned tools with bash.
# It still acquires the canonical host deployment lock.
source_json=$("$privilege" -n nix-private-github nix flake prefetch --json "github:edmundmiller/dotfiles/$guard_revision")
source=$(printf %s "$source_json" | jq -er .storePath)
guard=$("$privilege" -n nix-private-github nix build --no-link --print-out-paths --accept-flake-config \
  "$source#nixosConfigurations.nuc.config.system.build.nix-private-github")
"$privilege" -n "$guard/bin/nix-private-github" "$home_assistant_flag" "$@"
actual=$(nixos-version --configuration-revision)
printf 'configurationRevision=%s\n' "$actual"
test "$actual" = "$expected_revision"
systemctl is-active "$service_one"
systemctl is-active "$service_two"
if systemctl is-active --quiet "$disabled_timer" || systemctl is-enabled --quiet "$disabled_timer"; then
  printf 'unexpected automatic upgrade timer\n' >&2
  exit 1
fi
systemctl --failed --no-pager
