# Load once, before dispatch: no invocation can switch engines mid-operation.
load_blood_manage_effects() {
  BLOOD_MANAGE_MODE="$1"
  if [[ $BLOOD_MANAGE_MODE == production ]]; then
    OMARCHY_BLOOD_PLAN="${OMARCHY_BLOOD_PLAN:-$HOME/.local/libexec/meshify-omarchy/omarchy-manage-plan}"
    [[ $OMARCHY_BLOOD_PLAN == /* && -f $OMARCHY_BLOOD_PLAN && -x $OMARCHY_BLOOD_PLAN ]] \
      || fail "Blood planner unavailable: $OMARCHY_BLOOD_PLAN; run $SCRIPT_DIR/setup-omarchy-blood, or use MESHIFY_OMARCHY_ENGINE=bash to bootstrap"
    local protocol
    if ! protocol="$("$OMARCHY_BLOOD_PLAN" planner-protocol)" || [[ $protocol != meshify-omarchy-plan-v1 ]]; then
      fail "Blood planner protocol mismatch: $OMARCHY_BLOOD_PLAN; use MESHIFY_OMARCHY_ENGINE=bash to roll back"
    fi
    printf 'manage: selected Blood engine (%s)\n' "$OMARCHY_BLOOD_PLAN" >&2
    BLOOD_FIXTURE_ROOT=
  else
    (( NO_SYSTEM && NO_SECRETS )) || fail "manage-blood requires --no-system and --no-secrets"
    [[ ${OMARCHY_BLOOD_PLAN:-} == /* && -x $OMARCHY_BLOOD_PLAN ]] \
      || fail "set OMARCHY_BLOOD_PLAN to the absolute path of the built Blood planner"
    export GIT_ALLOW_PROTOCOL=''
    # shellcheck source=blood-manage/fixture-transport.sh
    source "$SCRIPT_DIR/blood-manage/fixture-transport.sh"
    configure_plugin_fixture_root
    if [[ $COMMAND == outdated || $COMMAND == update ]]; then
      [[ -n $BLOOD_FIXTURE_ROOT ]] || fail "manage-blood $COMMAND requires OMARCHY_BLOOD_FIXTURE_ROOT"
    fi
    [[ $COMMAND != outdated || $NOTIFY == 0 ]] || fail "manage-blood does not send desktop notifications"
  fi
  # shellcheck source=blood-manage/file-effects.sh
  source "$SCRIPT_DIR/blood-manage/file-effects.sh"
  # shellcheck source=blood-manage/plugin-effects.sh
  source "$SCRIPT_DIR/blood-manage/plugin-effects.sh"
  # shellcheck source=blood-manage/plugin-update-effects.sh
  source "$SCRIPT_DIR/blood-manage/plugin-update-effects.sh"
  BLOOD_UPDATE_PLUGIN=
  trap 'interrupt_blood_manage 129' HUP
  trap 'interrupt_blood_manage 130' INT
  trap 'interrupt_blood_manage 143' TERM
}

interrupt_blood_manage() {
  local code="$1"
  # Another interrupt must not interrupt checkout recovery itself.
  trap '' HUP INT TERM
  if [[ -n $BLOOD_UPDATE_PLUGIN ]]; then recover_interrupted_blood_update; fi
  printf 'manage: Blood operation interrupted (%s)\n' "$code" >&2
  exit "$code"
}
