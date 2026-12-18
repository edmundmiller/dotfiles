---
purpose: Describe the dotfiles flake, module system, hosts, packages, and deployment topology.
applies_to: Architecture changes or orientation across repository subsystems.
entrypoint: Read the matching architecture section and inspect its named source path.
verification: Run the documented live command for the affected subsystem.
update_when: Flake outputs, modules, hosts, packages, or external dependencies change.
---

# Dotfiles Architecture

> A nix-darwin / NixOS dotfiles repository using flake-parts, home-manager, deploy-rs, and agenix.

## Architecture Diagram

See [`architecture.mermaid`](./architecture.mermaid) for the full visual, or view inline:

```mermaid
graph TB
  subgraph Inputs["Key Flake Inputs"]
    nixpkgs["nixpkgs"]
    home_manager["home-manager"]
    nix_darwin["nix-darwin"]
    agenix["agenix"]
    opnix["opnix"]
    deploy_rs["deploy-rs"]
    skills_catalog["skills-catalog"]
  end

  flake["flake.nix<br/>(flake-parts)"]
  Inputs --> flake

  flake --> darwin["Darwin hosts<br/>mactraitorpro · seqeratop"]
  flake --> nixos["NixOS hosts<br/>nuc · unas"]
  flake --> modules["modules/"]
  flake --> packages["packages/ · packages/pi-packages/"]
  flake --> deploy["deploy-rs"]

  modules --> shell["shell/"]
  modules --> editors["editors/"]
  modules --> services["services/"]
  modules --> desktop["desktop/"]

  deploy -->|SSH + remoteBuild| nixos
```

## Flake Structure

The repository is a single Nix flake (`flake.nix`) built with **flake-parts**. Key outputs:

| Output                 | Description                                                        |
| ---------------------- | ------------------------------------------------------------------ |
| `darwinConfigurations` | macOS system configs (MacTraitor-Pro, Seqeratop)                   |
| `nixosConfigurations`  | NixOS system configs (nuc, unas and NUC rollout variants)          |
| `deploy.nodes`         | deploy-rs targets for remote deployment                            |
| `packages`             | Custom Nix derivations (zele, hunk, zunit, …)                      |
| `overlays`             | `pkgs.unstable` and `pkgs.my` (custom packages)                    |
| `devShells`            | Development shells (`default`, `full`, `agent`, `display-devices`) |
| `checks`               | deploy-rs validation, zunit tests, HA assertions                   |
| `templates`            | Starter config (`minimal`)                                         |

## Module System

All configuration lives under `modules/`, organized by domain:

```
modules/
├── shell/          # zsh, git, jj, native Herdr, 1password, ssh, mise
├── editors/        # emacs, vim, helix, VS Code, file associations
├── dev/            # node, python, rust, R, lua, nix, shell, nextflow
├── desktop/        # apps, browsers, terminals (ghostty), media, macos
│   ├── apps/       # raycast, discord, mail
│   ├── term/       # ghostty
│   └── macos/      # macOS-specific (homebrew, defaults)
├── services/       # hass, jellyfin, homepage, containers, tailscale, gatus, …
├── hardware/       # bluetooth, filesystem, audio
├── themes/         # alucard theme (stylix-based)
├── agenix/         # Secret declarations
├── options.nix     # Custom module options (modules.*)
├── darwin-base.nix # Shared Darwin defaults
└── nixos-base.nix  # Shared NixOS defaults
```

### How Modules Work

Each module declares options under `modules.<domain>.<name>` (e.g., `modules.shell.git.enable`). Host configs in `hosts/` set these options to compose the desired system.

The root `default.nix` imports all modules with **platform filtering** — NixOS-only modules (hardware, server services) are excluded on Darwin, and Darwin-only modules (homebrew casks) are excluded on NixOS.

### Config Files

Application dotfiles live in `config/`, including Ghostty, native Herdr, Git, zsh, Neovim, lazygit and agents. Modules wire them into the system through Home Manager's `home.configFile` or `home.file`.

**Config files are read-only at their target path.** Edit the source in `config/`, then rebuild.

## Host Configurations

### Darwin Hosts (aarch64-darwin)

