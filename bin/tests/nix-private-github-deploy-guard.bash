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
authority="Edmund Miller explicitly approves Home Assistant restart for $sha; approval=https://ampcode.com/threads/T-00000000-0000-0000-0000-000000000000"

# Retain host-wrapper safety coverage separately from real systemd's VM coverage.
readlink() {
  if [[ $* == '-f /run/current-system' ]]; then
    if [[ -e $COMMAND_MARKER ]]; then echo "$FIXTURE_ROOT/target"; else echo "$FIXTURE_ROOT/active"; fi
  else command readlink "$@"; fi
}
systemctl() {
  if [[ $1 == is-active ]]; then return 0;
  elif [[ $* == *NeedDaemonReload* ]]; then echo no;
  else printf '%s\n' MainPID=123 ActiveEnterTimestampMonotonic=456; fi
}
nix() {
  if flock -n "$NIXOS_DEPLOY_LOCK_FILE" true; then return 91; fi
  printf '%s\n' "$FIXTURE_ROOT/target"
}
nixos-version() { printf '%s\n' "$FAKE_ACTIVE_REVISION"; }
nuc-agent-restart-guard() { "$FIXTURE_ROOT/guard" "$@"; }
export -f readlink systemctl nix nixos-version nuc-agent-restart-guard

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
  printf 'test-token\n' >"$GITHUB_NIX_TOKEN_FILE"
  for generation in active target; do
    mkdir -p "$FIXTURE_ROOT/$generation/etc/systemd/system"
    printf '[Service]\nExecStart=/same/ha\n' >"$FIXTURE_ROOT/$generation/etc/systemd/system/home-assistant.service"
  done
  mkdir -p "$FIXTURE_ROOT/target/bin" "$FIXTURE_ROOT/target/sw/bin"
  # Generated fixture scripts expand these variables when the wrapper runs them.
  # shellcheck disable=SC2016
  printf '#!%s\nprintf "%%s\\n" "$FAKE_ACTIVATION_PLAN"\n' "$BASH" >"$FIXTURE_ROOT/target/bin/switch-to-configuration"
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
  fetch) printf '%s\n' "$*" >>"$FAKE_GIT_LOG"; exit "$FAKE_GIT_FETCH_STATUS" ;;
  merge-base)
    printf '%s\n' "$*" >>"$FAKE_GIT_LOG"
    if [[ ${3:-} == "$FAKE_ACTIVE_SHA" ]]; then exit "$FAKE_ACTIVE_ANCESTOR_STATUS"; fi
    exit "$FAKE_GIT_ANCESTOR_STATUS" ;;
  ls-remote)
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
EOF
  chmod +x "$FIXTURE_ROOT/git" "$FIXTURE_ROOT/nixos-rebuild" "$FIXTURE_ROOT/guard" "$FIXTURE_ROOT/target/bin/switch-to-configuration"
  approved=("--nuc-deploy-expected-main=$sha" "--nuc-deploy-ha-restart-authority=$authority" --nuc-deploy-source-owner=test-owner "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$sha#nuc")
  preserved=("--nuc-deploy-expected-main=$sha" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$sha#nuc")
  published=("--nuc-deploy-published=$sha" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "github:edmundmiller/dotfiles/$sha#nuc")
}
invoke() {
  local expected=$1 status=0
  shift
  rm -f "$COMMAND_MARKER"
  "$wrapper" "$@" >"$tmp/output" 2>"$tmp/error" || status=$?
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

fixture
invoke 0 "${preserved[@]}"
grep -q ha_continuity=verified_same_pid_and_start "$tmp/output"
printf '[Service]\nExecStart=/different/ha\n' >"$FIXTURE_ROOT/target/etc/systemd/system/home-assistant.service"
invoke rejected "${preserved[@]}"
grep -q 'protected unit home-assistant.service would change' "$tmp/error"
cp "$FIXTURE_ROOT/active/etc/systemd/system/home-assistant.service" "$FIXTURE_ROOT/target/etc/systemd/system/home-assistant.service"
printf '[Service]\nExecStart=/new/receiver\n' >"$FIXTURE_ROOT/target/etc/systemd/system/gatus-notion.service"
invoke rejected "${preserved[@]}"
grep -q 'protected unit gatus-notion.service would change' "$tmp/error"
rm "$FIXTURE_ROOT/target/etc/systemd/system/gatus-notion.service"
for FAKE_ACTIVATION_PLAN in 'would restart postgresql.service' 'reloading the following units: home-assistant.service'; do
  invoke rejected "${preserved[@]}"; grep -q 'may interrupt HA' "$tmp/error"
done
FAKE_ACTIVATION_PLAN=unchanged FAKE_GIT_ANCESTOR_STATUS=0
invoke 0 "${published[@]}"
invoke 64 --nuc-deploy-ha-restart-authority=approval "${published[@]}"

fixture
mkdir -p "$FIXTURE_ROOT"/{active,target}/etc/home-assistant
echo "$sha" >"$FIXTURE_ROOT/target/etc/home-assistant/domain-revision"
echo old >"$FIXTURE_ROOT/active/etc/home-assistant/configuration.yaml"
echo new >"$FIXTURE_ROOT/target/etc/home-assistant/configuration.yaml"
invoke 64 --nuc-deploy-ha-domains "${approved[@]}"
invoke 64 --nuc-deploy-ha-domains "${preserved[@]}"
FAKE_GIT_REMOTE_MAIN=$newer FAKE_GIT_ANCESTOR_STATUS=0
invoke 0 --nuc-deploy-ha-domains "${published[@]}"
grep -Fx "switch --store-path $FIXTURE_ROOT/target" "$COMMAND_MARKER"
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
invoke 64 --nuc-deploy-preserve-home-assistant "${approved[@]}"
invoke 64 "${approved[@]:0:2}" --nuc-deploy-preserve-home-assistant "${approved[@]:2}"
invoke 64 '--nuc-deploy-ha-restart-authority= ' "$FIXTURE_ROOT/nixos-rebuild" switch
invoke 0 "${approved[@]}"
for invalid in ship approval "${authority//$sha/$newer}" "${authority/Edmund Miller/Another operator}" "${authority%%; approval=*}" "${authority/https:/http:}" "$authority extra text"; do
  invoke 64 "--nuc-deploy-expected-main=$sha" "--nuc-deploy-ha-restart-authority=$invalid" "${approved[@]:2}"
done
for stale in no yes; do
  flags=(); if [[ $stale == yes ]]; then flags=(--nuc-deploy-allow-stale); fi
  for flake in '.#nuc' github:owner/repo#nuc github:edmundmiller/dotfiles#nuc; do
    invoke 64 "--nuc-deploy-ha-restart-authority=$authority" "${flags[@]}" "$FIXTURE_ROOT/nixos-rebuild" switch --flake "$flake"
  done
  invoke 64 "--nuc-deploy-ha-restart-authority=$authority" "${flags[@]}" "$FIXTURE_ROOT/nixos-rebuild" switch
  invoke 64 "--nuc-deploy-ha-restart-authority=$authority" "${flags[@]}" "$FIXTURE_ROOT/nixos-rebuild" --rollback switch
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
