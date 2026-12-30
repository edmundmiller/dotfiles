#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
wrapper=${NIX_PRIVATE_GITHUB:-$root/bin/nix-private-github}
tmp=$(mktemp -d)
pid=''
cleanup() {
  if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
sha=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
newer=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
old=dddddddddddddddddddddddddddddddddddddddd
agents=eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee

# Retain host-wrapper safety coverage separately from real systemd's VM coverage.
readlink() {
  if [[ $* == '-f /run/current-system' ]]; then
    if [[ -e $COMMAND_MARKER.restored ]]; then echo "$FIXTURE_ROOT/active"
    elif [[ -e $COMMAND_MARKER && ${UNEXPECTED_ACTIVE:-0} == 1 ]]; then echo "$FIXTURE_ROOT/other"
    elif [[ -e $COMMAND_MARKER ]]; then echo "$FIXTURE_ROOT/target"; else echo "$FIXTURE_ROOT/active"; fi
  else command readlink "$@"; fi
}
systemctl() {
  if [[ $* == 'show home-assistant.service -p ActiveState --value' ]]; then
    echo "${LOCAL_HA_STATE:-active}"
  elif [[ $* == 'show home-assistant.service -p DropInPaths --value' ]]; then
    echo "$NIXOS_DEPLOY_SYSTEMD_ROOT/etc/systemd/system.control/home-assistant.service.d/90-nuc-handoff.conf"
  elif [[ $1 == --failed ]]; then
    return 0
  elif [[ $1 == is-failed ]]; then
    [[ $HA_AFTER == inactive && -e $COMMAND_MARKER.restored && ${!#} == home-assistant.service ]]
  elif [[ $1 == is-active ]]; then
    if [[ ${BASELINE_FAILED_UNIT:-} == "${!#}" ]]; then return 3; fi
    if [[ -e $COMMAND_MARKER && $HA_AFTER == starting && ! -e $COMMAND_MARKER.retry ]]; then
      touch "$COMMAND_MARKER.retry"
      return 3
    fi
    [[ ! -e $COMMAND_MARKER || $HA_AFTER != inactive ]]
  elif [[ -e $COMMAND_MARKER && $HA_AFTER == restarted ]]; then
    printf '%s\n' MainPID=789 ActiveEnterTimestampMonotonic=999
  elif [[ $* == *NeedDaemonReload* ]]; then echo no;
  else printf '%s\n' MainPID=123 ActiveEnterTimestampMonotonic=456; fi
}
sleep() { if [[ $1 != 2 ]]; then command sleep "$@"; fi; }
export -f sleep
nix() {
  if flock -n "$NIXOS_DEPLOY_LOCK_FILE" true; then return 91; fi
  printf '%s\n' "$FIXTURE_ROOT/target"
}
nixos-version() {
  if [[ -e $COMMAND_MARKER && ! -e $COMMAND_MARKER.restored && -n ${FAKE_AFTER_REVISION:-} ]]; then
    printf '%s\n' "$FAKE_AFTER_REVISION"
  else
    printf '%s\n' "$FAKE_ACTIVE_REVISION"
  fi
}
nuc-agent-restart-guard() { "$FIXTURE_ROOT/guard" "$@"; }
curl() {
  if [[ ${REPAIR_HEALTH_FAIL:-0} == 1 && -e $COMMAND_MARKER && ! -e $COMMAND_MARKER.restored ]]; then return 22; fi
  echo '{"pending":0,"delivery_errors":0,"oldest_pending_seconds":0,"queue_used":0}'
}
nix-env() {
  ! flock -n "$NIXOS_DEPLOY_LOCK_FILE" true
  test "$*" = "--profile /nix/var/nix/profiles/system --set $FIXTURE_ROOT/active"
  printf '%s\n' "$*" >"$COMMAND_MARKER.profile"
}
export -f readlink systemctl nix nixos-version nuc-agent-restart-guard curl nix-env

fixture() {
  export FIXTURE_ROOT
  FIXTURE_ROOT=$(mktemp -d "$tmp/case.XXXXXX")
  export COMMAND_MARKER=$FIXTURE_ROOT/ran COMMAND_READY=$FIXTURE_ROOT/ready
  export GITHUB_NIX_TOKEN_FILE=$FIXTURE_ROOT/token
  export NIXOS_DEPLOY_LOCK_FILE=$FIXTURE_ROOT/deploy.lock NIXOS_DEPLOY_OWNER_FILE=$FIXTURE_ROOT/deploy.owner
  export NIXOS_DEPLOY_GIT=$FIXTURE_ROOT/git NIXOS_DEPLOY_REMOTE_MAIN=$sha
  export FAKE_GIT_LOG=$FIXTURE_ROOT/git.log FAKE_GIT_REMOTE_MAIN=$sha
  export FAKE_ACTIVE_SHA=$old FAKE_ACTIVE_REVISION="dotfiles=$old;agents-workspace=$agents"
  export FAKE_GIT_FETCH_STATUS=0 FAKE_GIT_ANCESTOR_STATUS=1 FAKE_ACTIVE_ANCESTOR_STATUS=0 FAKE_GIT_LS_REMOTE_STATUS=0
  export FAKE_ACTIVATION_PLAN=unchanged GUARD_STATUS=0 COMMAND_SLEEP=0 COMMAND_HOLD=0
  export HA_AFTER=unchanged REPAIR_HEALTH_FAIL=0 UNEXPECTED_ACTIVE=0 BASELINE_FAILED_UNIT='' FAKE_AFTER_REVISION=''
  printf 'test-token\n' >"$GITHUB_NIX_TOKEN_FILE"
  for generation in active target; do
    mkdir -p "$FIXTURE_ROOT/$generation/etc/systemd/system"
    printf '[Service]\nExecStart=/same/ha\n' >"$FIXTURE_ROOT/$generation/etc/systemd/system/home-assistant.service"
  done
  mkdir -p "$FIXTURE_ROOT/target/bin" "$FIXTURE_ROOT/target/sw/bin" "$FIXTURE_ROOT/active/bin"
  # Generated fixture scripts expand these variables when the wrapper runs them.
  # shellcheck disable=SC2016
  printf '#!%s\nprintf "%%s\\n" "$FAKE_ACTIVATION_PLAN"\n' "$BASH" >"$FIXTURE_ROOT/target/bin/switch-to-configuration"
  printf '#!%s\n' "$BASH" >"$FIXTURE_ROOT/active/bin/switch-to-configuration"
  cat >>"$FIXTURE_ROOT/active/bin/switch-to-configuration" <<'EOF'
set -euo pipefail
! flock -n "$NIXOS_DEPLOY_LOCK_FILE" true
case $1 in
  dry-activate) echo unchanged ;;
  switch) test -f "$COMMAND_MARKER.profile"; touch "$COMMAND_MARKER.restored" ;;
  *) exit 64 ;;
esac
EOF
  # shellcheck disable=SC2016
  printf '#!%s\ncat >"$COMMAND_MARKER.plan"\nexit "$GUARD_STATUS"\n' "$BASH" >"$FIXTURE_ROOT/guard"
  ln -s "$FIXTURE_ROOT/guard" "$FIXTURE_ROOT/target/sw/bin/nuc-agent-restart-guard"
  printf '#!%s\n' "$BASH" >"$FIXTURE_ROOT/git"
  cat >>"$FIXTURE_ROOT/git" <<'EOF'
set -euo pipefail
if [[ ${1:-} == -C ]]; then shift 2; fi
case ${1:-} in
  rev-parse) exit 1 ;;
  init) exit 0 ;;
  fetch)
    printf '%s\n' "$*" >>"$FAKE_GIT_LOG"
    if [[ -n ${MOVED_MAIN:-} && ${!#} == "$MOVED_MAIN" ]]; then exit "$RECHECK_FETCH_STATUS"; fi
    exit "$FAKE_GIT_FETCH_STATUS" ;;
  merge-base)
    printf '%s\n' "$*" >>"$FAKE_GIT_LOG"
    if [[ ${3:-} == "$FAKE_ACTIVE_SHA" ]]; then exit "$FAKE_ACTIVE_ANCESTOR_STATUS"; fi
    exit "$FAKE_GIT_ANCESTOR_STATUS" ;;
  ls-remote)
    if [[ ${INTERRUPT_LOOKUP:-0} == 1 && ! -e $FIXTURE_ROOT/interrupted ]]; then
      touch "$FIXTURE_ROOT/interrupted"
      exit 143
    fi
    if [[ -n ${MOVED_MAIN:-} && -e $FIXTURE_ROOT/looked-up ]]; then FAKE_GIT_REMOTE_MAIN=$MOVED_MAIN; fi
    touch "$FIXTURE_ROOT/looked-up"
    printf '%s\trefs/heads/main\n' "$FAKE_GIT_REMOTE_MAIN"
    exit "$FAKE_GIT_LS_REMOTE_STATUS" ;;
  *) exit 2 ;;
