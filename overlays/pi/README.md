# Pi

`flake.nix` declares `github:earendil-works/pi/stable`; `flake.lock` pins its
revision and its own dependencies. The overlay exposes that official package as
`pkgs.llm-agents.pi` without upgrading sibling agents. The Pi module keeps its
runtime environment, secret preflight, and dotfiles-owned update command around
that package.

`hey pi:update VERSION` pins an exact upstream release, updates the lock and
fresh-source harness together, then rebuilds. Failed lock updates restore all
three source files. To resume tracking stable, set the input URL back to
`github:earendil-works/pi/stable` and run `nix flake update pi`.

On MacTraitor-Pro, `modules.agents.pi.roam.enable` installs the pinned, signed
Pi Roam bundle through Home Manager's copyApps at
`~/Applications/Home Manager Apps/Pi Roam.app`. Other hosts remain opted out.
The DMG URL and hash live in `packages/pi-roam/default.nix`; no Homebrew cask or
manual `/Applications` copy is needed. App preferences and login data remain
local and are not reset by packaging.
