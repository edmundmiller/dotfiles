# Only the side-by-side entrypoint sources these overrides.
# Filesystem probes and mutations stay here; the Blood planner receives facts only.

observe_declared_file() {
  local action="$1" source="$2" target="$3" expected_mode="$4" format="$5"
  local target_path="$TARGET_HOME/$target"
  file_kind=missing
  file_content_matches=0
  file_mode_matches=0
  file_format_valid=1
  file_actual_mode=
  if [[ -L $target_path ]]; then
    file_kind=symlink
    return
  elif [[ ! -f $target_path ]]; then
    if [[ -e $target_path ]]; then file_kind=other; fi
    return
  fi
  file_kind=regular
  if cmp -s -- "$source" "$target_path"; then file_content_matches=1; fi
  if [[ $action != snapshot-file ]]; then
    file_actual_mode="$(stat -c '%a' "$target_path")"
    if [[ $file_actual_mode == "${expected_mode#0}" ]]; then file_mode_matches=1; fi
  fi
  if [[ $format == json ]] && ! jq empty "$target_path" >/dev/null 2>&1; then
    file_format_valid=0
  fi
}

request_declared_file_plan() {
  # Use the observations in the calling loop's local scope.
  local result
  result="$("$OMARCHY_BLOOD_PLAN" "$1" "$file_kind" "$file_content_matches" "$file_mode_matches" "$file_format_valid")" \
    || fail "Blood file reconciliation failed ($1)"
  printf '%s\n' "$result"
}

check_files() {
  local source target expected_mode format plan
  local file_kind file_content_matches file_mode_matches file_format_valid file_actual_mode
  while IFS=$'\t' read -r source target expected_mode format; do
    source="$SCRIPT_DIR/$source"
    if [[ $target == .config/omarchy/shell.json ]]; then source="$SHELL_CONFIG"; fi
    observe_declared_file check-file "$source" "$target" "$expected_mode" "$format"
    plan="$(request_declared_file_plan check-file)" || exit 1
    case "$plan" in
      keep) ;;
      missing) report_error "missing declared file: $target" ;;
      content | mode | format | 'content mode' | 'content format' | 'mode format' | 'content mode format')
        if [[ " $plan " == *' content '* ]]; then report_error "declared file drift: $target"; fi
        if [[ " $plan " == *' mode '* ]]; then
          report_error "mode drift for $target: expected ${expected_mode#0}, got $file_actual_mode"
        fi
        if [[ " $plan " == *' format '* ]]; then report_error "invalid JSON in declared file: $target"; fi
        ;;
      *) fail "invalid Blood check plan" ;;
    esac
  done < <(jq -r '.files[] | [.source, .target, .mode, (.format // "text")] | @tsv' "$MANIFEST")
}

restore_files() {
  local source target expected_mode target_path plan changed=0
  local file_kind file_content_matches file_mode_matches file_format_valid file_actual_mode
  while IFS=$'\t' read -r source target expected_mode; do
    target_path="$TARGET_HOME/$target"
    source="$SCRIPT_DIR/$source"
    if [[ $target == .config/omarchy/shell.json ]]; then source="$SHELL_CONFIG"; fi
    observe_declared_file restore-file "$source" "$target" "$expected_mode" text
    plan="$(request_declared_file_plan restore-file)" || exit 1
    case "$plan" in
      keep) continue ;;
      refuse-symlink) fail "refusing to replace symlinked declared file: $target" ;;
      'backup install' | install) ;;
      *) fail "invalid Blood restore plan" ;;
    esac
    # The planner is a subprocess. Refuse obvious path-kind changes in that
    # window rather than applying an install without the required backup.
    [[ ! -L $target_path ]] || fail "refusing to replace symlinked declared file: $target"
    if [[ $plan == 'backup install' ]]; then
      [[ -f $target_path ]] || fail "declared file changed during restore planning: $target"
      backup_live_file "$target"
    else
      [[ ! -f $target_path ]] || fail "declared file changed during restore planning: $target"
    fi
    mkdir -p -- "$(dirname "$target_path")"
    install -m "$expected_mode" -- "$source" "$target_path"
    printf 'restore: installed %s\n' "$target"
    changed=$((changed + 1))
  done < <(jq -r '.files | sort_by(.target == ".config/omarchy/shell.json")[] | [.source, .target, .mode] | @tsv' "$MANIFEST")
  if (( changed == 0 )); then
    printf 'restore: unchanged\n'
  else
    printf 'restore: changed %d file(s)\n' "$changed"
  fi
}

run_snapshot() {
  local source target source_mode plan changed=0
  local file_kind file_content_matches file_mode_matches file_format_valid file_actual_mode
  ERRORS=0
  WARNINGS=0
  validate_metadata || true
  (( ERRORS == 0 )) || return 1
  check_inventory
  plan="$("$OMARCHY_BLOOD_PLAN" snapshot-inventory "$ERRORS")" || fail "Blood snapshot inventory decision failed"
  case "$plan" in
    allow) ;;
    refuse)
      printf 'snapshot: refused (%d unclassified or invalid path(s))\n' "$ERRORS" >&2
      return 1
      ;;
    *) fail "invalid Blood snapshot inventory plan" ;;
  esac

  while IFS=$'\t' read -r source target source_mode; do
    observe_declared_file snapshot-file "$SCRIPT_DIR/$source" "$target" "$source_mode" text
    plan="$(request_declared_file_plan snapshot-file)" || exit 1
    case "$plan" in
      keep) continue ;;
      refuse-file)
        report_error "cannot snapshot missing or non-regular declared file: $target"
        continue
        ;;
      capture) ;;
      *) fail "invalid Blood snapshot file plan" ;;
    esac
    if [[ ! -f $TARGET_HOME/$target || -L $TARGET_HOME/$target ]]; then
      report_error "cannot snapshot missing or non-regular declared file: $target"
      continue
    fi
    install -m "$source_mode" -- "$TARGET_HOME/$target" "$SCRIPT_DIR/$source"
    printf 'snapshot: captured %s\n' "$target"
    changed=$((changed + 1))
  done < <(jq -r '.files[] | [.source, .target, .sourceMode] | @tsv' "$MANIFEST")

  (( ERRORS == 0 )) || return 1
  if (( changed == 0 )); then
    printf 'snapshot: unchanged\n'
  else
    printf 'snapshot: changed %d file(s)\n' "$changed"
  fi
}
