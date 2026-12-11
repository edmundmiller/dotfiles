# Amoxide package

Keep `am` and `am-tui` in one derivation with multiple outputs, not duplicate
derivations, so they share one source/version and Cargo graph. `mainProgram`
must stay `am` so `nix run` selects the CLI.

After source, Cargo, output, or wrapper changes, build the package and
smoke-test both binaries; `nix run` checks only the declared main program.
