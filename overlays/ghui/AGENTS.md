# ghui overlay

The `ghui` input rev in `flake.nix` and the `package-harness.json` ref must
match. Drop `patches/0001-diff-hunk-navigation.patch` once upstream ships hunk
navigation (kitlangton/ghui#43).

`bun.nix` is generated with `bun2nix` from the pinned checkout; regenerate it
when `bun.lock` changes and never edit it by hand.

Run `pkg-check ghui` after source, lock, patch, or generated dependency changes;
`hey check overlays/ghui` covers repository wiring but not the fresh-upstream
contract.
