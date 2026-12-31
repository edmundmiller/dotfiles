#!/usr/bin/env bash
# Sourced by ha-home.sh with its pinned, job-local SSH connection.
set -euo pipefail
cd "$RUNNER_TEMP"
# shellcheck disable=SC2154 # Pinned SSH argv from ha-home.sh.
"${remote[@]}" system-base </dev/null > home-base
UNDO_RUN=$HA_ADMISSION
read -r base < home-base
revision=$DEPLOY_SHA
if [[ $HA_OPERATION == ha-home-system ]]; then
  target=$(readlink -e home-system)
  nix-store -qR "$target" > home-paths
  # Keep names and private NAR contents off GitHub logs and artifact storage.
  awk 'NR==FNR {seen[$0]=1;next} !(substr($0,12,32) in seen)' home-base home-paths > home-missing
  mapfile -t missing < home-missing
  ((${#missing[@]} > 0))
  nix-store --export "${missing[@]}" | zstd -q -T2 > home-delta.zst
else
  tail -n +2 home-base > last.json
  jq -e --arg run "$UNDO_RUN" --arg base "$base" \
    '.operation == "system" and .run == $run and .target == $base' last.json >/dev/null
  target=$(jq -er .base last.json)
  revision=$(jq -er .previousRevision last.json)
  : > home-delta.zst
fi
test "$(gh api repos/edmundmiller/dotfiles/git/ref/heads/main --jq .object.sha)" = "$DEPLOY_SHA"
ci=$(gh api "repos/edmundmiller/dotfiles/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$DEPLOY_SHA&per_page=1" |
  jq -ec --arg sha "$DEPLOY_SHA" '.workflow_runs[0] | select(.head_sha == $sha and .status == "completed" and .conclusion == "success") | [.id,.run_attempt]')
unset GH_TOKEN
jq -cn --arg sha "$DEPLOY_SHA" --arg run "$GITHUB_RUN_ID" --arg undo "$UNDO_RUN" \
  --arg operation "${HA_OPERATION#ha-home-}" --arg base "$base" --arg target "$target" \
  --arg revision "$revision" --argjson ci "$ci" --argjson size "$(stat -c %s home-delta.zst)" \
  --arg digest "$(sha256sum home-delta.zst | cut -d' ' -f1)" \
  '{$sha,$run,$undo,$operation,$base,$target,$revision,$ci,$size,$digest,issued:(now|floor)}' > manifest
ssh-keygen -Y sign -f home-signer -n nuc-home-v1 manifest
rm -f home-signer
{ cat manifest; base64 -w0 manifest.sig; echo; cat home-delta.zst; } | "${remote[@]}" system-install > receipt
jq -es --slurpfile m manifest 'length == 1 and (.[0] | del(.ha,.invocation,.previousRevision) == $m[0] and
  (.ha | test("^[a-f0-9]{64}$")) and (.invocation | test("^[a-f0-9]{32}$")))' receipt >/dev/null
"${remote[@]}" ha-verify </dev/null > readback
grep -Fx "Running and boot profile: $target revision=$revision" readback
grep -Fx "Verified nuc-home home-assistant/household nuc-configuration release=$(jq -r .ha receipt)" readback
jq -c . receipt | tee -a "$GITHUB_STEP_SUMMARY"