esac
EOF
  printf '#!%s\n' "$BASH" >"$FIXTURE_ROOT/nixos-rebuild"
  cat >>"$FIXTURE_ROOT/nixos-rebuild" <<'EOF'
set -euo pipefail
touch "$COMMAND_READY"
if [[ $COMMAND_HOLD == 1 ]]; then
  trap 'exit 143' TERM
  while :; do sleep 0.05; done
fi
sleep "$COMMAND_SLEEP"
printf '%s\n' "$*" >>"$COMMAND_MARKER"
if [[ ${LOCAL_HA_STATE:-} == inactive ]]; then printf 'Done. The new configuration is '; fi
exit "${COMMAND_STATUS:-0}"
EOF
  chmod +x "$FIXTURE_ROOT/git" "$FIXTURE_ROOT/nixos-rebuild" "$FIXTURE_ROOT/guard" "$FIXTURE_ROOT/target/bin/switch-to-configuration" "$FIXTURE_ROOT/active/bin/switch-to-configuration"
  approved=("--nuc-deploy-expected-main=$sha" --nuc-deploy-source-owner=test-owner "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$sha#nuc")
  preserved=(--nuc-deploy-preserve-home-assistant "--nuc-deploy-expected-main=$sha" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$sha#nuc")
  published=("--nuc-deploy-published=$sha" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$sha#nuc")
}
invoke() {
  local expected=$1 status=0
  shift
  rm -f "$COMMAND_MARKER"
  "$wrapper" "$@" >"$tmp/output" 2>"$tmp/error" || status=$?
  if [[ $expected == unhealthy ]]; then
    [[ $status != 0 && -e $COMMAND_MARKER ]] || { cat "$tmp/output" "$tmp/error" >&2; exit 1; }
    return
  fi
  if [[ $expected == rejected ]]; then
    [[ $status != 0 && ! -e $COMMAND_MARKER ]] || { cat "$tmp/output" "$tmp/error" >&2; exit 1; }
  else
    [[ $status == "$expected" ]] || { cat "$tmp/output" "$tmp/error" >&2; echo "Expected $expected, got $status" >&2; exit 1; }
    if [[ $expected == 0 ]]; then test -e "$COMMAND_MARKER"; else test ! -e "$COMMAND_MARKER"; fi
  fi
}
wait_ready() {
  for ((i=0; i<100; i++)); do if [[ -e $COMMAND_READY ]]; then return; fi; sleep 0.05; done
  echo 'Activation did not reach fixture command' >&2; exit 1
}

for mode in success activation-failure health-failure unexpected-generation revision-mismatch service-failure failed-recovery; do
  fixture
  status=0
  export COMMAND_STATUS=0
  if [[ $mode == failed-recovery ]]; then HA_AFTER=inactive; fi
  FAKE_AFTER_REVISION="dotfiles=$sha;agents-workspace=$agents"
  if [[ $mode == activation-failure || $mode == unexpected-generation ]]; then COMMAND_STATUS=4; fi
  if [[ $mode == health-failure ]]; then REPAIR_HEALTH_FAIL=1; fi
  if [[ $mode == unexpected-generation ]]; then UNEXPECTED_ACTIVE=1; fi
  if [[ $mode == revision-mismatch ]]; then FAKE_AFTER_REVISION="dotfiles=$newer;agents-workspace=$agents"; fi
  if [[ $mode == service-failure ]]; then FAKE_ACTIVATION_PLAN='would restart example.service'; BASELINE_FAILED_UNIT=example.service; fi
  "$wrapper" --nuc-deploy-repair-transaction "${approved[@]}" >"$tmp/output" 2>"$tmp/error" || status=$?
  if [[ $mode == success ]]; then
    test "$status" = 0
    grep -Fxq repair_transaction=verified "$tmp/output"
    test ! -e "$COMMAND_MARKER.profile"
  elif [[ $mode == unexpected-generation ]]; then
    test "$status" = 65
    grep -q 'unexpected active closure' "$tmp/error"
    test ! -e "$COMMAND_MARKER.profile"
  elif [[ $mode == failed-recovery ]]; then
    test "$status" = 65
    grep -Fxq repair_rollback=ha_down "$tmp/error"
    test -f "$COMMAND_MARKER.restored"
  else
    test "$status" = 65
    grep -Fxq repair_rollback=verified_previous_closure "$tmp/output"
    test -f "$COMMAND_MARKER.restored"
  fi
done
unset COMMAND_STATUS

# Retry only the interrupted read. A changed tip or a second failure must
# still stop the switch, even with a matching cached NIXOS_DEPLOY_REMOTE_MAIN.
fixture
INTERRUPT_LOOKUP=1 invoke 0 "${approved[@]}"
test "$(wc -l <"$COMMAND_MARKER")" -eq 1
fixture
INTERRUPT_LOOKUP=1 FAKE_GIT_REMOTE_MAIN=$newer invoke 65 "${approved[@]}"
fixture
FAKE_GIT_LS_REMOTE_STATUS=128 invoke 69 "${published[@]}"

fixture
COMMAND_HOLD=1 "$wrapper" --nuc-deploy-repair-transaction "${approved[@]}" >"$tmp/first.out" 2>"$tmp/first.err" & pid=$!
wait_ready
kill "$pid"; wait "$pid" || true; pid=''
grep -Fxq repair_rollback=verified_previous_closure "$tmp/first.out"
test -f "$COMMAND_MARKER.restored"

fixture
invoke 64 --nuc-deploy-repair-transaction "${published[@]}"
BASELINE_FAILED_UNIT=gatus-email.service invoke rejected --nuc-deploy-repair-transaction "${approved[@]}"

retirement_fixture() {
  fixture
  export RETIREMENT_CHECK_FAIL=0 RETIREMENT_VERIFY_FAIL=0 COMMAND_STATUS=0
  FAKE_AFTER_REVISION="dotfiles=$sha;agents-workspace=$agents"
  HA_AFTER=restarted
  FAKE_ACTIVATION_PLAN='would restart home-assistant.service'
  mkdir -p "$FIXTURE_ROOT"/{active,target}/etc/home-assistant
  touch "$FIXTURE_ROOT/active/etc/home-assistant/configuration.yaml"
  printf '[Service]\nExecStart=/alchemy/ha\n' >"$FIXTURE_ROOT/target/etc/systemd/system/home-assistant.service"
  printf '#!%s\n' "$BASH" >"$FIXTURE_ROOT/target/etc/home-assistant/family-ops-retirement"
  cat >>"$FIXTURE_ROOT/target/etc/home-assistant/family-ops-retirement" <<'EOF'
set -euo pipefail
! flock -n "$NIXOS_DEPLOY_LOCK_FILE" true
case $1 in
  check) test "$RETIREMENT_CHECK_FAIL" = 0 ;;
  verify) test "$RETIREMENT_VERIFY_FAIL" = 0 ;;
  fences) touch "$COMMAND_MARKER.fenced-recovery" ;;
  restore-links) test -f "$COMMAND_MARKER.restored"; touch "$COMMAND_MARKER.custody-restored" ;;
  *) exit 64 ;;