| Host              | Machine              | User           | Notable                                             |
| ----------------- | -------------------- | -------------- | --------------------------------------------------- |
| **mactraitorpro** | Personal MacBook Pro | `emiller`      | Full desktop: emacs, ghostty, homebrew casks        |
| **seqeratop**     | Work MacBook Pro     | `edmundmiller` | Similar to mactraitorpro + conda for bioinformatics |

Darwin hosts are built with `nix-darwin` and configured inline in `flake.nix` (not via `lib/nixos.nix`).

### NixOS Hosts (x86_64-linux)

| Host     | Machine                 | User      | Notable                                            |
| -------- | ----------------------- | --------- | -------------------------------------------------- |
| **nuc**  | Intel NUC (home server) | `emiller` | Home Assistant, Jellyfin, Homepage, Gatus          |
| **unas** | NAS                     | `emiller` | Btrfs, Syncthing, Time Machine backup, NFS exports |

Meshify uses its [Omarchy recovery configuration](../hosts/meshify/omarchy/README.md).
Its NixOS fallback is retired and no longer exported by the flake. Former
hardware and storage declarations remain under `hosts/meshify/` as historical
evidence. The server configurations remain NixOS.

NixOS hosts are built via `lib/nixos.nix` → `mkHost`, which adds opnix and skills-catalog modules.

### Media runs on the NUC, files live on UNAS

The NUC runs every media application and keeps its database, configuration and cache locally.
For media, [UNAS](../hosts/unas/README.md) only serves Btrfs subvolumes over NFSv4.2.
The NUC mounts each `unas.home:` export at the same absolute path, except for audiobooks.
NFS uses numeric identities with root squashing. Test access as the service, not as root.

| NUC service                                                 | UID:GID                            | NAS access                                                                             |
| ----------------------------------------------------------- | ---------------------------------- | -------------------------------------------------------------------------------------- |
| [qBittorrent](../modules/services/qb.nix) in `container@qb` | `1000:100`                         | Writes `/data/media/downloads/incomplete` and `complete` on the downloads share.       |
| [Sonarr](../hosts/nuc/sonarr.nix)                           | `274:274`, supplementary GID `100` | Reads `/data/media/downloads` and imports into `/data/media/video/shows`.              |
| [Radarr](../hosts/nuc/radarr.nix)                           | `275:275`, supplementary GID `100` | Reads `/data/media/downloads` and imports into `/data/media/video/movies`.             |
| [Jellyfin](../hosts/nuc/jellyfin.nix)                       | `995:993`                          | Reads `/data/media/video/shows` and `/data/media/video/movies` as read-only libraries. |
| [Audiobookshelf](../hosts/nuc/audiobookshelf.nix)           | `994:992`                          | Uses `/data/media/books/audiobooks` mounted at `/audiobooks` for `main` and `private`. |
| Prowlarr                                                    | Dynamic UID/GID                    | No share. It syncs indexers to Sonarr and Radarr over HTTP.                            |

Keep the downloader in its private network with torrent traffic bound to `tailscale0`.
Only the downloads share enters the container. Keep Inbox separate. New torrents start
stopped. Once started, Sonarr and Radarr can read the same completed paths without
remote path mappings. Imports cross Btrfs subvolumes, so budget for a copy while the
download remains. Jellyfin scans the libraries, never the download directory.

#### If a library disappears

`RequiresMountsFor` orders startup after the mounts. `BindsTo` stops the dependent
service when a mount unit goes inactive. The downloader uses these dependencies on
the host container. Sonarr, Radarr, Jellyfin, Audiobookshelf and its media backup also
check the exact `unas.home:` source and `nfs4` type before starting. A local directory
or a different filesystem fails that check. Losing either video share stops Jellyfin;
losing downloads stops both importers and the downloader, but leaves playback available.

A network outage can leave a hard NFS mount active with I/O waiting for the server.
It does not redirect writes to the NUC. Restore connectivity first. Check `findmnt -t nfs4 -o TARGET,SOURCE,FSTYPE`
and `systemctl show -p BindsTo -p RequiresMountsFor sonarr radarr jellyfin audiobookshelf container@qb`.
Restore missing mounts before starting affected services. Never point a library at a local fallback.

### Shared Host Configs

- `hosts/_home.nix` — Common home-manager settings for interactive machines
- `hosts/_server.nix` — Common server baseline (disko patterns, hardening)

