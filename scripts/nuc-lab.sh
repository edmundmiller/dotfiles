#!/usr/bin/env bash
set -euo pipefail
[[ $GITHUB_RUN_ATTEMPT == 1 && $GITHUB_ACTOR == edmundmiller && $GITHUB_TRIGGERING_ACTOR == edmundmiller ]]
[[ ${OPERATION:?} =~ ^lab-(system|reboot|revert)$ ]]
umask 077
key=$RUNNER_TEMP/lab-key
trap 'rm -f "$key" "$key.pub" "$RUNNER_TEMP/signer" "$RUNNER_TEMP/delta.zst"' EXIT
printf '%s\n' "${LAB_SIGNER:?}" > "$RUNNER_TEMP/signer"
unset LAB_SIGNER
ssh-keygen -q -t ed25519 -N '' -f "$key"
lab=nuc-lab.cinnamon-rooster.ts.net
ssh-keyscan -4 -T 12 -t ed25519 "$lab" > "$key.host"
test "$(wc -l < "$key.host")" = 1
test "$(ssh-keygen -lf "$key.host" | awk '{print $2}')" = 'SHA256:QDvxnrZzlntuWhLuHDaGV01nafkb6lMF7Mcq/3c1IaE'
remote=(ssh -4 -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
  -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="$key.host"
  -o ConnectTimeout=8 -i "$key" "emiller@$lab")
# shellcheck source=scripts/nuc-system.sh
source scripts/nuc-system.sh nuc-lab "${OPERATION#lab-}" "$UNDO_RUN"
