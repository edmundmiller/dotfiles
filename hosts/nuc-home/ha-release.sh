#!/usr/bin/env bash
# The installed command pins both the self-contained Alchemy program and its
# only allowed transition. No source, arguments or paths are evaluated as code.
set -euo pipefail
umask 077
before=ec14fb769176385cbeb37daa7637d68719bb73b267f5a039543b6941fedea611
after=c8317564d72f8bfbc02ac99c81f4980619a9f44405143de7d6431b295d1981c1
engine=6aa6060678e9560c13e82fce2f054974e6cdc4b8157bcd2bf19337050144b3f1
unset HA_SETTLE
case $1 in
  ha-release) export HA_FROM=$before HA_TO=$after ;;
  ha-rollback) export HA_FROM=$after HA_TO=$before ;;
  ha-settle)
    engine=9d1642f162e9d4874b49523b89b985ecbf5b3edb1da98ceb138b2045ec92891d
    export HA_FROM=$before HA_TO=$after HA_SETTLE=address
    ;;
  *) exit 64 ;;
esac
cd /var/lib/family-ops-home-assistant
exec 9>>deploy.lock
flock -n 9
if [[ $1 != ha-settle ]]; then
  "${verifier:?}" >&2
  test "$(readlink current)" = "$PWD/releases/$HA_FROM"
fi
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
  # The forward transition changes configuration.yaml only. Restore that file
  # from the retained release, and verify the digest of the entire bundle.
  jq -c --rawfile config "releases/$HA_TO/configuration.yaml" \
    '{version:1,files:.props.files} | .files["configuration.yaml"] = $config' \
    .alchemy/state/home-assistant/household/nuc-configuration.json >"$HA_CONFIG_BUNDLE"
fi
digest=$(jq -cj '.files | to_entries | sort_by(.key) | map([.key,.value])' "$HA_CONFIG_BUNDLE" | sha256sum | cut -d' ' -f1)
test "$digest" = "$HA_TO" || { echo 'HA target mismatch' >&2; exit 1; }
# Check the interrupted activation after receiving stdin, immediately before
# running the settlement engine. A later restart invalidates this receipt.
if [[ $1 == ha-settle ]]; then
  "${verifier:?}" ha-settle "$before" "$after" >&2
fi
# HA reads the provider's 0644 files through 0755 release directories. The
# temporary directory stays root-only, as do Alchemy's existing state parents.
umask 022
# Only validation, the direction-specific address restart and readiness use fd 3.
timeout 300 node "$work/release.mjs" 3>&1 >"$work/private.log" 2>&1
"$verifier" >&2
test "$(readlink current)" = "$PWD/releases/$HA_TO"
if [[ $1 == ha-settle ]]; then
  jq -e --arg previous "$PWD/releases/$before" --arg desired "$PWD/releases/$after" \
    '.previous == $previous and .desired == $desired' last-deployment.json >/dev/null
fi
