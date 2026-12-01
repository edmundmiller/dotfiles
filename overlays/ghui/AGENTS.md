# ghui overlay

Upstream's flake exports only a devShell. This overlay builds `pkgs.my.ghui`
from its input source and takes `inputs`, so `flake.nix` imports it explicitly
rather than through generic overlay discovery.

The input rev and `package-harness.json` ref must match. The input tracks
upstream releases; `patches/0001-diff-hunk-navigation.patch` ports
kitlangton/ghui#43 (hunk navigation and copy: `{` `}` `y` `Y`) onto the
pinned rev. Drop it if upstream ships that feature. `pkg-check ghui` covers
typecheck and targeted tests, including the carried hunk patch.

`bun.nix` is generated from the pinned checkout using `bun2nix`; regenerate it
when `bun.lock` changes. It must be copied into the source tree for relative
`@ghui/keymap` workspace paths to resolve.

Do not edit `bun.nix` by hand. Run `pkg-check ghui` after source, lock, patch, or
generated dependency changes; `hey check overlays/ghui` covers repository wiring
but not the fresh-upstream contract.
