#!/usr/bin/env bash
# Invoked only by the protected host-switch guard, under its deployment lock.
set -euo pipefail
phase=$1
config_dir=$2
state_dir=$3
admission=$4
system=$5
fences=$6
case "$phase" in check|verify|fences|restore-links) ;; *) exit 64 ;; esac
files=(configuration.yaml ui-lovelace.yaml devices.yaml
  blueprints/automation/media_idle_auto_off.yaml
  blueprints/automation/toggle_routine.yaml)
for writer in hass-reload-config hass-sweep-unmanaged hass-apply-devices; do
  # Recovery must never rearm the old sweeper or registry writer.
  grep -Fxq 'ConditionPathExists=/run/family-ops-ha-native-writer-enabled' \
    "$fences/$writer.service.d/family-ops-handoff.conf"
  test "$(systemctl show "$writer.service" --property=ActiveState --value)" = inactive
  if [[ "$phase" == verify ]]; then
    test ! -e "$system/etc/systemd/system/$writer.service"
  fi
done
test ! -e /run/family-ops-ha-native-writer-enabled
if [[ "$phase" == fences ]]; then exit 0; fi
for file in "${files[@]}"; do
  expected=$(jq -er --arg file "$file" '.baseline.managed[$file].sha256' "$state_dir/handoff.json")
  read -r observed _ < <(sha256sum "$config_dir/$file")
  test "$observed" = "$expected"
done
for file in automations.yaml scripts.yaml scenes.yaml; do
  expected=$(jq -er --arg file "$file" '.baseline.ui[$file]' "$state_dir/handoff.json")
  read -r observed _ < <(sha256sum "$config_dir/$file")
  test "$observed" = "$expected"
done
if [[ "$phase" == restore-links ]]; then
  release=$(readlink "$state_dir/current")
  [[ "$release" == "$state_dir"/releases/* && -d "$release" ]]
  # An old native preStart may restore Nix links. Relink only identical bytes;
  # never overwrite changed config or restore the database/UI state.
  for file in "${files[@]}"; do
    cmp -s "$config_dir/$file" "$release/$file"
  done
  for file in "${files[@]}"; do
    ln -s "$state_dir/current/$file" "$config_dir/$file.family-ops-next"
    mv -Tf "$config_dir/$file.family-ops-next" "$config_dir/$file"
  done
fi
"$admission"
if [[ "$phase" == verify ]]; then
  test ! -e "$system/etc/home-assistant/configuration.yaml"
fi