esac
EOF
  chmod +x "$FIXTURE_ROOT/target/etc/home-assistant/family-ops-retirement"
}
for mode in success activation-failure health-failure custody-failure unexpected-generation; do
  retirement_fixture
  status=0
  if [[ $mode == activation-failure || $mode == unexpected-generation ]]; then COMMAND_STATUS=4; fi
  if [[ $mode == health-failure ]]; then REPAIR_HEALTH_FAIL=1; fi
  if [[ $mode == custody-failure ]]; then RETIREMENT_VERIFY_FAIL=1; fi
  if [[ $mode == unexpected-generation ]]; then UNEXPECTED_ACTIVE=1; fi
  "$wrapper" "${approved[@]}" >"$tmp/output" 2>"$tmp/error" || status=$?
  if [[ $mode == success ]]; then
    test "$status" = 0
    grep -Fxq ha_retirement=verified "$tmp/output"
    test ! -e "$COMMAND_MARKER.profile"
  elif [[ $mode == unexpected-generation ]]; then
    test "$status" = 65
    test ! -e "$COMMAND_MARKER.profile"
  else
    test "$status" = 65
    grep -Fxq ha_retirement_rollback=verified_previous_closure "$tmp/output"
    test -f "$COMMAND_MARKER.custody-restored"
    test -f "$COMMAND_MARKER.fenced-recovery"
  fi
