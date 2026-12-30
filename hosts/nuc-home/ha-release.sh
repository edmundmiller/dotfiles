#!/usr/bin/env bash
# The installed command pins both the self-contained Alchemy program and its
# only allowed transition. No source, arguments or paths are evaluated as code.
set -euo pipefail
umask 077
before=c8317564d72f8bfbc02ac99c81f4980619a9f44405143de7d6431b295d1981c1
after=65afd5315dd33d1af293082beeb0670ea9ac50b6099e31664a92dafe31f966fd
engine=474d20b746fe2bdaa1db3f96dcb412a9bbb50c8c09e227fdd4a6735f6bf035b2
unset HA_SETTLE FAMILY_OPS_ALLOW_HA_RESTART
export HA_LOCAL_RELEASE=configuration FAMILY_OPS_ALLOW_HA_WRITE=configuration
case $1 in
  ha-release) export HA_FROM=$before HA_TO=$after ;;
  ha-rollback) export HA_FROM=$after HA_TO=$before ;;
  *) exit 64 ;;
esac
cd /var/lib/family-ops-home-assistant
exec 9>>deploy.lock
flock -n 9
"${verifier:?}" >&2
test "$(readlink current)" = "$PWD/releases/$HA_FROM"
invocation=$(systemctl show home-assistant.service -p InvocationID --value)
test -n "$invocation"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export HA_CONFIG_BUNDLE=$work/bundle.json
read -r -n 32 program_size bundle_size
[[ $program_size =~ ^[1-9][0-9]{0,6}$ && $bundle_size =~ ^[0-9]{1,6}$ ]]
head -c "$program_size" >"$work/release.mjs"
test "$(sha256sum <"$work/release.mjs" | cut -d' ' -f1)" = "$engine" || { echo 'HA engine mismatch' >&2; exit 1; }
if [[ $1 != ha-rollback ]]; then
  head -c "$bundle_size" >"$HA_CONFIG_BUNDLE"
else
  test "$bundle_size" = 0
  # Restore every managed file, including dashboard-only releases.
  for path in configuration.yaml ui-lovelace.yaml devices.yaml blueprints/automation/{media_idle_auto_off,toggle_routine}.yaml; do
    jq -n --arg path "$path" --rawfile content "releases/$HA_TO/$path" '{($path):$content}'
  done | jq -sc '{version:1, files:add}' >"$HA_CONFIG_BUNDLE"
fi
digest=$(jq -cj '.files | to_entries | sort_by(.key) | map([.key,.value])' "$HA_CONFIG_BUNDLE" | sha256sum | cut -d' ' -f1)
test "$digest" = "$HA_TO" || { echo 'HA target mismatch' >&2; exit 1; }
# HA reads the provider's 0644 files through 0755 release directories. The
# temporary directory stays root-only, as do Alchemy's existing state parents.
umask 022
timeout 300 node "$work/release.mjs" </dev/null >"$work/private.log" 2>&1
"$verifier" >&2
test "$(readlink current)" = "$PWD/releases/$HA_TO"
jq -e --arg previous "$PWD/releases/$HA_FROM" --arg desired "$PWD/releases/$HA_TO" \
  '. == {phase:"activation", $previous, $desired}' last-deployment.json >/dev/null
test "$(systemctl show home-assistant.service -p InvocationID --value)" = "$invocation"
echo 'Verified HA receipt and unchanged invocation'
