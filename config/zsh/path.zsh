# Canonical PATH order: mise shims, managed Nix profiles, then user/tool bins.
# Prevent stale npm/bun installs from shadowing managed Codex and Herdr.
# Shims come first so non-interactive shells use a project's pinned tools (mise
# runs dependency installs with the inherited PATH). Outside a project with that
# tool pinned, a shim falls through to the next entry, so Nix still wins there.
typeset -U path PATH
path=(
  ${MISE_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/mise}/shims
  /etc/profiles/per-user/$USER/bin
  /run/wrappers/bin
  /run/current-system/sw/bin
  $HOME/.nix-profile/bin
  $XDG_CONFIG_HOME/dotfiles/bin
  $HOME/.pi/agent/bin
  ${BUN_INSTALL:-$HOME/.bun}/bin
  $HOME/.local/bin
  $HOME/.pixi/bin
  $HOME/.cargo/bin
  $path
)