done
retirement_fixture
RETIREMENT_CHECK_FAIL=1 invoke rejected "${approved[@]}"
retirement_fixture
invoke rejected "${published[@]}"
invoke rejected "${preserved[@]}"
retirement_fixture
COMMAND_HOLD=1 "$wrapper" "${approved[@]}" >"$tmp/first.out" 2>"$tmp/first.err" & pid=$!
wait_ready
kill "$pid"; wait "$pid" || true; pid=''
grep -Fxq ha_retirement_rollback=verified_previous_closure "$tmp/first.out"
test -f "$COMMAND_MARKER.custody-restored"
unset COMMAND_STATUS

fixture
status=0
COMMAND_STATUS=4 FAKE_AFTER_REVISION="dotfiles=$sha;agents-workspace=$newer" \
  "$wrapper" "${approved[@]}" >"$tmp/output" || status=$?
test "$status" = 4
grep -Fxq "configurationRevisionAfter=dotfiles=$sha;agents-workspace=$newer" "$tmp/output"
grep -Fxq "activeSystemAfter=$FIXTURE_ROOT/target" "$tmp/output"
grep -q ha_continuity=verified_same_pid_and_start "$tmp/output"

fixture
invoke 0 "${preserved[@]}"
grep -q ha_continuity=verified_same_pid_and_start "$tmp/output"
HA_AFTER=restarted
invoke unhealthy "${approved[@]}"
printf '[Service]\nExecStart=/different/ha\n' >"$FIXTURE_ROOT/target/etc/systemd/system/home-assistant.service"
invoke rejected "${preserved[@]}"
grep -q 'protected unit home-assistant.service would change' "$tmp/error"
invoke 0 "${approved[@]}"
HA_AFTER=starting
invoke 0 "${published[@]}"
test -e "$COMMAND_MARKER.retry"
HA_AFTER=inactive
invoke unhealthy "${approved[@]}"
HA_AFTER=restarted
cp "$FIXTURE_ROOT/active/etc/systemd/system/home-assistant.service" "$FIXTURE_ROOT/target/etc/systemd/system/home-assistant.service"
printf '[Service]\nExecStart=/new/receiver\n' >"$FIXTURE_ROOT/target/etc/systemd/system/gatus-notion.service"
invoke rejected "${preserved[@]}"
grep -q 'protected unit gatus-notion.service would change' "$tmp/error"
rm "$FIXTURE_ROOT/target/etc/systemd/system/gatus-notion.service"
for FAKE_ACTIVATION_PLAN in 'would restart postgresql.service' 'reloading the following units: home-assistant.service'; do
  invoke rejected "${preserved[@]}"; grep -q 'may interrupt HA' "$tmp/error"
  invoke 0 "${approved[@]}"
  invoke 0 "${published[@]}"
