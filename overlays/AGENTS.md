# Overlays

`pkg-list` discovers harness units; `pkg-check <unit>` validates against fresh
upstream sources. The `nix-package-patching` skill covers pin/hash/patch updates.
Host activation is separate and uses `hey`.

- `mapModules ./overlays import` accepts a file or `<name>/default.nix`.
  Supporting patches/locks belong beside the overlay, not in temporary packages.
- Prefer `overrideAttrs` preserving upstream hooks/wrappers. Preserve sibling
  attributes when overriding nested package sets.
- Customized `llm-agents` packages remain nested and are exposed to modules as
  `pkgs.my.<name>` through flake outputs, not ambiguous top-level aliases.
- A `buildNpmPackage` override changing source/lockfile must update both
  `npmDepsHash` and `npmDeps`; otherwise the upstream fixed-output derivation
  can survive. Remove upstream shrinkwrap when a local package-lock is intended.

Use `pkg-check <unit>` for any harnessed pin, hash, or patch change, then
`hey check overlays/<unit>` for repository policy and consumers. A successful
patch application is not a package build, and a package build is not activation.

## References

- [Huntley's X post](https://x.com/geoffreyhuntley/status/2107775282690330982) introduces overlays as a way to customize upstream software and links the runnable demo.
- [Huntley's Nix article](https://ghuntley.com/nix/) explains why to define a patch once in an overlay and reuse it across environments.
- [nix-demo](https://github.com/ghuntley/nix-demo) shows `overrideAttrs` patches shared by a dev shell, NixOS VM test and container, plus how to limit dependency rebuilds.
