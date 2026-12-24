# Probe local fixture remotes and execute the Blood plugin update transitions.

run_outdated() {
  local id url revision remote reachable matches plan changed=0 unreachable=0
  validate_metadata || return 1
  while IFS=$'\t' read -r id url revision; do
    verify_plugin_fixture_url "$url" "$SCRIPT_DIR"
    reachable=0
    matches=0
    if remote=$(fixture_git -C "$SCRIPT_DIR" ls-remote --exit-code "$url" HEAD </dev/null); then
      reachable=1
      remote=${remote%%[[:space:]]*}
      if [[ $remote == "$revision" ]]; then matches=1; fi
    fi
    plan="$("$OMARCHY_BLOOD_PLAN" plugin-upstream "$reachable" "$matches")" \
      || fail "Blood upstream plugin classification failed"
    case "$plan" in
      unreachable)
        unreachable=$((unreachable + 1))
        report_error "could not check upstream: $id"
        ;;
      current) ;;
      changed)
        changed=$((changed + 1))
        printf '%s: %s -> %s\n' "$id" "${revision:0:12}" "${remote:0:12}"
        ;;
      *) fail "invalid Blood upstream plugin classification" ;;
    esac
  done < <(jq -r '.plugins[] | [.id, .url, .revision] | @tsv' "$LOCKFILE")
  printf 'Plugins: %d changed upstream, %d unreachable\n' "$changed" "$unreachable"
  (( unreachable == 0 ))
}

request_plugin_update_transition() {
  local next
  next="$("$OMARCHY_BLOOD_PLAN" plugin-update "$@")" || fail "Blood plugin update transition refused ($*)"
  printf '%s\n' "$next"
}

plan_checked_out_plugin_update() {
  local phase="$1" checkout="$2" id="$3" event=manifest-invalid
  phase="$(request_plugin_update_transition "$phase" checked-out)" || return 1
  [[ $phase == validate ]] || fail "invalid Blood plugin post-checkout plan"
  if [[ $(jq -r '.id // empty' "$checkout/manifest.json" 2>/dev/null) == "$id" ]]; then event=manifest-valid; fi
  request_plugin_update_transition "$phase" "$event"
}

run_update() {
  local id url old_revision checkout new_revision phase event changed=0
  local plugin_path plugin_origin plugin_revision plugin_locked_commit plugin_tree plugin_manifest plugin_patched plugin_transport
  ERRORS=0
  WARNINGS=0
  validate_metadata || true
  (( ERRORS == 0 )) || return 1
  while IFS=$'\t' read -r -u 3 id url old_revision; do
    checkout="$TARGET_HOME/.config/omarchy/plugins/$id"
    observe_plugin admit-plugin-update "$id" "$checkout" "$url" "$old_revision"
    phase="$(request_plugin_plan admit-plugin-update)" || exit 1
    case "$phase" in
      fetch) fetch_plugin_fixture_revision "$checkout" "$url" HEAD ;;
      missing) fail "cannot update missing plugin checkout: $id" ;;
      symlink) fail "manage-blood refuses symlinked plugin path: $checkout" ;;
      dirty) fail "refusing to update dirty plugin checkout: $id" ;;
      origin) fail "plugin origin does not match lock: $id" ;;
      revision) fail "plugin revision drift must be restored before update: $id" ;;
      transport) fail "plugin transport requires a file URL below the fixture remotes directory" ;;
      *) fail "invalid Blood plugin update admission" ;;
    esac
    new_revision="$(git -C "$checkout" rev-parse FETCH_HEAD)"
    event=changed-head
    if [[ $new_revision == "$old_revision" ]]; then event=same-head; fi
    phase="$(request_plugin_update_transition "$phase" "$event")" || exit 1
    case "$phase" in
      current) continue ;;
      ancestry) ;;
      *) fail "invalid Blood fetched plugin update plan" ;;
    esac
    event=diverged
    if git -C "$checkout" merge-base --is-ancestor "$old_revision" "$new_revision"; then event=fast-forward; fi
    phase="$(request_plugin_update_transition "$phase" "$event")" || exit 1
    case "$phase" in
      diverged) fail "plugin update is not a fast-forward: $id" ;;
      review) ;;
      *) fail "invalid Blood plugin ancestry plan" ;;
    esac

    printf 'Changes for %s:\n' "$id"
    git -C "$checkout" log --oneline --no-decorate "$old_revision..$new_revision"
    git -C "$checkout" diff --stat "$old_revision..$new_revision"
    git -C "$checkout" diff --no-ext-diff --no-color "$old_revision..$new_revision"
    event=declined
    if confirm_plugin_update "$id"; then event=accepted; fi
    phase="$(request_plugin_update_transition "$phase" "$event")" || exit 1
    case "$phase" in
      skipped) printf 'update: skipped %s\n' "$id"; continue ;;
      checkout) checkout_plugin "$checkout" "$new_revision" ;;
      *) fail "invalid Blood plugin confirmation plan" ;;
    esac

    if ! phase="$(plan_checked_out_plugin_update "$phase" "$checkout" "$id")"; then
      checkout_plugin "$checkout" "$old_revision"
      return 1
    fi
    case "$phase" in
      rollback)
        checkout_plugin "$checkout" "$old_revision"
        fail "updated plugin manifest id mismatch: $id"
        ;;
      advance) write_plugin_revision "$id" "$new_revision" ;;
      *)
        checkout_plugin "$checkout" "$old_revision"
        fail "invalid Blood plugin validation plan"
        ;;
    esac
    printf 'update: advanced %s to %s\n' "$id" "${new_revision:0:12}"
    changed=$((changed + 1))
  done 3< <(jq -r '.plugins[] | [.id, .url, .revision] | @tsv' "$LOCKFILE")

  if (( changed == 0 )); then printf 'update: unchanged\n'; fi
  check_plugins
  (( ERRORS == 0 ))
}
