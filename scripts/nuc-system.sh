#!/usr/bin/env bash
# Sourced with pinned SSH argv and a job-local signing key.
set -euo pipefail
host=$1 operation=$2 undo=$3
tip=$DEPLOY_SHA
if [[ $host == nuc-home && $operation == system ]]; then
  tip=${HOME_EQUIVALENT_MAIN:-$DEPLOY_SHA}
fi
repair=false
if [[ $host == nuc-home && $operation == system && $undo == repair-audiobookshelf ]]; then
  repair=true
  undo=''
fi
cd "$RUNNER_TEMP"
admission() {
  test "$(gh api repos/edmundmiller/dotfiles/git/ref/heads/main --jq .object.sha)" = "$tip"
  ci=$(gh api "repos/edmundmiller/dotfiles/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$DEPLOY_SHA&per_page=1" |
    jq -ec --arg sha "$DEPLOY_SHA" '.workflow_runs[0] | select(.head_sha == $sha and .status == "completed" and .conclusion == "success") | [.id,.run_attempt]')
}
sign() {
  rm -f "$1.sig"
  ssh-keygen -Y sign -f signer -n "$host-v1" "$1"
  cat "$1"
  base64 -w0 "$1.sig"
  echo
}
if [[ $host == nuc-lab ]]; then
  admission
  if [[ ${LAB_HANDOFF:-false} == true ]]; then test "$operation" = system; fi
  for command in system-base system-verify; do
    jq -cn --arg sha "$DEPLOY_SHA" --arg run "$GITHUB_RUN_ID" --arg command "$command" \
      --arg operation "$operation" --argjson ci "$ci" --argjson handoff "${LAB_HANDOFF:-false}" \
      '{$sha,$run,$command,$operation,$ci,$handoff,issued:(now|floor)}' > "$command.json"
    sign "$command.json" > "$command.request"
  done
else
  : > system-base.request
fi
# shellcheck disable=SC2154 # Pinned SSH argv from the caller.
"${remote[@]}" system-base < system-base.request > base-info
read -r base < base-info
revision=$DEPLOY_SHA
if [[ $operation == system ]]; then
  target=$(readlink -e "${host#nuc-}-system")
  nix-store -qR "$target" > paths
  # Keep names and private NAR contents off GitHub logs and artifact storage.
  awk 'NR==FNR {seen[$0]=1;next} !(substr($0,12,32) in seen)' base-info paths > missing
  mapfile -t missing < missing
  ((${#missing[@]} > 0))
  nix-store --export "${missing[@]}" | zstd -q -T2 > delta.zst
elif [[ $operation == reboot ]]; then
  target=$base
  : > delta.zst
else
  tail -n +2 base-info > last.json
  jq -e --arg run "$undo" --arg base "$base" \
    '.operation == "system" and .run == $run and .target == $base' last.json >/dev/null
  target=$(jq -er .base last.json)
  revision=$(jq -er .previousRevision last.json)
  : > delta.zst
fi
admission
unset GH_TOKEN
jq -cn --arg sha "$DEPLOY_SHA" --arg run "$GITHUB_RUN_ID" --arg undo "$undo" \
  --arg operation "$operation" --arg base "$base" --arg target "$target" \
  --arg revision "$revision" --argjson ci "$ci" --argjson size "$(stat -c %s delta.zst)" \
  --arg digest "$(sha256sum delta.zst | cut -d' ' -f1)" \
  --argjson repair "$repair" --arg tip "$tip" \
  '{$sha,$run,$undo,$operation,$base,$target,$revision,$ci,$size,$digest,issued:(now|floor)} +
   (if $tip != $sha then {equivalentMain:$tip} else {} end) +
   (if $repair then {repairAudiobookshelf:true} else {} end)' > manifest
sign manifest > install.request
rm -f signer
cat install.request delta.zst | "${remote[@]}" system-install > receipt
if [[ $host == nuc-lab ]]; then
  jq -e --arg run "$GITHUB_RUN_ID" --arg target "$target" '.run == $run and .target == $target' receipt >/dev/null
  # The first boot may spend ten minutes staging pinned images from Home.
  for ((attempt=0; attempt<120; attempt++)); do
    sleep 6
    if "${remote[@]}" system-verify < system-verify.request > readback; then
      jq -e --slurpfile prev receipt --arg rev "$revision" '.run == $prev[0].run and .target == $prev[0].target and
        .revision == $rev and .boot != $prev[0].boot and .root != null' readback >/dev/null
      jq -c . readback | tee -a "$GITHUB_STEP_SUMMARY"
      if [[ ${LAB_HANDOFF:-false} == true ]]; then
        jq -e '.handoff | length == 6 and all(.[]; . == "verified")' readback >/dev/null
      fi
      exit 0
    fi
  done
  echo 'Reconcile lab boot over the owner connection. Do not repeat the install.' >&2
  exit 1
fi
jq -es --slurpfile m manifest 'length == 1 and (.[0] | del(.ha,.invocation,.previousRevision) == $m[0] and
  (.ha | test("^[a-f0-9]{64}$")) and (.invocation | test("^[a-f0-9]{32}$")))' receipt >/dev/null
"${remote[@]}" ha-verify </dev/null > readback
grep -Fx "Running and boot profile: $target revision=$revision" readback
grep -Fx "Verified nuc-home home-assistant/household nuc-configuration release=$(jq -r .ha receipt)" readback
jq -c . receipt | tee -a "$GITHUB_STEP_SUMMARY"
if [[ $repair == true ]]; then
  "${remote[@]}" repair-audiobookshelf </dev/null | tee -a "$GITHUB_STEP_SUMMARY"
fi
