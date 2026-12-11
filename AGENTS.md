# Dotfiles

Nix-managed macOS/NixOS configuration. Finish the requested local work and fix failures your change causes.

- Do not rebuild or activate hosts, push, publish, rotate secrets or delete data unless the user asked for it.
- Validate changes with `hey check path...` (`hey check --help`) or the focused tests under `tests/`.
- Keep secrets out of Git, logs, command arguments and Nix output.
