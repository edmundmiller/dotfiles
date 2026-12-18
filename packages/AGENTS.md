# Packages

Use the `nix-package-patching` skill for updates. Carry upstream changes as
ordered plain patches listed in `package-harness.json` (read by
`default.nix`) or `default.nix`, not large inline source rewrites.

Put each check where it belongs: AST rules in `ast-grep/rules/`, cross-file or
path policy in root tests and flake checks, implementation tests beside the
tool, upstream checks in the package harness.

Verify in this order: the package's focused tests, then `hey check
packages/<name>` for repository policy and workspace consumers, then
`pkg-check <unit>` when the package carries upstream source or patches. Build
the package when runtime files or wrappers changed; activation is a separate
step.
