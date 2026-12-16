# fnm (Fast Node Manager), initialised on first use to keep ~30ms off startup.
# https://willhbr.net/2025/01/06/lazy-load-command-completions-for-a-faster-shell-startup/
# Sourced only where modules.dev.node.useFnm is set, so not named aliases.zsh.
function fnm {
  unfunction fnm node npm npx pnpm yarn
  # mise keeps whatever was prepended to PATH after it ran ahead of its own
  # tools, so a late fnm would shadow the Node a project pins with mise. Take
  # mise's environment off, put fnm on PATH, then apply mise again on top:
  # mise's Node wins where a project selects one, fnm's everywhere else.
  # Agent shells apply mise with a bare `hook-env` and keep these functions
  # but not mise's hooks, hence the two ways back.
  local mise=
  if (( $+commands[mise] )) && [[ -n ${__MISE_DIFF-} ]]; then
    (( $+functions[_mise_hook] )) && mise=activate || mise=hook-env
    eval "$(command mise deactivate)"
  fi
  eval "$(command fnm env --use-on-cd)"
  case $mise in
    activate) eval "$(command mise activate zsh)" ;;
    hook-env) eval "$(command mise hook-env -s zsh)" ;;
  esac
  # Stubs call `fnm` with no args just to init; only invoke the real
  # binary when a subcommand was actually passed (bare `fnm` errors).
  (( $# )) && command fnm "$@"
}
# Stub functions for node/npm that trigger fnm init.
for cmd in node npm npx pnpm yarn; do
  eval "function $cmd { fnm; command $cmd \"\$@\"; }"
done
unset cmd
