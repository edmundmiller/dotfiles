#!/usr/bin/env bash
set -euo pipefail
trap 'echo "HA verification stopped at line $LINENO" >&2' ERR
test "$(hostname)" = nuc-home
test "$(cat /sys/class/dmi/id/product_serial)" = G6BE83900E4X
test "$(findmnt -M /srv/production -no UUID)" = 41aaed4b-02ae-438f-b3e3-2066ba43992d
test -f /var/lib/nuc-cutover/home-live
systemctl is-active --quiet home-assistant.service
state=/var/lib/family-ops-home-assistant
resource=$state/.alchemy/state/home-assistant/household/nuc-configuration.json
jq -e '.version == 1 and .phase == "adopted-awaiting-native-retirement" and .backup.restoreVerified == true' "$state/handoff.json" >/dev/null
jq -e '.fqn == "nuc-configuration" and
  .logicalId == .fqn and .resourceType == "HomeAssistant.Configuration" and
  .props.host == "nuc" and .attr.host == "nuc" and (.props.files | length) == 5' "$resource" >/dev/null
digest=$(jq -cj '.props.files | to_entries | sort_by(.key) | map([.key,.value])' "$resource" | sha256sum | cut -d' ' -f1)
if [[ ${1:-} == ha-settle ]]; then
  test "$digest" = "$3"
  jq -e --arg previous "$state/releases/$2" --arg desired "$state/releases/$3" \
    '. == {phase:"activation", $previous, $desired}' "$state/pending.json" >/dev/null
  jq -e --arg before "$2" '.status == "updating" and .attr.sha256 == $before and
    .old.attr.sha256 == $before' "$resource" >/dev/null
else
  test ! -e "$state/pending.json"
  jq -e --arg digest "$digest" '(.status == "created" or .status == "updated") and
    .attr.sha256 == $digest' "$resource" >/dev/null
fi
test "$(readlink "$state/current")" = "$state/releases/$digest"
for path in configuration.yaml ui-lovelace.yaml devices.yaml blueprints/automation/{media_idle_auto_off,toggle_routine}.yaml; do
  test "$(readlink "/var/lib/hass/$path")" = "$state/current/$path"
  jq -ejr --arg path "$path" '.props.files[$path] | strings' "$resource" | cmp -s - "/var/lib/hass/$path"
done
if [[ ${1:-} == ha-settle ]]; then
  test "$(systemctl show home-assistant.service -p InvocationID --value)" = db78d714d3f74bb8888ece2d10c55059
  exit 0
fi
test ! -e "$state/pending.json"
test "$(readlink "$state/current")" = "$state/releases/$digest"
printf 'Verified nuc-home home-assistant/household nuc-configuration release=%s\n' "$digest"
if test -s /run/agenix/ha-service-token; then
  echo 'Local HA service token present'
else
  echo 'Local HA service token absent'
fi