done
HA_AFTER=unchanged
FAKE_ACTIVATION_PLAN=unchanged FAKE_GIT_ANCESTOR_STATUS=0
invoke 0 "${published[@]}"

fixture
mkdir -p "$FIXTURE_ROOT"/{active,target}/etc/home-assistant
echo "$sha" >"$FIXTURE_ROOT/target/etc/home-assistant/domain-revision"
echo old >"$FIXTURE_ROOT/active/etc/home-assistant/configuration.yaml"
echo new >"$FIXTURE_ROOT/target/etc/home-assistant/configuration.yaml"
invoke 64 --nuc-deploy-ha-domains "${approved[@]}"
invoke 64 --nuc-deploy-ha-domains "${preserved[@]}"
FAKE_GIT_REMOTE_MAIN=$newer FAKE_GIT_ANCESTOR_STATUS=0
invoke 0 --nuc-deploy-ha-domains "${published[@]}"
grep -Fx "switch --no-reexec --store-path $FIXTURE_ROOT/target" "$COMMAND_MARKER"
echo different >>"$FIXTURE_ROOT/target/etc/systemd/system/home-assistant.service"
invoke rejected --nuc-deploy-ha-domains "${published[@]}"
grep -q 'protected unit home-assistant.service would change' "$tmp/error"
echo "$newer" >"$FIXTURE_ROOT/active/etc/home-assistant/domain-revision"
FAKE_GIT_REMOTE_MAIN=$sha FAKE_GIT_ANCESTOR_STATUS=1
invoke rejected --nuc-deploy-ha-domains "${published[@]}"
grep -q 'descend from the active generation' "$tmp/error"

