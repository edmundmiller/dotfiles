#!/usr/bin/env bash
# Read-only admission. The separately approved handoff installs these links.
set -euo pipefail
config_dir=$1
state_dir=$2
jq=$3
fail() {
  echo "HA Family Ops handoff is missing; refusing startup without changing config" >&2
  exit 1
}
"$jq" -e '
  .version == 1 and .phase == "adopted-awaiting-native-retirement"
  and .backup.restoreVerified == true and .backup.recorderArchiveReadable == true
' "$state_dir/handoff.json" >/dev/null 2>&1 || fail
"$jq" -e '
  (((.status == "created" or .status == "updated") and .attr.host == "nuc")
   or (.status == "updating" and .adopting != true and .old.attr.host == "nuc"))
  and .fqn == "nuc-configuration" and .logicalId == "nuc-configuration"
  and .resourceType == "HomeAssistant.Configuration"
  and .props.host == "nuc"
' "$state_dir/.alchemy/state/home-assistant/household/nuc-configuration.json" >/dev/null 2>&1 || fail
test -L "$state_dir/current" || fail
release=$(readlink "$state_dir/current")
case "$release" in
  "$state_dir"/releases/*) ;;
  *) fail ;;
esac
test -d "$release" || fail
for file in configuration.yaml ui-lovelace.yaml devices.yaml \
  blueprints/automation/media_idle_auto_off.yaml \
  blueprints/automation/toggle_routine.yaml; do
  test -L "$config_dir/$file" || fail
  test "$(readlink "$config_dir/$file")" = "$state_dir/current/$file" || fail
  test -f "$release/$file" || fail
done
