#!/usr/bin/env bash
# jq programs passed through test helpers expand their own variables.
# shellcheck disable=SC2016
set -euo pipefail
shopt -s inherit_errexit

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
controller=${NUC_ROLLOUT_BIN:-$root/bin/nuc-rollout}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export ROLLOUT_FIXTURE=$tmp/github.json GITHUB_STEP_SUMMARY=$tmp/summary.md NUC_ROLLOUT=continuous
agents=cccccccccccccccccccccccccccccccccccccccc

"$controller" --help >"$tmp/help"
grep -q 'dispatch' "$tmp/help"

# Only the GitHub boundary is simulated. Every assertion uses the CLI and real Git.
gh() {
  if [[ $1 == run && $2 == download && $3 == 42 && $6 == --name && $7 == nuc-rollout-report ]]; then
    jq '{outcome:"deployed",target:.active}' "$ROLLOUT_FIXTURE" >"$9/report.json"
    return
  fi
  [[ $1 == api && $2 == --hostname && $3 == github.com ]] || return 90
  local endpoint=${4#repos/edmundmiller/dotfiles/} result failure
  failure=$(jq -r '.apiFailure // ""' "$ROLLOUT_FIXTURE")
  if [[ $failure == "$endpoint" || $failure == "${endpoint%%\?*}" ]]; then return 22; fi
  case "$endpoint" in
    actions/workflows/deploy-nuc.yml/dispatches)
      [[ ${5:-} == --method && ${6:-} == POST && ${7:-} == --input && ${8:-} == - ]] || return 91
      result=$(cat)
      jq --argjson payload "$result" '.dispatches += [$payload]' "$ROLLOUT_FIXTURE" >"$ROLLOUT_FIXTURE.new"
      mv "$ROLLOUT_FIXTURE.new" "$ROLLOUT_FIXTURE" ;;
    git/ref/heads/main) jq '{object:{sha:.main}}' "$ROLLOUT_FIXTURE" ;;
    actions/workflows/ci.yml/runs\?*) jq '{workflow_runs:.ci}' "$ROLLOUT_FIXTURE" ;;
    actions/workflows/deploy-nuc.yml/runs\?*) jq '{workflow_runs:(.deploys // [])}' "$ROLLOUT_FIXTURE" ;;
    actions/artifacts\?*)
      local name=${endpoint#*name=}; name=${name%%&*}
      jq --arg name "$name" '{artifacts:[.artifacts[] | select(.name == $name)]}' "$ROLLOUT_FIXTURE" ;;
    actions/runs/*/artifacts)
      local id=${endpoint#actions/runs/}; id=${id%/artifacts}
      jq --arg id "$id" '{artifacts:(.run_artifacts[$id] // [])}' "$ROLLOUT_FIXTURE" ;;
    *) echo "Unexpected GitHub endpoint: $endpoint" >&2; return 92 ;;
  esac
}
export -f gh
update() { jq "$@" "$ROLLOUT_FIXTURE" >"$tmp/state.new"; mv "$tmp/state.new" "$ROLLOUT_FIXTURE"; }
ci() {
  update --arg sha "$1" --arg state "$2" '.ci += [{id:((.ci | length) + 1),head_sha:$sha,head_branch:"main",event:"push",path:".github/workflows/ci.yml",status:(if $state == "pending" then "in_progress" else "completed" end),conclusion:(if $state == "pending" then null else $state end)}]'
}
commit() {
  local message=$1 sha
  if [[ -z ${4:-} ]]; then
    # Give synthetic changes distinct inputs, even across merged branches.
    touch "$tmp/repo/change-$message"
    git -C "$tmp/repo" add 'change-*'
  fi
  if [[ -n ${3:-} ]]; then message+=$'\n\nNUC-Rollout: '"$3"; fi
  git -C "$tmp/repo" commit --quiet --allow-empty -m "$message"
  sha=$(git -C "$tmp/repo" rev-parse HEAD)
  if [[ -n ${2:-} ]]; then ci "$sha" "$2"; fi
  printf '%s\n' "$sha"
}
fixture() {
  rm -rf "$tmp/repo"
  git init --quiet --initial-branch=main "$tmp/repo"
  git -C "$tmp/repo" config user.name Fixture
  git -C "$tmp/repo" config user.email fixture@example.invalid
  git -C "$tmp/repo" config commit.gpgsign false
  printf '%s\n' '{"ci":[],"artifacts":[],"dispatches":[]}' >"$ROLLOUT_FIXTURE"
  active=$(commit active)
}
run() { (cd "$tmp/repo"; "$controller" "$@") >"$tmp/result"; }
select_target() {
  run select --main "$(git -C "$tmp/repo" rev-parse HEAD)" --configuration-revision "dotfiles=${1:-$active};agents-workspace=$agents"
}
assert_json() { jq -e "$@" "$tmp/result" >/dev/null || { cat "$tmp/result" >&2; exit 1; }; }
artifact() {
  update --arg name "$1" --arg created "${2:-2026-11-19T00:00:00Z}" '.artifacts += [{name:$name,expired:false,created_at:$created}]'
}

# Run outside the derivation: the Nix CLI must parse the actual workflow
# commands, including the empty installable, continuations and redirects.
if [[ ${1:-} == --workflows ]]; then
  unset GH_TOKEN GITHUB_TOKEN
  fixture
  main=$(commit green success)
  update --arg main "$main" '.main = $main'
  export RUNNER_TEMP=$tmp GITHUB_OUTPUT=$tmp/output EVENT=workflow_run FIX_ONLY=false
  export CONFIGURATION_REVISION="dotfiles=$active;agents-workspace=$agents"
  export TARGET=$main PREVIOUS=$active MAIN=$main ACTIVATION=success HEALTH=success
  ln -s "$root"/{packages,bin,flake.lock} "$tmp/repo/"
  git -C "$tmp/repo" remote add origin "$tmp/repo"
  export DEPLOY_SHA=$active
  workflow_step() {
    local step=$1 file=${2:-deploy-nuc}
    echo "Testing $step" >&2
    awk -v step="$step" '
      /^      - / { if (running) exit; found = ($0 == "      - name: " step) }
      found && /^        run: \|$/ { running=1; next }
      running && step ~ /^Build and activate/ {
        if (/^          nix run .* -- verify /) { verified=1; print substr($0, 11); exit }
        next
      }
      running { print substr($0, 11) }
      END { if (!running || (step ~ /^Build and activate/ && !verified)) exit 1 }
    ' "$root/.github/workflows/$file.yml" > "$tmp/step"
    (cd "$tmp/repo"; bash -eo pipefail "$tmp/step") > "$tmp/result"
  }
  workflow_step 'Request a green fix or sweep ordinary commits' nuc-rollout
  assert_json '.state == "waiting_for_sweep"'
  EVENT=schedule workflow_step 'Request a green fix or sweep ordinary commits' nuc-rollout
  assert_json '.state == "rollout_requested"'
  workflow_step 'Select the newest green published commit'
  grep -Fxq "target=$main" "$GITHUB_OUTPUT"
  fix=$(commit repair success now)
  update --arg main "$fix" '.main = $main'
  workflow_step 'Request a green fix or sweep ordinary commits' nuc-rollout
  assert_json '.state == "rollout_requested"'
  commit ordinary success >/dev/null
  FIX_ONLY=true EXPECTED_SHA=$fix workflow_step 'Select the newest green published commit'
  grep -Fxq "target=$fix" "$GITHUB_OUTPUT"
  workflow_step 'Build and activate the selected revision with the published-ancestry guard'
  assert_json --arg target "$main" '.outcome == "ci_verified" and .target == $target'
  jq -n --arg revision "dotfiles=$main;agents-workspace=$agents" '{configurationRevision:$revision}' > "$tmp/readback.json"
  workflow_step 'Classify and report the rollout'
  grep -Fxq 'marker=nuc-rollout-deployed' "$GITHUB_OUTPUT"
  HEALTH=failure
  echo ha_down > "$tmp/health-reason"
  workflow_step 'Classify and report the rollout'
  jq -e '.outcome == "activated_unhealthy" and .healthReason == "ha_down"' "$tmp/report/report.json"
  grep -Fxq "marker=nuc-rollout-failed-$main" "$GITHUB_OUTPUT"
  exit 0
fi

for input in hosts/nuc/default.nix modules/services/example.nix flake.lock unknown; do
  fixture
  mkdir -p "$tmp/repo/hosts/meshify" "$tmp/repo/$(dirname "$input")"
  touch "$tmp/repo/hosts/meshify/default.nix"
  git -C "$tmp/repo" add .
  main=$(commit meshify success '' staged)
  update --arg main "$main" --arg active "$active" '.main=$main | .active=$active | .deploys=[{id:42,head_branch:"main",display_title:("Roll out NUC " + $active),conclusion:"success"}]'
  run dispatch --sweep; assert_json '.state == "nothing_to_activate"'
  select_target; assert_json '.outcome == "nothing_to_activate"'
  git -C "$tmp/repo" mv hosts/meshify/default.nix "$input"
  commit input failure '' staged >/dev/null
  touch "$tmp/repo/README.md"
  git -C "$tmp/repo" add .
  main=$(commit docs success '' staged)
  update --arg main "$main" '.main=$main'
  run dispatch --sweep; assert_json '.state == "rollout_requested"'
  select_target; assert_json --arg target "$main" '.target == $target'
done

fixture
b=$(commit b success); c=$(commit c success); red=$(commit red failure); pending=$(commit pending pending)
select_target
assert_json --arg target "$c" --arg red "$red" --arg pending "$pending" \
  '.outcome == "selected" and .target == $target and .superseded == 2 and .skipped == [{sha:$pending,reason:"ci_pending"},{sha:$red,reason:"ci_failure"}]'
ci "$c" failure
select_target; assert_json --arg target "$b" '.target == $target'
for state in success failure pending; do
  ci "$c" "$state"
  if [[ $state == success ]]; then
    run verify --sha="$c"; assert_json --arg target "$c" '.outcome == "ci_verified" and .target == $target'
  elif run verify --sha "$c" 2>"$tmp/error"; then exit 1; fi
done
grep -q 'Latest main-push CI' "$tmp/error"

fixture
commit red failure >/dev/null
select_target; assert_json '.outcome == "nothing_eligible"'
target=$(commit fix success)
select_target; assert_json --arg target "$target" '.target == $target'

fixture
b=$(commit b success); c=$(commit c success)
artifact "nuc-rollout-failed-$c"
select_target; assert_json --arg target "$b" '.target == $target'
d=$(commit fix success)
select_target; assert_json --arg target "$d" '.target == $target'

fixture
commit docs success publication-only >/dev/null
p=$(commit more-docs success publication-only)
select_target; assert_json --arg head "$p" '.outcome == "nothing_to_activate" and .head == $head'
target=$(commit service success)
select_target; assert_json --arg target "$target" '.target == $target'

fixture
touch "$tmp/repo/README.md"
git -C "$tmp/repo" add README.md
commit unrelated success now staged >/dev/null
commit published success publication-only >/dev/null
select_target; assert_json '.outcome == "nothing_to_activate"'
touch "$tmp/repo/flake.lock"
git -C "$tmp/repo" add flake.lock
commit lock success '' staged >/dev/null
target=$(commit published-again success publication-only)
select_target; assert_json --arg target "$target" '.target == $target'

fixture
b=$(commit b success); h=$(commit risky success hold); commit after success >/dev/null
select_target; assert_json --arg target "$b" --arg held "$h" '.target == $target and .held == $held'
later=$(commit later success)
select_target "$h"; assert_json --arg target "$later" '.target == $target'

fixture
b=$(commit b success); commit non-tip '' hold >/dev/null; commit landing success >/dev/null
select_target; assert_json --arg target "$b" '.target == $target'
# A hold on a merged side branch also stops automatic rollout.
fixture
b=$(commit b success)
git -C "$tmp/repo" checkout --quiet -b side "$b"
commit side '' hold >/dev/null
git -C "$tmp/repo" checkout --quiet main
before_merge=$(commit main-only success)
git -C "$tmp/repo" merge --quiet --no-ff side -m merge
ci "$(git -C "$tmp/repo" rev-parse HEAD)" success
select_target; assert_json --arg target "$before_merge" '.target == $target'

fixture
target=$(commit b success)
git -C "$tmp/repo" checkout --quiet --orphan other
other=$(commit unpublished)
git -C "$tmp/repo" checkout --quiet main
select_target "$other"; assert_json '.outcome == "diverged"'
select_target "$target"; assert_json '.outcome == "current"'
run select --main "$target" --configuration-revision unknown
assert_json '.outcome == "unknown_active"'
artifact nuc-rollout-blocked 2026-11-19T02:00:00Z
artifact nuc-rollout-deployed 2026-11-19T01:00:00Z
select_target; assert_json '.outcome == "blocked"'
artifact nuc-rollout-deployed 2026-11-19T03:00:00Z
select_target; assert_json '.outcome == "selected"'

for trailer in maybe '|hold' 'publication-only|hold'; do
  fixture
  commit invalid success "$trailer" >/dev/null
  if select_target 2>"$tmp/error"; then echo "Accepted invalid trailer: $trailer" >&2; exit 1; fi
  grep -q 'Unknown NUC-Rollout trailer' "$tmp/error"
done
fixture
target=$(commit b success)
update '.ci[0].event = "pull_request"'
if select_target 2>"$tmp/error"; then exit 1; fi
grep -q 'CI identity mismatch' "$tmp/error"
update '.ci[0].event = "push" | .apiFailure = "actions/artifacts"'
if select_target 2>"$tmp/error"; then exit 1; fi
grep -q 'NUC rollout blocked:' "$tmp/error"
update --arg endpoint "actions/artifacts?name=nuc-rollout-failed-$target&per_page=100" '.apiFailure = $endpoint'
if select_target 2>"$tmp/error"; then exit 1; fi
grep -q 'NUC rollout blocked:' "$tmp/error"
# Both sides of the catch-up window, without creating 100 separate shell processes.
fixture
touch "$tmp/repo/input"
git -C "$tmp/repo" add input
tree=$(git -C "$tmp/repo" write-tree); tip=$active
for ((i=0; i<100; i++)); do tip=$(git -C "$tmp/repo" commit-tree "$tree" -p "$tip" -m "change $i"); done
git -C "$tmp/repo" update-ref refs/heads/main "$tip"
ci "$tip" success
select_target; assert_json --arg target "$tip" '.target == $target'
commit too-far success >/dev/null
select_target; assert_json '.outcome == "diverged" and (.reason | contains("100 commits"))'

previous=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
target=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
other=dddddddddddddddddddddddddddddddddddddddd
while read -r activation health revision marker expected; do
  jq -n --arg revision "dotfiles=$revision;agents-workspace=$agents" '{configurationRevision:$revision}' >"$tmp/readback"
  case $marker in
    lock) echo 'NUC deployment lock is held' >"$tmp/log" ;;
    agent) echo 'NUC agent restart deferred:' >"$tmp/log" ;;
    *) echo 'other failure' >"$tmp/log" ;;
  esac
  run report --previous "$previous" --target "$target" --main "$target" --activation "$activation" --health "$health" --readback "$tmp/readback" --log "$tmp/log"
  assert_json --arg outcome "$expected" '.outcome == $outcome and .schemaVersion == 1'
done <<EOF
success success $target none deployed
failure skipped $previous lock host_busy
failure skipped $previous agent host_busy
failure skipped $target agent activated_unhealthy
failure skipped $other agent unknown
failure skipped $previous none not_activated
failure skipped $target none activated_unhealthy
success failure $target none activated_unhealthy
success success $previous none not_activated
failure skipped $other none unknown
failure skipped unknown none unknown
EOF
for changed in healthy failed; do
  jq -n --arg revision "dotfiles=$target;agents-workspace=$agents" --arg changed "$changed" \
    '{configurationRevision:$revision,changedUnits:([{Id:"ok.service",ActiveState:"active",Result:"success"}] +
      if $changed == "failed" then [{Id:"worker.service",ActiveState:"failed",Result:"exit-code"}] else [] end),failedUnits:["unrelated.service"]}' >"$tmp/readback"
  run report --previous "$previous" --target "$target" --main "$target" --activation success --health success --readback "$tmp/readback"
  if [[ $changed == healthy ]]; then assert_json '.outcome == "deployed" and .unhealthyChangedUnits == []';
  else assert_json '.outcome == "activated_unhealthy" and .unhealthyChangedUnits[0].Id == "worker.service"'; fi
done
# Only a running oneshot with a time limit may outlast the settle wait.
while read -r type sub result limit expected; do
  jq -n --arg revision "dotfiles=$target;agents-workspace=$agents" --arg type "$type" --arg sub "$sub" --arg result "$result" --arg limit "$limit" \
    '{configurationRevision:$revision,changedUnits:[{Id:"job.service",Type:$type,ActiveState:"activating",SubState:$sub,Result:$result,TimeoutStartUSec:$limit}]}' >"$tmp/readback"
  run report --previous "$previous" --target "$target" --main "$target" --activation success --health success --readback "$tmp/readback"
  assert_json --arg outcome "$expected" '.outcome == $outcome'
done <<EOF
oneshot start success 45min deployed
oneshot start success infinity activated_unhealthy
oneshot auto-restart success 45min activated_unhealthy
oneshot start exit-code 45min activated_unhealthy
notify start success 45min activated_unhealthy
EOF
printf '{"interrupted":' >"$tmp/readback"
run report --previous "$previous" --target "$target" --main "$target" --activation success --health success --readback "$tmp/readback"
assert_json '.outcome == "unknown" and .active == null'
: >"$tmp/readback"
run report --previous "$previous" --target "$target" --main "$target" --activation success --health success --readback "$tmp/readback"
assert_json '.outcome == "unknown" and .active == null'
grep -q 'unhealthy changed units: worker.service' "$GITHUB_STEP_SUMMARY"

# Main advances after checkout. A second push must not replace the API snapshot.
fixture
git clone --quiet --depth=1 "file://$tmp/repo" "$tmp/wake"
main=$(commit repair success now)
commit ordinary success >/dev/null
update --arg main "$main" '.main = $main'
(cd "$tmp/wake"; "$controller" dispatch) >"$tmp/result"
jq -e --arg main "$main" '.dispatches == [{ref:"main",inputs:{expected_sha:$main,operation:"rollout-fix"}}]' "$ROLLOUT_FIXTURE" >/dev/null
[[ $(git -C "$tmp/wake" rev-parse HEAD) == "$active" ]]

fixture
main=$(commit 'fix: ordinary without a trailer' pending)
update --arg main "$main" '.main = $main'
run dispatch; assert_json '.state == "no_green_commit"'
ci "$main" success
run dispatch; assert_json '.state == "waiting_for_sweep"'
pending=$(commit repair pending now)
update --arg main "$pending" '.main = $main'
run dispatch; assert_json '.state == "waiting_for_sweep"'
ci "$pending" failure
run dispatch; assert_json '.state == "waiting_for_sweep"'
run dispatch --sweep; assert_json --arg main "$main" '.state == "rollout_requested" and .main == $main'
jq -e --arg main "$main" '.dispatches == [{ref:"main",inputs:{expected_sha:$main,operation:"rollout"}}]' "$ROLLOUT_FIXTURE" >/dev/null
revision="dotfiles=$active;agents-workspace=$agents"
run select --main "$pending" --configuration-revision "$revision" --fix "$main"; assert_json '.outcome == "nothing_eligible"'
ci "$pending" success
later=$(commit later success)
run select --main "$later" --configuration-revision "$revision" --fix "$pending"; assert_json --arg fix "$pending" '.target == $fix'
ci "$pending" failure
run select --main "$later" --configuration-revision "$revision" --fix "$pending"; assert_json '.outcome == "nothing_eligible"'
commit stop success hold >/dev/null
held=$(commit repair success now)
run select --main "$held" --configuration-revision "$revision" --fix "$held"; assert_json '.outcome == "nothing_eligible" and .held != null'

fixture
main=$(commit repair success now)
update --arg main "$main" '.main = $main | .deploys = [{id:5,status:"queued",conclusion:null,display_title:"Deploy NUC x"}]'
run dispatch; assert_json '.state == "deploy_pending"'
update '.deploys = []'
run dispatch; assert_json '.state == "rollout_requested"'
jq -e --arg main "$main" '.dispatches == [{ref:"main",inputs:{expected_sha:$main,operation:"rollout-fix"}}]' "$ROLLOUT_FIXTURE" >/dev/null
update --arg main "$main" '.deploys = [{id:6,status:"completed",conclusion:"failure",display_title:("Roll out NUC " + $main),html_url:"u"}]'
run dispatch; assert_json '.state == "already_evaluated"'
update '.deploys[0].conclusion = "cancelled"'
run dispatch; assert_json '.state == "rollout_requested"'
update '.deploys[0].conclusion = "success" | .run_artifacts = {"6":[{name:"nuc-rollout-deferred"}]}'
run dispatch; assert_json '.state == "already_evaluated"'
run dispatch --sweep; assert_json '.state == "rollout_requested"'
update '.deploys[0].status = "in_progress"'
run dispatch --sweep; assert_json '.state == "rollout_running"'
export NUC_ROLLOUT=paused
run dispatch; assert_json '.state == "rollout_disabled"'
jq -e '.dispatches | length == 3' "$ROLLOUT_FIXTURE" >/dev/null
echo 'NUC rollout CLI contracts passed'