fixture
for mode in approved published; do
  args=("${approved[@]}")
  if [[ $mode == published ]]; then args=("${published[@]}"); fi
  FAKE_ACTIVATION_PLAN='would restart the following units: opnix-secrets.service' GUARD_STATUS=75
  invoke 75 "${args[@]}"
  [[ $(cat "$COMMAND_MARKER.plan") == "$FAKE_ACTIVATION_PLAN" ]]
  GUARD_STATUS=0
  invoke 0 "${args[@]}"
done
rm "$FIXTURE_ROOT/target/sw/bin/nuc-agent-restart-guard"
GUARD_STATUS=75; invoke 75 "${approved[@]}"
GUARD_STATUS=0; invoke 0 "${approved[@]}"

fixture
for stale in no yes; do
  flags=(); if [[ $stale == yes ]]; then flags=(--nuc-deploy-allow-stale); fi
  for flake in '.#nuc' github:owner/repo#nuc github:edmundmiller/dotfiles#nuc; do
    invoke 64 "${flags[@]}" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "$flake"
  done
  invoke 64 "${flags[@]}" "$FIXTURE_ROOT/nixos-rebuild" switch
  invoke 64 "${flags[@]}" "$FIXTURE_ROOT/nixos-rebuild" --rollback switch
done

fixture
COMMAND_SLEEP=3 "$wrapper" "${approved[@]}" >"$tmp/first.out" 2>"$tmp/first.err" & pid=$!
wait_ready
invoke rejected "${approved[@]}"
grep -q 'NUC deployment lock is held' "$tmp/error"; grep -q test-owner "$tmp/error"
wait "$pid"; pid=''
fixture
COMMAND_HOLD=1 "$wrapper" "${approved[@]}" >"$tmp/first.out" 2>"$tmp/first.err" & pid=$!
wait_ready
kill "$pid"; wait "$pid" || true; pid=''
rm -f "$COMMAND_READY"
invoke 0 "${approved[@]}"
fixture
invoke 0 "$FIXTURE_ROOT/nixos-rebuild" build
test ! -e "$NIXOS_DEPLOY_LOCK_FILE"