## Secrets Management

### agenix (NixOS hosts)

Encrypted `.age` files in `hosts/nuc/secrets/`. Decrypted at activation time via host SSH keys. Used for:

- Service tokens (HA, monitoring, and automation API keys)
- User passwords
- Environment files for services (homepage, lubelogger, speedtest-tracker)

### opnix (1Password integration)

Reads secrets from 1Password vaults at build/activation time via a service account token bootstrapped at `/etc/opnix-token`. Used on both Darwin and NixOS hosts for:

- Obsidian Sync credentials
- Agent API keys
- Xiaomi device tokens

### Relationship

agenix handles static server secrets (encrypted in git). opnix handles dynamic secrets that rotate in 1Password. Services consume the stores through host-specific wiring.

## Deployment Topology

```
┌─────────────────────────────────────────────────────────────┐
│  Developer Machine (mactraitorpro / seqeratop)              │
│                                                             │
│  darwin-rebuild switch --flake .     (local rebuild)        │
│  deploy .#nuc                        (remote via SSH)       │
│  deploy .#unas                       (remote via SSH)       │
└──────────────┬──────────────────────────┬───────────────────┘
               │ SSH + remoteBuild        │ SSH + remoteBuild
               │ magic rollback           │ magic rollback
               ▼                          ▼
        ┌──────────────┐          ┌──────────────┐
        │     nuc      │          │     unas     │
        │  (services)  │          │    (NAS)     │
        └──────────────┘          └──────────────┘
```

**deploy-rs** provides:

- **Remote builds** — builds happen on the target machine (no cross-compilation)
- **Magic rollback** — auto-reverts if the new config breaks SSH connectivity
- SSH-based activation as root (`sshUser = "emiller"`, `user = "root"`)

Darwin hosts use local `darwin-rebuild switch` (deploy-rs wraps this but rollback isn't supported on macOS).

## Packages

### Nix Packages (`packages/`)

Custom derivations available as `pkgs.my.*` via the default overlay. ~40 packages including:

- **zele** — CLI tool (patched upstream)
- **druk** — terminal code editor (`modules.shell.druk`)
- **zunit** — Zsh unit test framework

### TypeScript Packages (`packages/pi-packages/`)

Bun workspace monorepo with Pi agent extensions:

- **pi-dcp**, **pi-qmd** — agent tool extensions
- **pi-beads**, **pi-context-repo** — context and issue tracking
- **pi-bash-live-view**, **pi-non-interactive** — terminal interaction
- Shared `tsconfig.base.json`, tested via `packages/pi-packages/tests/`

### Skills Catalog (`skills/`)

**Child flake** that pins remote agent skill repositories and exposes them as a home-manager module. Shared defaults are synced to `~/.agents/skills/`; target-specific skills use each runtime's own skill directory.

After changing `skills/flake.nix` or `skills/flake.lock`, run `hey skills-sync` from the repo root to sync the parent lock and rebuild.

## External Service Dependencies

| Service              | Purpose                                           | Used By                       |
| -------------------- | ------------------------------------------------- | ----------------------------- |
| **1Password**        | Secret management (opnix service account)         | All hosts                     |
| **GitHub**           | Source repo, deploy-rs target, agent integrations | All hosts                     |
| **Tailscale**        | Mesh VPN connecting all machines                  | nuc, unas                     |
| **healthchecks.io**  | Cron/service uptime monitoring                    | nuc (gatus, obsidian-sync, …) |
| **Linear**           | Issue tracking and agent integrations             | nuc                           |
| **Telegram**         | Monitoring notifications                          | nuc                           |
| **Obsidian Sync**    | Headless vault synchronization                    | nuc                           |
| **Cachix / Numtide** | Nix binary caches                                 | All hosts                     |

## Development Workflow

```bash
# Enter dev shell (linters + deploy-rs + pre-commit hooks)
nix develop

# Rebuild local Darwin system
sudo /run/current-system/sw/bin/darwin-rebuild switch --flake .

# Deploy to remote NixOS host
deploy .#nuc

# Run checks
nix flake check

# Format code
nix fmt
```

The `bin/hey` CLI wrapper provides shorthand for common operations.
