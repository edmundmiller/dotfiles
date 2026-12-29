#!/usr/bin/env bash
# The installed command pins both the self-contained Alchemy program and its
# only allowed transition. No source, arguments or paths are evaluated as code.
set -euo pipefail
umask 077
before=8604b87e46553180056c8a3bc96c2b685973a43e33466358011d2ae204bbf392
after=399a1710149b735ce7c93cbc7d2d15e6738a47380ccdecea7d8714d30ab7c128
engine=42e3868cccaea43a15f78ee09005e5395094b4cf2c002cd1cfd2f6c3ceb41c91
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
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export HA_CONFIG_BUNDLE=$work/bundle.json
read -r -n 32 program_size bundle_size
[[ $program_size =~ ^[1-9][0-9]{0,6}$ && $bundle_size =~ ^[0-9]{1,6}$ ]]
head -c "$program_size" >"$work/release.mjs"
test "$(sha256sum <"$work/release.mjs" | cut -d' ' -f1)" = "$engine" || { echo 'HA engine mismatch' >&2; exit 1; }
if [[ $1 == ha-release ]]; then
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
# HA reads the provider's 0644 files through 0755 release directories. The
# temporary directory stays root-only, as do Alchemy's existing state parents.
umask 022
# Only the fixed validation/reload protocol on fd 3 may leave this process.
timeout 180 node "$work/release.mjs" 3>&1 >"$work/private.log" 2>&1
"$verifier" >&2
test "$(readlink current)" = "$PWD/releases/$HA_TO"
