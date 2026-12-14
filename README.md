<div align="center">

[![Made with Doom Emacs](https://img.shields.io/badge/Made_with-Doom_Emacs-blueviolet.svg?style=flat-square&logo=GNU%20Emacs&logoColor=white)](https://github.com/hlissner/doom-emacs)
[![NixOS unstable](https://img.shields.io/badge/NixOS-unstable-blue.svg?style=flat-square&logo=NixOS&logoColor=white)](https://nixos.org)
[![nix-darwin](https://img.shields.io/badge/nix--darwin-master-green.svg?style=flat-square&logo=apple&logoColor=white)](https://github.com/nix-darwin/nix-darwin)

</div>

**Hey,** you. You're finally awake. You were trying to configure your OS declaratively, right? Walked right into that NixOS ambush, same as us, and those dotfiles over there.

> **Good news, traveler!** These dotfiles now work on both NixOS and macOS. One config to rule them all, and in the darkness bind them.

```sh
# Quick taste of what you're in for:
nix run nix-darwin -- switch --flake ~/.config/dotfiles  # macOS
nixos-rebuild switch --flake .#hostname                   # NixOS
```

---

MacTraitor-Pro and Seqeratop use nix-darwin. NUC and UNAS retain their NixOS
server configurations. Linux desktop work is Omarchy-first; Meshify's
[Omarchy recovery configuration](hosts/meshify/omarchy/README.md) replaces
its retired NixOS fallback. Optional desktop modules are not an
inventory of installed tools.

[Home network](docs/runbooks/home-network.md) covers the gateway, NUC wake command,
Meshify display and stream checks, and [Steam Deck recovery](hosts/steamdeck/README.md).

The [Nix implementation guide](docs/nix-implementation.md) explains why the
NixOS hosts use upstream Nix while the Macs use Determinate, compares stable Lix,
and records the requirements for any future runtime handover.

---

## Quick start

### NixOS? I used to be an adventurer like you...

1. Acquire [NixOS 24.11][nixos] (or close enough).
2. Boot into the installer.
3. Do your partitions and mount your root to `/mnt` (or don't, I'm not your supervisor)
4. `git clone https://github.com/edmundmiller/dotfiles /etc/nixos`
5. Install NixOS: `nixos-install --root /mnt --flake /etc/nixos#XYZ`, where `XYZ` is your
   declared hostname. There is no `#generic` host; adapt a host definition for new hardware.
6. OPTIONAL: Create a sub-directory in `hosts/` for your device. See [host/nuc]
   as an example.
7. Reboot!

### macOS? Let me guess, someone stole your sweetroll.

1. Install Nix using the [Determinate Systems installer](https://github.com/DeterminateSystems/nix-installer) (it's like the official installer, but actually works):
   ```sh
   curl --proto '=https' --tlsv1.2 -sSf -L https://install.determinate.systems/nix | sh -s -- install
   ```
   Why this installer? It handles macOS quirks, enables flakes by default, and won't leave you troubleshooting for hours.
2. `git clone https://github.com/edmundmiller/dotfiles ~/.config/dotfiles`
3. `cd ~/.config/dotfiles`
4. `nix develop --command bash -c 'mise trust && mise run re'`
   - The task selects the current hostname. Set `FLAKE_HOST=MacTraitor-Pro` or
     `FLAKE_HOST=Seqeratop` before the command to choose explicitly.
5. Grab a coffee while Nix downloads the internet

## Management

Mise replaces direnv for project environments and discovers this checkout's
executable tasks in `bin/hey.d/`. `hey` is a
small compatibility spelling for `mise run`, so `hey re` still works inside the
repo. Run `mise tasks` to list commands and `mise run <task> --help` for arguments.
Related tasks use subdirectories and namespaces, such as `nuc:status` and
`ergodox:build`. Old hyphenated names remain aliases for muscle memory.

| Command                       | Description                                                      |
| ----------------------------- | ---------------------------------------------------------------- |
| `mise run rebuild`            | Rebuild this host, also available as `mise run re`               |
| `mise run upgrade`            | Update flake inputs and activate the host                        |
| `mise run rollback`           | Roll back the system generation                                  |
| `mise run gc`                 | Collect Nix garbage                                              |
| `mise run nuc:worktree build` | Build an isolated snapshot on the NUC                            |
| `mise run check`              | Validate changed work without modifying source                   |
| `mise run show`               | Show flake outputs                                               |
| `mise run dev`                | Enter the Nix development shell; use `dev full` for deploy tools |

Tasks are project-local. From elsewhere, use
`mise --cd "$DOTFILES" run re`, not a global host-discovery command.
See [mise setup and migration](docs/mise.md) for direnv migration, local overrides,
and optional project-scoped MCP access.

Use `hey check --full` for the portable suite and `hey check --platform <suite>`
for host/VM checks. `hey check --help` and `hey check --plan` explain selection.

On macOS, `hey re` also re-applies the Skillkit patch via Home Manager for any
host that enables `modules.shell.skillkit`. If you manually reinstall
`@crafter/skillkit`, run `hey skillkit-sync` to put the patch back.

## Frequently asked questions

- **How do I change the default username?**
  1. Set `USER` the first time you run `nixos-install`: `USER=myusername nixos-install --root /mnt --flake #XYZ`
  2. Or change `"emiller"` in modules/options.nix (was `"hlissner"` in the before times).
  3. For macOS: just make sure your username matches what's in the flake

- **How do I "set up my partitions"?**

  Follow the [installation guide](docs/install.md) and the target host's storage
  declaration. Do not copy another machine's partition layout blindly.

  macOS users: You can skip this part and feel smug about it.

- **Why is my build failing with homebrew errors?**

  A Homebrew activation error is a failure, not evidence of a successful switch.
  Use the guarded `hey re` workflow and [rebuild failure runbook](docs/runbooks/rebuild-failure.md).

- **How 2 flakes?**

  It wouldn't be the NixOS experience if I gave you all the answers in one,
  convenient place. But basically: everything is a flake now, resistance is futile.

[doom-emacs]: https://github.com/hlissner/doom-emacs
[nixos]: https://releases.nixos.org/?prefix=nixos/unstable/
[host/nuc]: https://github.com/edmundmiller/dotfiles/tree/main/hosts

## Usage as a flake

[![FlakeHub](https://img.shields.io/endpoint?url=https://flakehub.com/f/edmundmiller/dotfiles/badge)](https://flakehub.com/flake/edmundmiller/dotfiles)

Add dotfiles to your `flake.nix`:

```nix
{
  inputs.dotfiles.url = "https://flakehub.com/f/edmundmiller/dotfiles/*.tar.gz";

  outputs = { self, dotfiles }: {
    # Use in your outputs
  };
}

```
