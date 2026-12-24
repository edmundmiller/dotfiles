# Git probes and checkout effects. Transport needs explicit fixture admission.

observe_plugin() {
  local action="$1" id="$2" checkout="$3" url="$4" revision="$5" status
  plugin_path=missing
  plugin_origin=0
  plugin_revision=0
  plugin_locked_commit=0
  plugin_tree=0
  plugin_manifest=0
  plugin_patched=0
  plugin_transport=0
  if [[ $BLOOD_MANAGE_MODE == production ]] || plugin_fixture_url_allowed "$url"; then plugin_transport=1; fi
  # Keep fixture containment stricter than the production Bash checkout rules.
  if [[ $BLOOD_MANAGE_MODE == fixture && $action != check-plugin && ( -L $checkout || -L $checkout/.git ) ]]; then
    plugin_path=symlink
    return
  elif [[ ! -d $checkout/.git ]]; then
    if [[ -e $checkout ]]; then plugin_path=other; fi
    return
  fi
  plugin_path=checkout
  if [[ $id == nixfred.infomarchy ]]; then plugin_patched=1; fi
  if [[ $(git -C "$checkout" remote get-url origin 2>/dev/null) == "$url" ]]; then plugin_origin=1; fi
  if git -C "$checkout" cat-file -e "$revision^{commit}" 2>/dev/null; then plugin_locked_commit=1; fi
  if [[ $action != restore-plugin && $(git -C "$checkout" rev-parse HEAD 2>/dev/null) == "$revision" ]]; then
    plugin_revision=1
  fi
  if [[ $action == check-plugin ]]; then
    if [[ $(jq -r '.id // empty' "$checkout/manifest.json" 2>/dev/null) == "$id" ]]; then plugin_manifest=1; fi
  fi

  if (( plugin_patched )) && [[ $action != restore-plugin ]]; then
    if plugin_matches "$checkout"; then plugin_tree=1; fi
  elif status="$(git -C "$checkout" status --porcelain)" &&
    { [[ -z $status ]] || { (( plugin_patched )) && plugin_matches "$checkout"; }; }; then
    plugin_tree=1
  fi
}

request_plugin_plan() {
  local plan
  plan="$("$OMARCHY_BLOOD_PLAN" "$1" "$plugin_path" "$plugin_origin" "$plugin_revision" \
    "$plugin_locked_commit" "$plugin_tree" "$plugin_manifest" "$plugin_patched" "$plugin_transport")" \
    || fail "Blood plugin reconciliation failed ($1)"
  printf '%s\n' "$plan"
}

check_plugins() {
  local id url revision checkout plan drift
  local -a drifts
  local plugin_path plugin_origin plugin_revision plugin_locked_commit plugin_tree plugin_manifest plugin_patched plugin_transport
  while IFS=$'\t' read -r id url revision; do
    url="$(plugin_source_url "$id")"
    checkout="$TARGET_HOME/.config/omarchy/plugins/$id"
    observe_plugin check-plugin "$id" "$checkout" "$url" "$revision"
    plan="$(request_plugin_plan check-plugin)" || exit 1
    [[ -n $plan ]] || fail "empty Blood plugin check plan"
    IFS=' ' read -r -a drifts <<< "$plan"
    for drift in "${drifts[@]}"; do
      case "$drift" in
        keep) ;;
        missing) report_error "missing plugin checkout: $id" ;;
        origin) report_error "plugin origin drift: $id" ;;
        revision) report_error "plugin revision drift: $id" ;;
        locked-commit) report_error "locked plugin commit is unavailable locally: $id" ;;
        dirty) report_error "plugin checkout is dirty: $id" ;;
        manifest) report_error "plugin manifest id mismatch: $id" ;;
        *) fail "invalid Blood plugin check plan" ;;
      esac
    done
  done < <(jq -r '.plugins[] | [.id, .url, .revision] | @tsv' "$LOCKFILE")
}

