# File transport is opt-in and scoped to a disposable module, home and remote tree.

configure_plugin_fixture_root() {
  BLOOD_FIXTURE_ROOT=
  [[ -n ${OMARCHY_BLOOD_FIXTURE_ROOT:-} ]] || return 0
  local root module caller
  [[ $OMARCHY_BLOOD_FIXTURE_ROOT == /* ]] || fail "OMARCHY_BLOOD_FIXTURE_ROOT must be absolute"
  root="$(realpath -e -- "$OMARCHY_BLOOD_FIXTURE_ROOT")" || fail "missing Blood fixture root"
  module="$(realpath -e -- "$SCRIPT_DIR")"
  caller="$(realpath -e -- "$HOME")"
  [[ -d $root && $root != / && $module == "$root/"* && $TARGET_HOME == "$root/"* && $caller == "$root/"* ]] \
    || fail "Blood plugin fixtures require module, target home and HOME below OMARCHY_BLOOD_FIXTURE_ROOT"
  BLOOD_FIXTURE_ROOT="$root"
}

plugin_fixture_url_allowed() {
  local url="$1" path canonical
  [[ -n $BLOOD_FIXTURE_ROOT && $url == file:///* ]] || return 1
  path="${url#file://}"
  # No encoded components or alternate URL interpretation. Require a
  # canonical, unescaped absolute path below the fixture's remotes directory.
  [[ $path =~ ^/[a-zA-Z0-9_./\ -]+$ ]] || return 1
  canonical="$(realpath -m -- "$path")" || return 1
  [[ $path == "$canonical" && $canonical == "$BLOOD_FIXTURE_ROOT/remotes/"* ]]
}

fixture_git() {
  GIT_ALLOW_PROTOCOL=file GIT_TERMINAL_PROMPT=0 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null \
    timeout --foreground 25s git "$@"
}

verify_plugin_fixture_url() {
  local url="$1" directory="$2" effective
  plugin_fixture_url_allowed "$url" || fail "plugin transport requires a file URL below the fixture remotes directory"
  effective="$(fixture_git -C "$directory" ls-remote --get-url -- "$url")" \
    || fail "could not resolve fixture plugin URL"
  [[ $effective == "$url" ]] || fail "refusing rewritten fixture plugin URL"
}

verify_plugin_fixture_checkout() {
  local checkout="$1" canonical
  canonical="$(realpath -m -- "$checkout")" || fail "could not resolve fixture plugin checkout"
  [[ $canonical == "$checkout" && $canonical == "$TARGET_HOME/"* && ! -L $checkout/.git ]] \
    || fail "refusing redirected fixture plugin checkout"
}

fetch_plugin_fixture_revision() {
  local checkout="$1" url="$2" ref="$3"
  verify_plugin_fixture_checkout "$checkout"
  verify_plugin_fixture_url "$url" "$checkout"
  [[ $(fixture_git -C "$checkout" remote get-url origin) == "$url" ]] \
    || fail "refusing redirected fixture plugin origin"
  fixture_git -C "$checkout" fetch --quiet origin "$ref"
}

clone_plugin_fixture() (
  local checkout="$1" url="$2" id="$3" stage
  verify_plugin_fixture_checkout "$checkout"
  verify_plugin_fixture_url "$url" "$SCRIPT_DIR"
  stage="$(mktemp -d "${checkout%/*}/.restore-$id.XXXXXX")"
  trap 'rm -rf -- "$stage"' EXIT
  fixture_git -C "$SCRIPT_DIR" clone --quiet -- "$url" "$stage"
  [[ ! -e $checkout && ! -L $checkout ]] || fail "plugin path appeared during fixture clone: $id"
  mv -T -- "$stage" "$checkout"
)
