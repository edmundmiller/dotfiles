#!/usr/bin/env bash
# Only the protected deploy-nuc job has the ephemeral Tailscale identity.
set -euo pipefail
test "$GITHUB_RUN_ATTEMPT" = 1
test "$GITHUB_ACTOR" = edmundmiller
test "$GITHUB_TRIGGERING_ACTOR" = edmundmiller
case $HA_OPERATION in
  ha-home-system|ha-home-revert)
    umask 077
    printf '%s\n' "${HOME_SIGNER:?}" > "$RUNNER_TEMP/signer"
    unset HOME_SIGNER ;;
  ha-home-custody|ha-home-release|ha-home-rollback) ;;
  *) exit 64 ;;
esac
key=$RUNNER_TEMP/ha-key
trap 'rm -f "$key" "$key.pub" "$RUNNER_TEMP/signer" "$RUNNER_TEMP/delta.zst"' EXIT
ssh-keygen -q -t ed25519 -N '' -f "$key"
echo '100.91.49.46 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIImdBQnJJfXjIeHWtR6g/iZL4X2ndSx61uOYVrIWfPcl' > "$key.host"
remote=(ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
  -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile="$key.host"
  -o ConnectTimeout=12 -i "$key" emiller@100.91.49.46)
"${remote[@]}" ha-verify </dev/null
if [[ $HA_OPERATION == ha-home-system || $HA_OPERATION == ha-home-revert ]]; then
  # shellcheck source=scripts/nuc-system.sh
  source scripts/nuc-system.sh nuc-home "${HA_OPERATION#ha-home-}" "$HA_ADMISSION"
  exit 0
fi
if [[ $HA_OPERATION == ha-home-custody ]]; then
  result=0
  "${remote[@]}" sh </dev/null || result=$?
  test "$result" = 64
  exit 0
fi

# Check both current tips and the exact successful attempts again after the build.
receipt=$(base64 -d <<< "$HA_ADMISSION")
for repo in dotfiles family-ops; do
  if [[ $repo == dotfiles ]]; then
    sha=$DEPLOY_SHA workflow=ci.yml
  else
    export GH_TOKEN=${FAMILY_READ:?}
    sha=$FAMILY_OPS_SHA workflow=check.yml
  fi
  test "$(gh api "repos/edmundmiller/$repo/git/ref/heads/main" --jq .object.sha)" = "$sha"
  gh api "repos/edmundmiller/$repo/actions/workflows/$workflow/runs?branch=main&event=push&head_sha=$sha&per_page=1" |
    jq -e --argjson receipt "$receipt" --arg repo "$repo" --arg sha "$sha" --arg workflow "$workflow" '
      .workflow_runs[0] | .head_sha == $sha and .event == "push" and .head_branch == "main" and
      .path == (".github/workflows/" + $workflow) and .status == "completed" and .conclusion == "success" and
      $receipt[$repo] == {sha:$sha,runId:.id,attempt:.run_attempt}' >/dev/null
done
unset GH_TOKEN FAMILY_READ
jq -e --arg op "configuration:$HA_OPERATION" '
  ((now | floor) - .verifiedAt) as $age |
  .operation == $op and $age >= 0 and $age <= 600' <<< "$receipt" >/dev/null
engine=family-ops/dist/home-assistant/release.mjs
bundle=family-ops/dist/home-assistant/bundle.json
if [[ $HA_OPERATION == ha-home-rollback ]]; then bundle=/dev/null; fi
{
  printf '%s %s\n' "$(wc -c < "$engine")" "$(wc -c < "$bundle")"
  cat "$engine" "$bundle"
} | "${remote[@]}" "ha-${HA_OPERATION#ha-home-}"