fixture
while read -r FAKE_GIT_REMOTE_MAIN FAKE_GIT_LS_REMOTE_STATUS expected; do
  invoke "$expected" --nuc-deploy-allow-stale "${preserved[@]}"
done <<EOF
$sha 0 0
$newer 0 rejected
$sha 1 rejected
not-a-sha 0 rejected
EOF
fixture
while read -r FAKE_GIT_REMOTE_MAIN FAKE_GIT_FETCH_STATUS FAKE_GIT_ANCESTOR_STATUS expected; do
  rm -f "$FAKE_GIT_LOG"
  invoke "$expected" --nuc-deploy-allow-stale "${published[@]}"
  if [[ $FAKE_GIT_REMOTE_MAIN == "$newer" && $FAKE_GIT_FETCH_STATUS == 0 ]]; then
    grep -q "merge-base --is-ancestor $sha $newer" "$FAKE_GIT_LOG"
  fi
done <<EOF
$sha 0 1 0
$newer 0 0 0
$newer 0 1 rejected
$newer 128 0 rejected
not-a-sha 0 0 rejected
EOF
# Only the thermostat capture's exact log filter, or its empty directory, may override HA.
filter='[Service]
LogFilterPatterns=~(DEBUG|INFO) .*\[(aiohomekit|homeassistant\.components\.homekit_controller)(\.|\])'
while read -r case expected; do
  fixture
  export NIXOS_DEPLOY_SYSTEMD_ROOT=$FIXTURE_ROOT/systemd
  run=$NIXOS_DEPLOY_SYSTEMD_ROOT/run/systemd/system
  dropins=$run/home-assistant.service.d
  case $case in
    control) dropins=$NIXOS_DEPLOY_SYSTEMD_ROOT/run/systemd/system.control/home-assistant.service.d ;;
    gatus) dropins=$run/gatus.service.d ;;
  esac
  mkdir -p "$dropins"
  if [[ $case != empty ]]; then printf '%s\n' "$filter" >"$dropins/91-ecobee-capture.conf"; fi
  case $case in
    changed) echo 'ExecStart=/other' >>"$dropins/91-ecobee-capture.conf" ;;
    extra) touch "$dropins/.other.conf" ;;
    renamed) mv "$dropins/91-ecobee-capture.conf" "$dropins/other.conf" ;;
    symlink) mv "$dropins/91-ecobee-capture.conf" "$run/filter"; ln -s "$run/filter" "$dropins/91-ecobee-capture.conf" ;;
    unit) touch "$run/home-assistant.service" ;;
  esac
  invoke "$expected" "${published[@]}"
  if [[ $expected != 0 ]]; then grep -q 'has a runtime override' "$tmp/error"; fi