publish_blood_plugin_clone() {
  local checkout="$1" stage="$2"
  [[ ! -e $checkout && ! -L $checkout ]] || fail "plugin path appeared during clone: $checkout"
  # GNU mv -nT prevents replacing even an empty directory created after the
  # probe. A skipped move can exit zero, so require ownership to transfer.
  mv -nT -- "$stage" "$checkout"
  [[ ! -e $stage ]] || fail "plugin path appeared during clone: $checkout"
}

clone_blood_plugin() (
  local checkout="$1" url="$2" id="$3" stage
  if [[ $BLOOD_MANAGE_MODE == fixture ]]; then
    clone_plugin_fixture "$checkout" "$url" "$id"
    return
  fi
  stage="$(mktemp -d "${checkout%/*}/.restore-$id.XXXXXX")"
  trap '[[ -z $stage ]] || rm -rf -- "$stage"' EXIT
  git clone --quiet -- "$url" "$stage"
  publish_blood_plugin_clone "$checkout" "$stage"
  stage=
)

fetch_blood_plugin_revision() {
  local checkout="$1" url="$2" revision="$3"
  if [[ $BLOOD_MANAGE_MODE == fixture ]]; then
    fetch_plugin_fixture_revision "$checkout" "$url" "$revision"
  else
    git -C "$checkout" fetch --quiet origin "$revision"
  fi
}

restore_plugins() {
  local id url revision checkout plan plugins="$TARGET_HOME/.config/omarchy/plugins"
  local plugin_path plugin_origin plugin_revision plugin_locked_commit plugin_tree plugin_manifest plugin_patched plugin_transport
  if [[ -n $BLOOD_FIXTURE_ROOT ]]; then verify_plugin_fixture_checkout "$plugins"; fi
  mkdir -p -- "$plugins"
  while IFS=$'\t' read -r id url revision; do
    url="$(plugin_source_url "$id")"
    checkout="$plugins/$id"
    observe_plugin restore-plugin "$id" "$checkout" "$url" "$revision"
    plan="$(request_plugin_plan restore-plugin)" || exit 1
    if [[ $plan == clone ]]; then
      clone_blood_plugin "$checkout" "$url" "$id"
      printf 'restore: cloned plugin %s\n' "$id"
      observe_plugin restore-plugin "$id" "$checkout" "$url" "$revision"
      plan="$(request_plugin_plan restore-plugin)" || exit 1
    fi
    if [[ $plan == fetch ]]; then
      fetch_blood_plugin_revision "$checkout" "$url" "$revision"
      observe_plugin restore-plugin "$id" "$checkout" "$url" "$revision"
      plan="$(request_plugin_plan restore-plugin)" || exit 1
    fi
    case "$plan" in
      checkout)
        if [[ -n $BLOOD_FIXTURE_ROOT ]]; then verify_plugin_fixture_checkout "$checkout"; fi
        checkout_plugin "$checkout" "$revision"
        ;;
      missing) fail "manage-blood cannot clone missing plugin checkout: $id" ;;
      non-git) fail "refusing to replace non-git plugin path: $checkout" ;;
      symlink) fail "manage-blood refuses symlinked plugin path: $checkout" ;;
      dirty) fail "refusing to overwrite dirty plugin checkout: $id" ;;
      origin) fail "plugin origin does not match lock: $id" ;;
      locked-commit) fail "manage-blood cannot fetch missing locked plugin commit: $id" ;;
      fetch) fail "locked plugin commit is unavailable after fixture fetch: $id" ;;
      *) fail "invalid Blood plugin restore plan" ;;
    esac
    [[ $(jq -r '.id // empty' "$checkout/manifest.json") == "$id" ]] \
      || fail "plugin manifest id does not match lock: $id"
    if (( ! NO_SYSTEM )); then omarchy plugin validate "$checkout" >/dev/null; fi
  done < <(jq -r '.plugins[] | [.id, .url, .revision] | @tsv' "$LOCKFILE")
}