done <<EOF
exact 0
empty 0
changed 65
extra 65
renamed 65
symlink 65
unit 65
control 65
gatus 65
EOF
# Only published whole-host rollouts may follow the fenced handoff to nuc-home.
runuser() {
  [[ ${!#} == ha-verify && $* == *emiller@192.168.1.61* ]] || return 64
  if [[ ${OWNER_FAIL:-} == before || ( ${OWNER_FAIL:-} == after && -e $COMMAND_MARKER ) ]]; then return 1; fi
  printf 'Verified nuc-home home-assistant/household nuc-configuration release=%064d\n' 1
}
export -f runuser
fixture
export NIXOS_DEPLOY_SYSTEMD_ROOT=$FIXTURE_ROOT/systemd LOCAL_HA_STATE=inactive
BASELINE_FAILED_UNIT=home-assistant.service
dropins=$NIXOS_DEPLOY_SYSTEMD_ROOT/etc/systemd/system.control/home-assistant.service.d
mkdir -p "$dropins" "$NIXOS_DEPLOY_SYSTEMD_ROOT/var/lib/nuc-cutover"
touch "$NIXOS_DEPLOY_SYSTEMD_ROOT/var/lib/nuc-cutover/home-moved"
invoke rejected "${published[@]}"
printf '[Unit]\nConditionPathExists=!/var/lib/nuc-cutover/home-moved\n' >"$dropins/90-nuc-handoff.conf"
invoke 0 "${published[@]}"
grep -Fxq ha_continuity=verified_nuc_home_release "$tmp/output"
invoke rejected "${approved[@]}"
invoke rejected --nuc-deploy-ha-domains "${published[@]}"
LOCAL_HA_STATE=active invoke rejected "${published[@]}"
OWNER_FAIL=before invoke rejected "${published[@]}"
OWNER_FAIL=after invoke unhealthy "${published[@]}"
FAKE_ACTIVATION_PLAN='would restart home-assistant.service' invoke rejected "${published[@]}"
touch "$dropins/another.conf"
invoke rejected "${published[@]}"
rm "$dropins/another.conf"
echo 'ConditionPathExists=' >>"$dropins/90-nuc-handoff.conf"
invoke rejected "${published[@]}"
unset LOCAL_HA_STATE
unset NIXOS_DEPLOY_SYSTEMD_ROOT
# Main moves between the lookup under the lock and the recheck after the build.
while read -r mode moved fetch ancestor expected message; do
  fixture
  args=("${published[@]}"); if [[ $mode == approved ]]; then args=("${approved[@]}"); fi
  # The first fetch sees unmoved main, so only the recheck may use these statuses.
  export MOVED_MAIN=$moved RECHECK_FETCH_STATUS=$fetch FAKE_GIT_ANCESTOR_STATUS=$ancestor
  invoke "$expected" "${args[@]}"
  grep -q "$message" "$tmp/error"
  if [[ $expected == 0 ]]; then
    grep -Fxq "merge-base --is-ancestor $sha $newer" "$FAKE_GIT_LOG"
    grep -Fq "github:edmundmiller/dotfiles/$sha#nuc" "$COMMAND_MARKER"
  fi
done <<EOF
published $newer 0 0 0 moved forward
published $newer 0 1 65 could not confirm
published $newer 128 0 65 could not confirm
published not-a-sha 0 0 65 could not confirm
approved $newer 0 0 65 rerun CI
EOF
unset MOVED_MAIN RECHECK_FETCH_STATUS
fixture
invoke 64 "--nuc-deploy-published=$sha" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$newer#nuc"
invoke 64 "--nuc-deploy-published=$sha" "$FIXTURE_ROOT/nixos-rebuild" --rollback switch
invoke 64 "--nuc-deploy-published=$sha" "${preserved[@]}"
invoke 64 --nuc-deploy-published=main "$FIXTURE_ROOT/nixos-rebuild" switch
for FAKE_ACTIVE_ANCESTOR_STATUS in 0 1; do
  if [[ $FAKE_ACTIVE_ANCESTOR_STATUS == 0 ]]; then expected=0; else expected=rejected; fi
  invoke "$expected" "${published[@]}"
done
FAKE_ACTIVE_ANCESTOR_STATUS=0 FAKE_ACTIVE_REVISION=unknown-generation
invoke rejected "${published[@]}"
invoke 64 --nuc-deploy-expected-main=main "$FIXTURE_ROOT/nixos-rebuild" switch
fixture
for flake in "github:edmundmiller/dotfiles/$newer#nuc" github:edmundmiller/dotfiles#nuc '.#nuc' "github:edmundmiller/dotfiles/$sha#other-host"; do
  invoke 64 "--nuc-deploy-expected-main=$sha" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "$flake"
done
echo 'NUC deployment wrapper contracts passed'
