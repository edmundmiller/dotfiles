# flake.nix
#
# Author:  Edmund Miller <edmund.a.miller@gmail.com>
# URL:     https://github.com/edmundmiller/dotfiles
# License: MIT
#
# Welcome to ground zero. Where the whole flake gets set up and all its modules
# are loaded.
{
  description = "A grossly incandescent nixos config.";

  nixConfig = {
    extra-experimental-features = [ "dynamic-derivations" ];
    extra-substituters = [ "https://cache.numtide.com" ];
    extra-trusted-public-keys = [
      "niks3.numtide.com-1:DTx8wZduET09hRmMtKdQDxNNthLQETkc/yaX7M4qK0g="
    ];
  };

  inputs = {
    # Core dependencies.
    # Two inputs so I can track them separately at different rates.
    nixpkgs.url = "nixpkgs/nixos-unstable"; # Using unstable for 25.05 compatibility
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable"; # for packages on the edge
    # jj 0.46 needs Rust 1.97.1; upgrade it without moving the host package set.
    nixpkgs-jj.url = "github:NixOS/nixpkgs/31ecbaca1bdefa45dffc409f0250bd8039ea0010";
    nixpkgs-node.url = "nixpkgs/nixos-25.11"; # newer Node 24 LTS while nixos-unstable catches up
    # Temporary Sundown rollout pin: keep the running HA 2026.12.2 build.
    # Restore nixos-unstable-small (714c2803) at the next approved HA restart.
    nixpkgs-hass.url = "github:NixOS/nixpkgs/c794b77c26cced30be97f482ad05f232364bfd38";
    home-manager.url = "github:nix-community/home-manager/master";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
    # Branch must match nixpkgs' release (lib.version); master tracks the next one.
    nix-darwin.url = "github:nix-darwin/nix-darwin/nix-darwin-26.11";
    nix-darwin.inputs.nixpkgs.follows = "nixpkgs";
    determinate.url = "https://flakehub.com/f/DeterminateSystems/determinate/3";
    determinate.inputs.nixpkgs.follows = "nixpkgs";
    nix-apple-container.url = "github:halfwhey/nix-apple-container";
    nix-apple-container.inputs.nixpkgs.follows = "nixpkgs";
    darwin-login-items.url = "github:uncenter/nix-darwin-login-items";

    # Utils
    agenix.url = "github:ryantm/agenix";
    agenix.inputs.nixpkgs.follows = "nixpkgs";
    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "nixpkgs";
    flake-parts.url = "github:hercules-ci/flake-parts";
    # NOTE https://github.com/danth/stylix/issues/359
    stylix.url = "github:danth/stylix/master";
    stylix.inputs.nixpkgs.follows = "nixpkgs";
    treefmt-nix.url = "github:numtide/treefmt-nix";
    git-hooks.url = "github:cachix/git-hooks.nix";
    git-hooks.inputs.nixpkgs.follows = "nixpkgs";
    bun2nix.url = "github:nix-community/bun2nix";
    bun2nix.inputs.nixpkgs.follows = "nixpkgs";

    anti-slop = {
      url = "github:dmmulroy/anti-slop";
      flake = false;
    };
    family-ops = {
      url = "github:edmundmiller/family-ops";
      flake = false;
    };
    # Approved zero-conflict additions run alongside the original gate.
    # The full incoming rule set remains an explicit proposal.
    anti-slop-incoming = {
      url = "github:K-Mistele/anti-slop/b7c1619b4d51b4815e89ba3700a975a6ec54b8c3";
      flake = false;
    };
    # Retain the existing ordinary gate while the 1.86.0 proposal awaits
    # acceptance. The proposal and opt-in Jev each lock their compatible pair.
    nixpkgs-anti-slop.url = "github:NixOS/nixpkgs/2a747aca22036dce3677fd41877427e3cd33e87a";

    # Extras
    emacs-overlay.url = "github:nix-community/emacs-overlay";
    ghostty.url = "github:ghostty-org/ghostty";
    rex.url = "https://pkgs.superlogical.com/rex/nix/snapshot.tar.gz";
    "op-shell-plugins".url = "github:1Password/shell-plugins";
    opnix.url = "github:brizzbuzz/opnix";
    brew-src = {
      url = "github:Homebrew/brew/6.0.15";
      flake = false;
    };
    nix-homebrew.url = "github:zhaofengli/nix-homebrew";
    nix-homebrew.inputs.brew-src.follows = "brew-src";
    clin.url = "github:reekta92/clin-rs";
    tnote = {
      url = "github:edmundmiller/tnote/2085d519e13ebdcd5a9e896e35cb2ede185f4e06";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.bun2nix.follows = "bun2nix";
      inputs.llm-agents.follows = "llm-agents";
      inputs.systems.follows = "systems";
    };
    deploy-rs.url = "github:serokell/deploy-rs";
    deploy-rs.inputs.nixpkgs.follows = "nixpkgs";

    # Shared systems list for llm-agents and other flakes that follow it.
    # Using the upstream nix-systems list avoids local path-input lock issues.
    systems = {
      url = "github:nix-systems/default";
      flake = false;
    };

    # Keep Pi's official build and dependencies together; the lock pins stable.
    pi.url = "github:earendil-works/pi/stable";

    llm-agents.url = "github:numtide/llm-agents.nix";
    llm-agents.inputs.systems.follows = "systems";
    # Newer llm-agents revision for agents upgraded ahead of the shared input
    # (overlays/codex). It keeps its own nixpkgs so those
    # packages still substitute from cache.numtide.com. Bump the rev here, then
    # run `nix flake lock`.
    llm-agents-edge.url = "github:numtide/llm-agents.nix/2add2fd83bf01a23357d401ba24155e35d9d93d2";
    llm-agents-edge.inputs.systems.follows = "systems";

    hunk = {
      url = "github:modem-dev/hunk/v0.25.0";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.bun2nix.follows = "bun2nix";
    };

    hunk-commit-log = {
      url = "github:sadick254/hunk-commit-log";
      flake = false;
    };

    # ghui v0.9.1. Diff hunk navigation/copy from PR #43 is carried as an
    # overlay patch; see overlays/ghui/AGENTS.md.
    ghui = {
      url = "github:kitlangton/ghui/76c91b8621989dda6e5e6377c0452aa0394c22da";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    # Shared audiobook playback helper, without upstream runtime dependencies.
    agents-workspace = {
      # The NUC's nix-private-github wrapper authenticates private GitHub
      # archive fetches without requiring a host-level SSH deployment key.
      url = "github:edmundmiller/agents-workspace/18ff9a586a01dd4f8b3276729a6cf273ac509cf5";
      flake = false;
    };

    nix-steipete-tools.url = "github:openclaw/nix-steipete-tools";
    nix-steipete-tools.inputs.nixpkgs.follows = "nixpkgs";

    # Agent skills catalog (child flake). Owns agent-skills-nix + remote skill source pins.
    skills-catalog = {
      url = "path:./skills";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs =
    inputs@{
      self,
      nixpkgs,
      nixpkgs-unstable,
      flake-parts,
      nix-darwin,
      deploy-rs,
      ...
    }:
    let
      inherit (lib.my) mapModules mapModulesRec mapHosts;

      # System architectures
      linuxSystem = "x86_64-linux";
      darwinSystem = "aarch64-darwin"; # or x86_64-darwin for Intel Macs

      mkPkgs =
        pkgs: extraOverlays: system:
        import pkgs {
          inherit system;
          config.allowUnfree = true; # forgive me Stallman senpai
          overlays = [
            (_final: _prev: {
              bun2nix = inputs.bun2nix.packages.${system}.bun2nix;
            })
          ]
          ++ extraOverlays
          ++ (lib.attrValues self.overlays);
        };

      # Linux packages
      pkgs = mkPkgs nixpkgs [
        self.overlays.default
        (_final: _prev: { llm-agents = inputs.llm-agents.packages.${linuxSystem}; })
      ] linuxSystem;

      # Darwin packages
      darwinPkgs = mkPkgs nixpkgs [
        self.overlays.default
        (_final: prev: {
          llm-agents = inputs.llm-agents.packages.${darwinSystem} // {
            inherit (prev) gitbutler;
          };
        })
      ] darwinSystem;

      mkDarwinHost =
        {
          appleContainerSource,
          hostName,
          primaryUser,
          hostPath,
        }:
        nix-darwin.lib.darwinSystem {
          system = darwinSystem;
          specialArgs = {
            inherit inputs lib;
            isDarwin = true;
            inherit hostName;
          };
          modules = [
            # Set nixpkgs first, before importing modules that need it
            { nixpkgs.pkgs = darwinPkgs; }

            # Add home-manager module
            inputs.home-manager.darwinModules.home-manager

            # The installer owns the Darwin Nix runtime; this module owns its overrides.
            inputs.determinate.darwinModules.default

            # Manage native macOS Login Items declaratively.
            inputs.darwin-login-items.darwinModules.default

            # Manage Apple's native container runtime declaratively.
            (appleContainerSource + "/module")

            # Add nix-homebrew module for proper homebrew management
            inputs.nix-homebrew.darwinModules.nix-homebrew

            # Add opnix for 1Password secrets integration
            inputs.opnix.darwinModules.default

            # Stylix for unified system + home theming (auto-wires HM module).
            inputs.stylix.darwinModules.stylix

            # Import the module system (provides user.packages, home.configFile, etc.)
            ./.

            # Import host-specific configuration
            hostPath

            # Set primary user for nix-darwin 25.05
            { system.primaryUser = primaryUser; }

            # Add the shared skills catalog to home-manager modules. Stylix's
            # Darwin module auto-imports its Home Manager module when enabled.
            {
              home-manager.extraSpecialArgs = { inherit inputs; };
              home-manager.sharedModules = [ inputs.skills-catalog.homeManagerModules.default ];
            }
          ];
        };

      # Importing the patched module builds it during evaluation. Run the patch
      # on the check's platform while keeping both hosts on Darwin.
      mkDarwinHosts = appleContainerSource: {
        MacTraitor-Pro = mkDarwinHost {
          inherit appleContainerSource;
          hostName = "mactraitorpro";
          primaryUser = "emiller";
          hostPath = ./hosts/mactraitorpro/default.nix;
        };
        Seqeratop = mkDarwinHost {
          inherit appleContainerSource;
          hostName = "seqeratop";
          primaryUser = "edmundmiller";
          hostPath = ./hosts/seqeratop/default.nix;
        };
      };

      mkRenovateUpdateNixHashes =
        pkgsFor:
        pkgsFor.writeShellApplication {
          name = "renovate-update-nix-hashes";
          runtimeInputs = with pkgsFor; [
            pkgsFor.bun2nix
            coreutils
            deadnix
            git
            gnutar
            jq
            nix
            nix-prefetch-git
            nix-prefetch-github
            nix-update
            nixfmt
            perl
            prefetch-npm-deps
            python3
            unzip
          ];
          text = ''
            root=$(git rev-parse --show-toplevel)
            exec python3 "$root/scripts/renovate_update_nix_hashes.py" "$@"
          '';
        };

      lib = nixpkgs.lib.extend (
        self: _super: {
          my = import ./lib {
            inherit pkgs; # Linux packages for the lib functions
            inherit inputs;
            lib = self;
          };
        }
      );
    in
    flake-parts.lib.mkFlake { inherit inputs; } {
      imports = [
        inputs.treefmt-nix.flakeModule
        inputs.git-hooks.flakeModule
      ];

      flake = {
        lib = lib.my;

        overlays = mapModules ./overlays import // {
          default = final: _prev: {
            unstable = mkPkgs nixpkgs-unstable [ ] final.stdenv.hostPlatform.system;
            node-lts = (mkPkgs inputs.nixpkgs-node [ ] final.stdenv.hostPlatform.system).nodejs_24;
            my = self.packages.${final.stdenv.hostPlatform.system} or { };
          };

          jujutsu = final: _prev: {
            jujutsu = inputs.nixpkgs-jj.legacyPackages.${final.stdenv.hostPlatform.system}.jujutsu;
          };

          mise = final: _prev: {
            mise = final.callPackage ./.agents/mise-binary.nix { version = "2026.11.8"; };
          };

          # Need `inputs`, so they cannot be auto-imported by mapModules.
          codex = import ./overlays/codex inputs;
          ghui = import ./overlays/ghui inputs;
          pi = import ./overlays/pi inputs;
          home-assistant-mcp-schema-compat = import ./overlays/home-assistant-mcp-schema-compat {
            inherit inputs;
          };
        };

        # TODO(dotfiles): Consider a small lib.my helper for package output composition if this
        # llm-agents re-export list keeps growing. Keep explicit entries for packages like
        # Herdr that intentionally come from overlaid pkgs/darwinPkgs instead of the input.
        packages."${linuxSystem}" =
          let
            callPackageWithInputs = lib.callPackageWith (pkgs // { inherit inputs; });
            packageHarnessBlood = callPackageWithInputs ./packages/package-harness { bloodNames = true; };
          in
          builtins.removeAttrs (mapModules ./packages (p: callPackageWithInputs p { })) [
            "agent-traces"
            "agento11y"
            "airband"
            "app-audit"
            "arsumbris"
            "audio-priority-bar"
            "betteraudio"
            "blood-hex"
            "bloodify"
            "crypt"
            "dji-mic-mini-receiver-mute"
            "ergodox-firmware"
            "hex-remote"
            "lgtm"
            "napkin-canvas"
            "neorex"
            "neovim-ghostty"
            "ntn"
            "opencode-dev"
            "pedal-meet"
            "pi-roam"
            "quill"
            "rex-stack-github"
            "rex-undo"
            "rex-voice"
            "slack-rex"
            "spaceman"
            "tinytype"
            "voxtype-overlay"
            "work-calendar-busy"
            "writer"
          ]
          // {
            inherit (inputs.llm-agents.packages.${linuxSystem})
              agent-browser
              agentsview
              but
              gitbutler
              gitnexus
              mcporter
              rtk
              ;
            inherit (pkgs.llm-agents) pi;
            tnote = inputs.tnote.packages.${linuxSystem}.default;
            package-harness-blood = packageHarnessBlood;
          };
        packages."${darwinSystem}" =
          let
            callPackageWithInputs = lib.callPackageWith (darwinPkgs // { inherit inputs; });
            packageHarnessBlood = callPackageWithInputs ./packages/package-harness { bloodNames = true; };
          in
          mapModules ./packages (p: callPackageWithInputs p { })
          // {
            inherit (inputs.llm-agents.packages.${darwinSystem})
              agent-browser
              agentsview
              but
              gitnexus
              mcporter
              rtk
              ;
            inherit (darwinPkgs.llm-agents)
              gitbutler
              pi
              ;
            tnote = inputs.tnote.packages.${darwinSystem}.default;
            package-harness-blood = packageHarnessBlood;
          };

        nixosModules = {
          dotfiles = import ./.;
        }
        // mapModulesRec ./modules import;

        nixosConfigurations =
          builtins.removeAttrs (mapHosts ./hosts { }) [
            "mactraitorpro"
            "seqeratop"
          ]
          // {
            nuc-lab = nixpkgs.lib.nixosSystem {
              system = linuxSystem;
              specialArgs.productionConfig = self.nixosConfigurations.nuc.config;
              specialArgs.productionPackages = self.nixosConfigurations.nuc.pkgs;
              modules = [
                inputs.disko.nixosModules.disko
                inputs.agenix.nixosModules.age
                ./hosts/shared/disk-health
                ./hosts/spares/system.nix
                { system.configurationRevision = self.rev or self.dirtyRev or null; }
                ./hosts/nuc-lab
              ];
            };
          }
          //
            lib.mapAttrs
              (
                hostName: hostModule:
                nixpkgs.lib.nixosSystem {
                  system = linuxSystem;
                  specialArgs.productionConfig = self.nixosConfigurations.nuc.config;
                  specialArgs.productionPackages = self.nixosConfigurations.nuc.pkgs;
                  specialArgs.opnixModule = inputs.opnix.nixosModules.default;
                  modules = [
                    inputs.disko.nixosModules.disko
                    inputs.agenix.nixosModules.age
                    ./hosts/shared/disk-health
                    ./hosts/spares/system.nix
                    ./hosts/spares/production.nix
                    { networking.hostName = hostName; }
                    (lib.optionalAttrs (hostName == "nuc-home") {
                      system.configurationRevision = self.rev or self.dirtyRev or null;
                    })
                    hostModule
                  ];
                }
              )
              {
                nuc-home = ./hosts/nuc-home;
                nuc-compute = ./hosts/nuc-compute;
              };

        templates = {
          minimal = {
            path = ./templates/minimal;
            description = "A grossly incandescent and minimal nixos config";
          };
          default = self.templates.minimal;
        };

        apps."${linuxSystem}" = {
          default = {
            type = "app";
            program = "${pkgs.my.hey}/bin/hey";
          };
          renovate-update-nix-hashes = {
            type = "app";
            program = "${mkRenovateUpdateNixHashes pkgs}/bin/renovate-update-nix-hashes";
          };
          oxlint-jev = {
            type = "app";
            program = "${self.packages.${linuxSystem}.oxlint-plugin-jev}/bin/oxlint-jev";
          };
        };

        apps."${darwinSystem}" = {
          default = {
            type = "app";
            program = "${darwinPkgs.my.hey}/bin/hey";
          };
          renovate-update-nix-hashes = {
            type = "app";
            program = "${mkRenovateUpdateNixHashes darwinPkgs}/bin/renovate-update-nix-hashes";
          };
          oxlint-jev = {
            type = "app";
            program = "${self.packages.${darwinSystem}.oxlint-plugin-jev}/bin/oxlint-jev";
          };
        };

        # Determinate Nix reads system.system before filtering hosts by platform.
        # Don't build the Darwin module patch just to identify a Mac on Linux.
        darwinConfigurations =
          lib.mapAttrs (
            _: host:
            host
            // {
              system = lib.lazyDerivation {
                derivation = host.system;
                passthru.system = darwinSystem;
              };
            }
          ) (mkDarwinHosts darwinPkgs.my.nix-apple-container-module)
          // {
            L19W56QXR4 = self.darwinConfigurations.Seqeratop;
          };

        # deploy-rs configuration
        deploy.nodes = {
          # NixOS hosts - remote deployment with magic rollback
          nuc = {
            hostname = "nuc";
            sshUser = "emiller";
            user = "root";
            interactiveSudo = false;
            remoteBuild = true;
            profiles.system.path = deploy-rs.lib.x86_64-linux.activate.nixos self.nixosConfigurations.nuc;
          };

          unas = {
            hostname = "192.168.1.206";
            sshUser = "emiller";
            user = "root";
            interactiveSudo = false;
            remoteBuild = true;
            profiles.system.path = deploy-rs.lib.x86_64-linux.activate.nixos self.nixosConfigurations.unas;
          };

        };
      };
      systems = lib.mkForce [
        "x86_64-linux"
        "aarch64-darwin"
      ];
      perSystem =
        {
          config,
          pkgs,
          system,
          ...
        }:
        let
          appleContainerSource = self.packages.${system}.nix-apple-container-module;
          darwinHosts =
            if system == darwinSystem then self.darwinConfigurations else mkDarwinHosts appleContainerSource;
          unstable = mkPkgs nixpkgs-unstable [ ] system;
          toolingMise = pkgs.callPackage ./.agents/mise-binary.nix { };
          toolingHey = self.packages.${system}.hey.override { mise = toolingMise; };
          bloodValidation = import ./scripts/validation-blood { inherit pkgs; };
          displayRuby = pkgs.ruby_4_0;
          displayBundler = pkgs.bundler.override { ruby = displayRuby; };
          displayTrmnlGems = pkgs.bundlerEnv {
            name = "trmnl-agent-message-gems";
            ruby = displayRuby;
            gemdir = ./config/trmnl/agent-message;
          };
          displayFrameworkCss = pkgs.fetchurl {
            url = "https://trmnl.com/css/3.2.0/plugins.css";
            hash = "sha256-vTfuZ59ATzS2kI0QH9zSS/Dpc3INE6pxTy1ptJn9qes=";
          };
          displayFrameworkJs = pkgs.fetchurl {
            url = "https://trmnl.com/js/3.2.0/plugins.js";
            hash = "sha256-DjK7m3EqCniFzinTPsweTCmmIz5BHzKvUCNRdYkTRy0=";
          };
          displayFrameworkAssets = pkgs.runCommand "trmnl-framework-3.2.0-assets" { } ''
            mkdir -p "$out/css/3.2.0" "$out/js/3.2.0"
            ln -s ${displayFrameworkCss} "$out/css/3.2.0/plugins.css"
            ln -s ${displayFrameworkJs} "$out/js/3.2.0/plugins.js"
          '';
          displayFirefox =
            if pkgs.stdenv.isDarwin then
              pkgs.writeShellScriptBin "firefox" ''
                exec ${unstable.firefox-bin}/Applications/Firefox.app/Contents/MacOS/firefox "$@"
              ''
            else
              pkgs.firefox;
          # Preserve the original gate; the additive hook enables only approved
          # zero-conflict rules and Fowler advisories. Semantic review is opt-in.
          antiSlopOxlint = inputs.nixpkgs-anti-slop.legacyPackages.${system}.oxlint;
          antiSlopConfig = pkgs.writeText "oxlint-anti-slop.json" (
            builtins.toJSON {
              ignorePatterns = [
                ".agents/**"
                ".claude/**"
                ".codex/**"
                ".opencode/**"
                ".pi/**"
              ];
              jsPlugins = [
                {
                  name = "anti-slop";
                  specifier = "${self.packages.${system}.anti-slop}/lib/anti-slop/index.ts";
                }
              ];
              rules = builtins.fromJSON (builtins.readFile ./packages/anti-slop/rules.json);
            }
          );
          preCommitShellHook = ''
            if git rev-parse --git-dir >/dev/null 2>&1; then
              repo_root=$(git rev-parse --show-toplevel)
              hooks_dir=$(git rev-parse --git-path hooks)

              # Remove the former checkout-local generated config. Hooks and
              # checks now consume the immutable Nix-owned config directly.
              if [ -L "$repo_root/.pre-commit-config.yaml" ]; then
                rm -f "$repo_root/.pre-commit-config.yaml"
              fi

              for stage in commit-msg post-merge post-rewrite pre-commit pre-push; do
                ${lib.getExe config.pre-commit.settings.package} install \
                  -f \
                  --config ${config.pre-commit.settings.configFile} \
                  --hook-type "$stage"
                rm -f "$hooks_dir/$stage.legacy"
              done
            fi
          '';
        in
        {
          # Expose deploy-rs CLI for `nix run .#deploy-rs`
          packages.deploy-rs = deploy-rs.packages.${system}.default;

          # Authoritative generated hook config for checks and shared Git shims.
          packages.pre-commit-config = config.pre-commit.settings.configFile;
          packages.validation-blood = bloodValidation.package;
          packages.validation-tools = pkgs.buildEnv {
            name = "validation-tools";
            paths = [
              pkgs.bash
              pkgs.python3
              pkgs.prek
              pkgs.ripgrep
            ];
          };

          # Headless agent environment (Factory, Devin, etc.)
          # Install: nix profile install .#agent-env
          # Shell:   nix develop .#agent
          packages.agent-env = pkgs.buildEnv {
            name = "dotfiles-agent-env";
            paths =
              (with pkgs; [
                # VCS
                git
                jujutsu
                gh
                inputs.llm-agents.packages.${system}.beads-rust

                # Shell essentials
                zsh
                nushell
                starship

                # Search & navigation
                ripgrep
                fd
                fzf
                bat
                eza
                zoxide
                jq
                delta

                # Build tools
                gnumake
                just
              ])
              ++ [
                toolingMise
                toolingHey
                self.packages.${system}.validation-tools
              ];
          };

          treefmt = {
            projectRootFile = "flake.nix";
            programs = {
              deadnix.enable = true;
              nixfmt.enable = true;
              oxfmt = {
                enable = true;
                # Oxfmt already ignores npm lockfiles. Do not invoke it with a
                # lockfile-only batch, which it rejects as having no targets.
                excludes = [ "**/package-lock.json" ];
                includes = [
                  "*.cjs"
                  "*.cts"
                  "*.css"
                  "*.graphql"
                  "*.hbs"
                  "*.html"
                  "*.js"
                  "*.json"
                  "*.json5"
                  "*.jsonc"
                  "*.jsx"
                  "*.md"
                  "*.mdx"
                  "*.mjs"
                  "*.mts"
                  "*.mustache"
                  "*.scss"
                  "*.toml"
                  "*.ts"
                  "*.tsx"
                  "*.vue"
                  "*.yaml"
                  "*.yml"
                ];
              };
              statix.enable = true;
            };
            settings.global.excludes = [
              "packages/*/dist/**"
              "packages/*/node_modules/**"
              ".beads/backup/**"
              # Rex compares its stub byte for byte; formatting makes it "outdated".
              "skills/conditional/rex/rex/SKILL.md"
              # Preserve the pinned upstream body checked by agent-instruction-tests.
              "skills/catalog/unslop/SKILL.md"
              # Preserve the fork's built bytes and source provenance.
              "packages/oxlint-plugin-jev/vendor/**"
            ];
          };

          pre-commit.settings = {
            package = pkgs.prek;
            install.enable = false;
            hooks = {
              treefmt = {
                enable = true;
                package = config.treefmt.build.wrapper;
              };
              actionlint = {
                enable = true;
                stages = [ "pre-commit" ];
              };
              check-merge-conflicts = {
                enable = true;
                args = [ "--assume-in-merge" ];
                stages = [ "pre-commit" ];
              };
              forbid-claude-instructions = {
                enable = true;
                name = "use AGENTS.md instead of CLAUDE.md";
                entry = "${pkgs.bash}/bin/bash ${./bin/check-agent-context-layout}";
                language = "system";
                types = [ ];
                files = "(^|/)CLAUDE\\.md$";
                stages = [ "pre-commit" ];
              };
              forbid-runtime-repo-skills = {
                enable = true;
                name = "keep repo skills in .agents/skills";
                entry = "${pkgs.bash}/bin/bash ${./bin/check-agent-context-layout}";
                language = "system";
                types = [ ];
                files = "(^|/)\\.(pi|claude)/skills(/|$)";
                stages = [ "pre-commit" ];
              };
              agent-instructions = {
                enable = true;
                name = "agent-instructions";
                description = "Validate portable skill structure";
                entry = toString (
                  pkgs.writeShellScript "agent-instructions" ''
                    set -eu
                    ${pkgs.python3}/bin/python3 ${./scripts/validate_skills.py} \
                      ${./skills/catalog} ${./.agents/skills} ${./skills/conditional}
                  ''
                );
                language = "system";
                pass_filenames = false;
                files = "^(skills/(catalog|conditional)/|\\.agents/skills/)";
                stages = [ "pre-commit" ];
              };
              check-flake-portability = {
                enable = true;
                name = "reject absolute local flake inputs";
                entry = "env JQ_BIN=${pkgs.jq}/bin/jq ${pkgs.bash}/bin/bash ${./bin/check-flake-portability}";
                language = "system";
                pass_filenames = false;
                files = "(^|/)(flake\\.nix|flake\\.lock)$";
                stages = [
                  "pre-commit"
                  "pre-push"
                ];
              };
              forbid-misplaced-patches = {
                enable = true;
                name = "require package-local patch directories";
                entry = "${pkgs.bash}/bin/bash ${./bin/check-patch-locality}";
                language = "system";
                files = "\\.patch$";
                stages = [ "pre-commit" ];
              };
              forbid-flat-package-files = {
                enable = true;
                name = "require directory package layout";
                entry = "${pkgs.bash}/bin/bash ${./bin/check-package-layout}";
                language = "system";
                files = "^packages/[^/]+\\.nix$";
                stages = [ "pre-commit" ];
              };
              ast-grep-packages = {
                enable = true;
                name = "keep real process names (ast-grep)";
                entry = "${unstable.ast-grep}/bin/ast-grep scan --filter nix-wrapprogram-process-name";
                language = "system";
                files = "^(packages|overlays)/.*\\.nix$";
                stages = [ "pre-commit" ];
              };
              forbid-new-submodules = {
                enable = true;
                stages = [ "pre-push" ];
              };
              convco = {
                enable = true;
                stages = [ "commit-msg" ];
              };
              oxlint = {
                enable = true;
                name = "oxlint";
                description = "Lint JavaScript and TypeScript with oxlint and anti-slop";
                entry = "${antiSlopOxlint}/bin/oxlint --threads=1 --quiet --disable-nested-config --config ${antiSlopConfig}";
                package = antiSlopOxlint;
                language = "system";
                files = "\\.(cjs|cts|js|jsx|mjs|mts|ts|tsx)$";
                excludes = [ "^packages/oxlint-plugin-jev/vendor/" ];
                stages = [ "pre-commit" ];
              };
              oxlint-additions = {
                enable = true;
                name = "oxlint approved additions";
                entry = "${self.packages.${system}.anti-slop-proposal}/bin/anti-slop-additions";
                package = self.packages.${system}.anti-slop-proposal;
                language = "system";
                files = "\\.(cjs|cts|js|jsx|mjs|mts|ts|tsx)$";
                excludes = [ "^packages/oxlint-plugin-jev/vendor/" ];
                stages = [ "pre-commit" ];
              };
              br-sync = {
                enable = true;
                name = "br-sync";
                entry = "br sync --flush-only";
                language = "system";
                pass_filenames = false;
                stages = [ "pre-push" ];
              };
              commit-identity = {
                enable = true;
                name = "reject test commit identities";
                entry = "${./bin/check-commit-identity}";
                language = "system";
                pass_filenames = false;
                always_run = true;
                stages = [ "pre-push" ];
              };
              br-sync-merge = {
                enable = true;
                name = "br-sync-merge";
                entry = toString (
                  pkgs.writeShellScript "br-sync-merge" ''
                    set -eu

                    if ! git rev-parse --verify ORIG_HEAD >/dev/null 2>&1; then
                      echo "br-sync-merge: ORIG_HEAD unavailable; skipping" >&2
                      exit 0
                    fi

                    changed_paths=$(git diff-tree -r --name-only --no-commit-id ORIG_HEAD HEAD -- .beads 2>/dev/null || true)
                    if [ -z "$changed_paths" ]; then
                      echo "br-sync-merge: no .beads changes in rewrite/merge; skipping"
                      exit 0
                    fi

                    echo "br-sync-merge: .beads changed; running br sync --merge --force"
                    br sync --merge --force
                  ''
                );
                language = "system";
                pass_filenames = false;
                always_run = true;
                stages = [
                  "post-merge"
                  "post-rewrite"
                ];
              };
              ha-runtime-ownership = {
                enable = system == "x86_64-linux";
                name = "ha-runtime-ownership";
                entry = toString (
                  pkgs.writeShellScript "ha-runtime-ownership" ''
                    failures=$(nix eval '.#checks.${system}.ha-runtime-ownership.passthru.failures' --json)
                    if [ "$failures" != "[]" ]; then
                      echo "HA runtime ownership assertions failed:" >&2
                      echo "$failures" | ${pkgs.jq}/bin/jq -r '.[].msg' | sed 's/^/  FAIL: /' >&2
                      exit 1
                    fi
                  ''
                );
                language = "system";
                pass_filenames = false;
                files = "modules/services/hass/";
                stages = [ "pre-push" ];
              };
              skills-lock-sync = {
                enable = true;
                name = "skills-lock-sync";
                entry = toString (
                  pkgs.writeShellScript "skills-lock-sync" ''
                    set -euo pipefail
                    ${pkgs.nix}/bin/nix \
                      --extra-experimental-features "nix-command flakes" \
                      flake metadata --no-update-lock-file --no-write-lock-file "$PWD/skills" >/dev/null
                    exec ${pkgs.python3}/bin/python3 \
                      ${./skills/scripts/check-lock-sync.py} "$PWD"
                  ''
                );
                language = "system";
                pass_filenames = false;
                files = "^(flake\\.(nix|lock)|skills/(flake\\.(nix|lock)|scripts/check-lock-sync\\.py))$";
                stages = [
                  "pre-commit"
                  "pre-push"
                ];
              };
              jscpd = {
                enable = true;
                name = "jscpd";
                description = "Detect duplicate code in TypeScript, JavaScript, and Nix files";
                entry = "${pkgs.python3}/bin/python3 ${./scripts/check_jscpd.py}";
                language = "system";
                pass_filenames = false;
                files = "\\.(ts|js|nix)$";
                stages = [ "pre-push" ];
              };
              rex-config = {
                enable = pkgs.stdenv.hostPlatform.isDarwin;
                name = "rex-config";
                description = "Validate Rex Lua configuration with the installed CLI";
                entry = toString (
                  pkgs.writeShellScript "rex-config" ''
                    set -euo pipefail
                    rex_bin=$(command -v rex || true)
                    if [ -z "$rex_bin" ]; then
                      for app in "/Applications/Rex.app" "$HOME/Applications/Rex.app"; do
                        candidate="$app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"
                        if [ -x "$candidate" ]; then
                          rex_bin="$candidate"
                          break
                        fi
                      done
                    fi
                    if [ -z "$rex_bin" ]; then
                      echo "rex-config: install Rex or put its CLI on PATH to validate config/rex/init.lua" >&2
                      exit 1
                    fi
                    exec "$rex_bin" config check config/rex/init.lua
                  ''
                );
                language = "system";
                pass_filenames = false;
                files = "^config/rex/init\\.lua$";
                stages = [ "pre-commit" ];
              };
              pi-settings-json = {
                enable = true;
                name = "pi-settings-json";
                description = "Validate Pi settings JSONC against the schema";
                entry = toString (
                  pkgs.writeShellScript "pi-settings-json" ''
                    PI_SETTINGS_JSON_PYTHON=${pkgs.python3.withPackages (ps: [ ps.jsonschema ])}/bin/python3 \
                      bash modules/agents/pi/test-settings-json.sh
                  ''
                );
                language = "system";
                pass_filenames = false;
                files = "^(config/pi/settings\\.jsonc|modules/agents/pi/)";
                stages = [ "pre-commit" ];
              };
              pi-runtime-wrapper = {
                enable = true;
                name = "pi-runtime-wrapper";
                description = "Validate Pi runtime wrapper toolchain guards";
                entry = "bash modules/agents/pi/test-runtime-wrapper.sh";
                language = "system";
                pass_filenames = false;
                files = "^modules/agents/pi/(lib/_runtime-wrapper\\.nix|test-runtime-wrapper\\.sh)$";
                stages = [ "pre-commit" ];
              };
              pi-runtime-drift = {
                enable = true;
                name = "pi-runtime-drift";
                description = "Warn when mutable Pi runtime state appears out of sync";
                entry = "bash modules/agents/pi/check-runtime-drift.sh";
                language = "system";
                pass_filenames = false;
                always_run = true;
                stages = [ "pre-push" ];
              };
              large-file-detection = {
                enable = true;
                name = "large-file-detection";
                description = "Reject files over 500KB (excludes lock files and known large files)";
                entry = toString (
                  pkgs.writeShellScript "large-file-check" ''
                    set -euo pipefail
                    MAX_SIZE=512000  # 500KB in bytes
                    failed=0
                    for file in "$@"; do
                      # Skip lock files and known large files
                      case "$file" in
                        *.lock|flake.lock|*package-lock.json|yarn.lock|pnpm-lock.yaml|.beads/issues.jsonl) continue ;;
                        *.png|*.jpg|*.jpeg|*.gif|*.ico|*.svg) continue ;;
                      esac
                      if [ -f "$file" ]; then
                        size=$(wc -c < "$file")
                        if [ "$size" -gt "$MAX_SIZE" ]; then
                          echo "ERROR: $file is $(( size / 1024 ))KB (limit: 500KB)" >&2
                          failed=1
                        fi
                      fi
                    done
                    exit $failed
                  ''
                );
                language = "system";
                stages = [ "pre-commit" ];
              };
            };
          };

          devShells = {
            # Headless agent dev shell (nix develop .#agent)
            agent = pkgs.mkShell {
              packages = self.packages.${system}.agent-env.paths ++ [
                unstable.ast-grep
                self.packages.${system}.package-harness
              ];
              shellHook = ''
                echo "dotfiles agent shell (headless)"
              '';
            };

            # Reproducible authoring/runtime dependencies for BUSY Bar and
            # TRMNL OG/X previews. Ruby gems remain pinned by the TRMNLP
            # project's Gemfile.lock.
            display-devices = pkgs.mkShellNoCC {
              packages = with pkgs; [
                displayBundler
                displayRuby
                displayTrmnlGems
                geckodriver
                imagemagick
                displayFirefox
              ];
              shellHook = ''
                echo "display device shell (TRMNLP + image rendering)"
              '';
            };

            # Explicit dev shell, entered with `mise run dev`.
            # Refresh shared Git hooks against the immutable generated config.
            # Use `nix develop .#full` when you need deploy tooling.
            default = pkgs.mkShellNoCC {
              packages =
                self.packages.${system}.agent-env.paths
                ++ [ unstable.ast-grep ]
                ++ [ self.packages.${system}.package-harness ]
                ++ (with pkgs; [
                  deadnix
                  nixfmt
                  nushell
                  statix
                ])
                ++ config.pre-commit.settings.enabledPackages;
              shellHook =
                config.pre-commit.shellHook
                + preCommitShellHook
                + ''
                  echo "dotfiles lightweight shell (use: nix develop .#full)"
                '';
            };

            # Full development shell: deploy tooling plus git hook installation.
            full = pkgs.mkShell {
              packages =
                with pkgs;
                [
                  mise
                  self.packages.${system}.hey
                  nixfmt
                  deadnix
                  statix
                  deploy-rs.packages.${system}.default
                  nushell
                  inputs.llm-agents.packages.${system}.beads-rust
                  unstable.ast-grep
                  self.packages.${system}.package-harness
                ]
                ++ config.pre-commit.settings.enabledPackages;
              shellHook =
                config.pre-commit.shellHook
                + preCommitShellHook
                + ''
                  echo "dotfiles full development shell"
                '';
            };
          };

          # Add checks for deployment, plugins, and shell tests
          checks =
            # deploy-rs checks - validates deployment configurations (merge attrset)
            (lib.optionalAttrs (system == "x86_64-linux") (deploy-rs.lib.${system}.deployChecks self.deploy))
            // {
              hey-native = toolingHey.tests;
              validation-blood = bloodValidation.tests;
              # Keep the original acceptance baseline independent of the Blood build.
              hey-bend-reference =
                (pkgs.callPackage ./packages/hey/bend-reference.nix {
                  mise = toolingMise;
                  inherit unstable;
                  my = self.packages.${system};
                }).tests;

              callstack-diff = self.packages.${system}.callstack-diff.overrideAttrs (old: {
                pname = "callstack-diff-checks";
                bunInstallFlags = lib.filter (flag: flag != "--production") old.bunInstallFlags;
                nativeBuildInputs = old.nativeBuildInputs ++ [
                  pkgs.git
                  pkgs.deadnix
                  pkgs.nixfmt
                ];
                doCheck = true;
                checkPhase = ''
                  runHook preCheck
                  export HOME=$TMPDIR
                  export GIT_CONFIG_COUNT=1
                  export GIT_CONFIG_KEY_0=commit.gpgsign
                  export GIT_CONFIG_VALUE_0=false
                  # The package-only source cannot follow the development skill symlink.
                  cp --remove-destination ${./skills/catalog/callstack-diff/SKILL.md} SKILL.md
                  bun run lint:setup
                  bun run lint
                  bun run test
                  # The install hook puts a no-op bun2nix on PATH.
                  ${inputs.bun2nix.packages.${system}.bun2nix}/bin/bun2nix -l bun.lock -o "$TMPDIR/generated-bun.nix"
                  deadnix --edit "$TMPDIR/generated-bun.nix"
                  nixfmt "$TMPDIR/generated-bun.nix"
                  cmp bun.nix "$TMPDIR/generated-bun.nix"
                  runHook postCheck
                '';
                installCheckPhase = old.installCheckPhase + ''
                  HOME=$TMPDIR ${self.packages.${system}.callstack-diff}/bin/csd \
                    PiService.createAgentSession \
                    --root ${./packages/callstack-diff/tests/fixtures/after} --theme none >tree.txt
                  grep -Fx 'PiService.createAgentSession(options)' tree.txt
                  grep -Fx '│   ├── AuthStorage.create()' tree.txt
                '';
              });

              patched-module-tests = import ./modules/_tests/patched-module/check.nix { inherit lib pkgs; };

              package-harness-blood-tests =
                pkgs.runCommand "package-harness-blood-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.git
                      pkgs.python3
                    ];
                    BLOOD_PKG_LIST = "${self.packages.${system}.package-harness}/bin/pkg-list";
                    BLOOD_PKG_CHECK = "${self.packages.${system}.package-harness}/bin/pkg-check";
                    BLOOD_PKG_AUDIT = "${self.packages.${system}.package-harness}/bin/pkg-audit";
                    PYTHON_HARNESS = ./packages/package-harness/package_harness.py;
                  }
                  ''
                    python3 ${./packages/package-harness/blood/wrapper_tests.py}
                    touch "$out"
                  '';

              package-harness-tests =
                pkgs.runCommand "package-harness-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.python3
                      pkgs.git
                    ];
                  }
                  ''
                    cd ${./packages/package-harness}
                    PYTHONDONTWRITEBYTECODE=1 python3 test_package_harness.py
                    touch $out
                  '';

              hex-words =
                pkgs.runCommand "hex-words"
                  {
                    nativeBuildInputs = [
                      pkgs.python3
                      pkgs.bash
                      pkgs.age
                    ];
                  }
                  ''
                    cd ${./.}
                    HEX_WORDS_TEST_AGE=${pkgs.age}/bin/age \
                      HEX_BLOOD_FIXTURES=${pkgs.writeText "hex-blood-fixtures.json" (builtins.toJSON (import ./tests/hex_blood_fixtures.nix))} \
                      PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v tests.test_hex_words
                    touch $out
                  '';

              streamdeck-neo =
                pkgs.runCommand "streamdeck-neo"
                  {
                    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.pillow ])) ];
                  }
                  ''
                    cd ${./.}
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v tests.test_streamdeck_neo
                    touch $out
                  '';

              package-policy-tests =
                pkgs.runCommand "package-policy-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.python3
                    ];
                  }
                  ''
                    cd ${./.}
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
                      tests.test_package_policy \
                      tests.test_oxlint_jev
                    touch $out
                  '';

              zele-readonly-wrapper-tests =
                pkgs.runCommand "zele-readonly-wrapper-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.bun
                      pkgs.coreutils
                    ];
                  }
                  ''
                    mkdir work
                    cp ${./packages/zele/readonly-wrapper.sh} work/readonly-wrapper.sh
                    cp ${./packages/zele/readonly-wrapper.test.ts} work/readonly-wrapper.test.ts
                    chmod +x work/readonly-wrapper.sh
                    patchShebangs work/readonly-wrapper.sh
                    cd work
                    HOME=$TMPDIR bun test readonly-wrapper.test.ts
                    touch $out
                  '';

              oxlint-jev = self.packages.${system}.oxlint-plugin-jev;

              hunk-config-compatibility = import ./overlays/hunk/config-compatibility.nix {
                inherit inputs pkgs;
              };

              agent-run-tests =
                pkgs.runCommand "agent-run-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.git
                      pkgs.jujutsu
                      pkgs.python3
                    ];
                  }
                  ''
                    export HOME=$TMPDIR
                    export GIT_CONFIG_COUNT=1
                    export GIT_CONFIG_KEY_0=commit.gpgsign
                    export GIT_CONFIG_VALUE_0=false
                    git config --global user.email "test@test.com"
                    git config --global user.name "Test User"
                    cd ${./.}
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
                      tests/test_agent_run.py \
                      tests/test_validate_skills.py
                    python3 -B prototypes/hey-blood/verify-agent-run.py \
                      ${toolingHey}/bin/agent-run
                    touch $out
                  '';

              arch-review-tests =
                pkgs.runCommand "arch-review-tests"
                  {
                    src = lib.fileset.toSource {
                      root = ./.;
                      fileset = lib.fileset.unions [
                        ./modules/agents/arch-review
                        ./tests/test_arch_review.py
                      ];
                    };
                    nativeBuildInputs = [
                      pkgs.git
                      pkgs.python3
                    ];
                  }
                  ''
                    export HOME=$TMPDIR
                    cd "$src"
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests/test_arch_review.py
                    touch $out
                  '';

              orb-setup-tests =
                pkgs.runCommand "orb-setup-tests"
                  {
                    src = lib.fileset.toSource {
                      root = ./.;
                      fileset = lib.fileset.unions [
                        ./.agents/setup
                        ./.agents/resume
                        ./.agents/gatus-pilot
                        ./.agents/nix-env.sh
                        ./.agents/orb-tools.nix
                        ./.agents/mise-binary.nix
                        ./packages/bend/memory-limit.sh
                        ./tests/test_orb_setup.py
                      ];
                    };
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.git
                      toolingMise
                      pkgs.python3
                    ]
                    ++ lib.optionals pkgs.stdenv.isLinux [ pkgs.util-linux ];
                  }
                  ''
                    export HOME=$TMPDIR
                    cp -R "$src" "$TMPDIR/source"
                    chmod -R u+w "$TMPDIR/source"
                    cd "$TMPDIR/source"
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests/test_orb_setup.py
                    touch $out
                  '';

              hey-mise-tests =
                pkgs.runCommand "hey-mise-tests"
                  {
                    src = lib.fileset.toSource {
                      root = ./.;
                      fileset = lib.fileset.unions [
                        ./tests/test_mise_tasks.py
                        ./mise.toml
                        ./bin/hey
                        ./bin/hey.d
                        ./scripts/validation.py
                        (lib.fileset.fileFilter (file: file.hasExt "h") ./packages/hey)
                        ./prototypes/hey-blood
                      ];
                    };
                    HEY_TEST_TASK_BINARY = "${toolingHey}/libexec/hey/task";
                    PI_SELF_UPDATE_TEST_LAUNCHER =
                      (import ./modules/agents/pi/lib/_runtime-wrapper.nix {
                        inherit lib;
                        # Only build the real launcher, not the unrelated Pi binary.
                        pkgs = pkgs // {
                          mise = toolingMise;
                          llm-agents.pi = pkgs.hello;
                        };
                        piSecretPreflightScript = "true";
                      }).selfUpdate;
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.clang
                      pkgs.git
                      pkgs.jq
                      toolingMise
                      pkgs.python3
                      pkgs.ripgrep
                      toolingHey
                      toolingHey.blood
                    ]
                    ++ lib.optionals pkgs.stdenv.isDarwin [ pkgs.darwin.shell_cmds ]
                    ++ lib.optionals pkgs.stdenv.isLinux [ pkgs.util-linux ];
                  }
                  ''
                    export HOME=$TMPDIR
                    export GIT_CONFIG_COUNT=1
                    export GIT_CONFIG_KEY_0=commit.gpgsign
                    export GIT_CONFIG_VALUE_0=false
                    cp -R "$src" "$TMPDIR/source"
                    chmod -R u+w "$TMPDIR/source"
                    cd "$TMPDIR/source"
                    export HEY_TEST_BLOOD_SOURCE="$PWD/prototypes/hey-blood"
                    export HEY_VERIFY_SOURCE=${toolingHey.verify}
                    substituteInPlace "$HEY_TEST_BLOOD_SOURCE/package.blood" \
                      --replace-fail 'source: .Blood' 'source: .Path { path: "pkg/verify" }'
                    patchShebangs bin/hey bin/hey.d
                    git init --quiet
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v tests/test_mise_tasks.py
                    touch $out
                  '';

              validation-tests =
                pkgs.runCommand "validation-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.git
                      pkgs.jq
                      toolingMise
                      pkgs.nix
                      pkgs.python3
                      pkgs.ripgrep
                      # tests/test_bench.py: exclusive cases list processes with ps.
                      pkgs.ps
                    ]
                    ++ lib.optionals pkgs.stdenv.isLinux [ pkgs.util-linux ];
                  }
                  ''
                    export HOME=$TMPDIR
                    export GIT_CONFIG_COUNT=1
                    export GIT_CONFIG_KEY_0=commit.gpgsign
                    export GIT_CONFIG_VALUE_0=false
                    cp -R ${./.} "$TMPDIR/source"
                    chmod -R u+w "$TMPDIR/source"
                    cd "$TMPDIR/source"
                    patchShebangs bin/hey bin/hey.d
                    git init --quiet
                    # Start the longest modules first; each keeps its own process and HOME/TMPDIR.
                    PYTHONDONTWRITEBYTECODE=1 python3 scripts/run_validation_tests.py \
                      tests/test_renovate_admission.py \
                      tests/test_bench.py \
                      tests/test_nuc_shipping.py \
                      tests/test_nuc_repair.py \
                      tests/test_nuc_failure_reporting.py \
                      tests/test_amp_orb_dispatch.py \
                      tests/test_candidate_ci.py \
                      tests/test_validation.py \
                      tests/test_ci_check_cache.py \
                      tests/test_beads_filter.py \
                      tests/test_amp_runner_sync.py \
                      tests/test_jscpd.py
                    touch $out
                  '';

              done-delivery-tests =
                pkgs.runCommand "done-delivery-tests"
                  {
                    src = lib.fileset.toSource {
                      root = ./.;
                      fileset = lib.fileset.unions [
                        ./skills/catalog/done
                        ./scripts/check_done_bundle.py
                        ./bin/hey.d/skills/amp-stage-done
                        ./tests/done_bend.py
                        ./tests/test_done_closeout.py
                        ./tests/test_done_delivery.py
                        ./tests/test_done_skill.py
                      ];
                    };
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.coreutils
                      pkgs.git
                      pkgs.jq
                      pkgs.jujutsu
                      self.packages.${system}.bend
                      pkgs.python3
                    ];
                  }
                  ''
                    export HOME=$TMPDIR
                    git config --global user.name "Done Publisher"
                    git config --global user.email "publisher@example.invalid"
                    export GIT_CONFIG_COUNT=1
                    export GIT_CONFIG_KEY_0=commit.gpgsign
                    export GIT_CONFIG_VALUE_0=false
                    cp -R "$src" "$TMPDIR/source"
                    chmod -R u+w "$TMPDIR/source"
                    cd "$TMPDIR/source"
                    # Delivery runs the closeout suite against the materialized bundle.
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
                      tests.test_done_delivery tests.test_done_skill
                    touch $out
                  '';

              displayctl-tests =
                pkgs.runCommand "displayctl-tests"
                  {
                    nativeBuildInputs = [ pkgs.python3 ];
                  }
                  ''
                    cd ${./packages/displayctl}
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_displayctl.py test_tasks.py
                    touch $out
                  '';

              displayctl-tnote-integration = self.checks.${system}.displayctl-tests.overrideAttrs {
                name = "displayctl-tnote-integration";
                DISPLAYCTL_TEST_TNOTE = "${inputs.tnote.packages.${system}.default}/bin/tnote";
              };

              trmnl-agent-message-structure =
                pkgs.runCommand "trmnl-agent-message-structure"
                  {
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.coreutils
                      pkgs.ripgrep
                    ];
                  }
                  ''
                    cp -R ${./config/trmnl/agent-message} source
                    chmod -R u+w source
                    cd source
                    ${pkgs.bash}/bin/bash ./test_project.sh
                    ${pkgs.bash}/bin/bash ./test_push_guard.sh
                    touch $out
                  '';

              # Canonical agent workflow docs open with a summary closing on
              # line 7. Short AGENTS.md scope routers are exempt; older docs
              # outside this explicit set may predate the contract.
              agent-docs-contract =
                pkgs.runCommand "agent-docs-contract"
                  {
                    nativeBuildInputs = [ pkgs.bash ];
                  }
                  ''
                    cd ${./.}
                    status=0
                    for doc in docs/README.md; do
                      [ -f "$doc" ] || continue
                      summary="$(head -n 7 "$doc")"
                      for key in purpose applies_to entrypoint verification update_when; do
                        case "$summary" in
                          *"$key:"*) ;;
                          *) echo "FAIL: $doc missing $key in first 7 lines"; status=1 ;;
                        esac
                      done
                      if [ "$(sed -n '7p' "$doc")" != "---" ]; then
                        echo "FAIL: $doc summary must close on line 7"
                        status=1
                      fi
                    done
                    [ "$status" -eq 0 ] || exit 1
                    touch $out
                  '';

              tldraw-api-tests = pkgs.runCommand "tldraw-api-tests" { } ''
                cd ${./.}
                PYTHONDONTWRITEBYTECODE=1 ${pkgs.python3}/bin/python3 -m unittest tests.test_tldraw_api
                touch "$out"
              '';

              agent-mcp-tests =
                pkgs.runCommand "agent-mcp-tests"
                  {
                    MCP_NIX_FIXTURE = pkgs.writeText "mcp-migration-fixture.json" ''
                      {"custom":"preserved","mcpServers":{}}
                    '';
                    nativeBuildInputs = [
                      (pkgs.python3.withPackages (p: [
                        p.json5
                        p.tomlkit
                      ]))
                    ];
                  }
                  ''
                    cd ${./.}
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_agent_mcp
                    touch "$out"
                  '';

              agent-instruction-tests =
                pkgs.runCommand "agent-instruction-tests"
                  {
                    nativeBuildInputs = [ pkgs.python3 ];
                  }
                  ''
                    cd ${./.}
                    export AGENT_INSTRUCTION_CONFIG=${
                      pkgs.writeText "agent-instruction-config.json" (
                        builtins.toJSON (
                          import ./tests/agent-instruction-config.nix {
                            inherit lib inputs;
                            inherit (pkgs) coreutils;
                          }
                        )
                      )
                    }
                    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
                      tests/test_agent_context_layout.py \
                      tests/test_agent_instruction_wiring.py \
                      tests/test_agent_response_contract.py \
                      tests/test_retired_moshi.py \
                      tests/test_pi_update.py \
                      tests/test_codex_model_config.py
                    touch $out
                  '';

              agent-skills-marker-migration-tests =
                pkgs.runCommand "agent-skills-marker-migration-tests"
                  {
                    nativeBuildInputs = [ pkgs.python3 ];
                  }
                  ''
                    cd ${./.}
                    PYTHONDONTWRITEBYTECODE=1 python3 tests/test_agent_skills_marker_migration.py
                    touch $out
                  '';

              ast-grep-tests =
                pkgs.runCommand "ast-grep-tests"
                  {
                    nativeBuildInputs = [ unstable.ast-grep ];
                  }
                  ''
                    cp -R ${./.} source
                    chmod -R u+w source
                    cd source
                    test "$(ast-grep --version)" = "ast-grep ${unstable.ast-grep.version}"
                    ast-grep run --lang nix --pattern 'writeShellApplication' packages/package-harness/default.nix
                    ast-grep test --skip-snapshot-tests
                    ast-grep scan
                    touch $out
                  '';

              # zunit shell function tests
              zunit-tests =
                pkgs.runCommand "zunit-tests"
                  {
                    nativeBuildInputs = [
                      self.packages.${system}.zunit
                      pkgs.bun
                      pkgs.zsh
                      pkgs.git
                      pkgs.gnused
                      pkgs.bash
                      pkgs.lua
                      pkgs.fzf
                      pkgs.zoxide
                    ];
                  }
                  ''
                    # Setup git config for tests
                    export HOME=$TMPDIR
                    # Unsandboxed Darwin builds see the host /etc/zshenv; zunit's zsh
                    # would source nix-darwin's set-environment and replace PATH.
                    export __NIX_DARWIN_SET_ENVIRONMENT_DONE=1
                    git config --global user.email "test@test.com"
                    git config --global user.name "Test User"
                    git config --global init.defaultBranch main

                    export LUA_BIN=${pkgs.lua}/bin/lua

                    # Seed zoxide database in writable temp storage
                    export _ZO_DATA_DIR=$TMPDIR/zoxide-data
                    mkdir -p "$_ZO_DATA_DIR"
                    ZOXIDE_TEST_DIRS="$TMPDIR/zunit-zoxide-$$"
                    mkdir -p "$ZOXIDE_TEST_DIRS/code/project1" \
                              "$ZOXIDE_TEST_DIRS/code/project2" \
                              "$ZOXIDE_TEST_DIRS/repos/work"
                    zoxide add "$ZOXIDE_TEST_DIRS/code/project1" 2>/dev/null || true
                    zoxide add "$ZOXIDE_TEST_DIRS/code/project2" 2>/dev/null || true
                    zoxide add "$ZOXIDE_TEST_DIRS/repos/work" 2>/dev/null || true
                    export ZOXIDE_TEST_DIRS

                    # Run zunit tests (--tap bypasses revolver spinner dependency)
                    cp -R ${./.} source
                    chmod -R u+w source
                    cd source
                    export DOTFILES_TEST_ROOT=$PWD
                    for test in config/*/tests/*.zunit; do
                      if [ -f "$test" ]; then
                        echo "Running $test..."
                        zunit --tap "$test"
                      fi
                    done

                    # Cleanup
                    rm -rf $ZOXIDE_TEST_DIRS 2>/dev/null || true

                    # Create success marker
                    mkdir -p $out
                    echo "All shell tests passed" > $out/result
                  '';

              nix-private-github =
                let
                  wrapper = pkgs.writeShellApplication {
                    name = "nix-private-github";
                    runtimeInputs = [
                      pkgs.coreutils
                      pkgs.curl
                      pkgs.diffutils
                      pkgs.flock
                      pkgs.git
                      pkgs.gnugrep
                      pkgs.jq
                    ];
                    text = builtins.readFile ./bin/nix-private-github;
                  };
                in
                pkgs.runCommand "nix-private-github-check"
                  {
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.flock
                      pkgs.git
                    ];
                  }
                  ''
                    NIX_PRIVATE_GITHUB=${wrapper}/bin/nix-private-github \
                      bash ${./bin/tests/nix-private-github.bash}
                    NIX_PRIVATE_GITHUB=${wrapper}/bin/nix-private-github \
                      bash ${./bin/tests/nix-private-github-deploy-guard.bash}
                    touch $out
                  '';

              nuc-rollout-tests =
                pkgs.runCommand "nuc-rollout-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.git
                      pkgs.jq
                    ];
                  }
                  ''
                    export HOME=$TMPDIR
                    export GIT_CONFIG_COUNT=1
                    export GIT_CONFIG_KEY_0=commit.gpgsign
                    export GIT_CONFIG_VALUE_0=false
                    NUC_ROLLOUT_BIN=${self.packages.${system}.nuc-rollout}/bin/nuc-rollout \
                      bash ${./packages/nuc-rollout/test.bash}
                    touch $out
                  '';

              apple-container-pilot-assertions = import ./hosts/mactraitorpro/_tests/apple-container-pilot.nix {
                macTraitorConfig = darwinHosts.MacTraitor-Pro;
                seqeratopConfig = darwinHosts.Seqeratop;
                inherit pkgs appleContainerSource;
              };

              screentime-backup-darwin-assertions = import ./hosts/mactraitorpro/_tests/screentime-backup.nix {
                darwinConfig = darwinHosts.MacTraitor-Pro;
                inherit pkgs;
              };

              screentime-backup-cli-tests =
                pkgs.runCommand "screentime-backup-cli-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.coreutils
                      pkgs.gnugrep
                      pkgs.sqlite
                    ];
                  }
                  ''
                    ${pkgs.bash}/bin/bash ${./packages/screentime-backup/screentime-backup.test.sh} \
                      ${self.packages.${system}.screentime-backup}/bin/screentime-backup
                    touch "$out"
                  '';

              voice-memos-to-vault-cli-tests =
                pkgs.runCommand "voice-memos-to-vault-cli-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.coreutils
                      pkgs.ffmpeg-headless
                      pkgs.findutils
                      pkgs.git
                      pkgs.gnugrep
                      pkgs.jq
                      pkgs.sqlite
                    ];
                  }
                  ''
                    ${pkgs.bash}/bin/bash ${./packages/voice-memos-to-vault/voice-memos-to-vault.test.sh} \
                      ${self.packages.${system}.voice-memos-to-vault}/bin/voice-memos-to-vault
                    touch "$out"
                  '';

              discrawl-backup-darwin-assertions = import ./hosts/mactraitorpro/_tests/discrawl-backup.nix {
                darwinConfig = darwinHosts.MacTraitor-Pro;
                inherit pkgs;
              };

              discrawl-backup-cli-tests =
                pkgs.runCommand "discrawl-backup-cli-tests"
                  {
                    nativeBuildInputs = [
                      pkgs.coreutils
                      pkgs.gnugrep
                      pkgs.jq
                      pkgs.sqlite
                    ];
                  }
                  ''
                    ${pkgs.bash}/bin/bash ${./packages/discrawl-backup/discrawl-backup.test.sh} \
                      ${self.packages.${system}.discrawl-backup}/bin/discrawl-backup
                    touch "$out"
                  '';

              arch-review-darwin-assertions = import ./modules/agents/arch-review/_tests/eval-darwin.nix {
                macTraitorConfig = darwinHosts.MacTraitor-Pro;
                seqeratopConfig = darwinHosts.Seqeratop;
                inherit pkgs;
              };

              darwin-tailscaled-owner-assertions = import ./modules/services/tailscale/_tests/eval-darwin.nix {
                darwinConfig = darwinHosts.MacTraitor-Pro;
                inherit pkgs;
              };

              nuc-deployment-provenance = import ./hosts/nuc/_tests/deployment-provenance.nix {
                inherit pkgs;
              };

              pi-herdr-settings-tests = import ./modules/agents/pi/_tests/herdr-settings.nix {
                inherit lib pkgs;
              };

              herdr-native-tests = import ./modules/shell/herdr/_tests/native-check.nix {
                inherit lib pkgs inputs;
              };

              gatus-alerting-tests = import ./modules/services/gatus/_tests/check.nix {
                inherit inputs;
                pkgs = pkgs.extend self.overlays.gatus;
              };

              gatus-native-tests = import ./modules/services/gatus/_tests/check.nix {
                inherit inputs;
                pkgs = pkgs.extend self.overlays.gatus;
                native = true;
              };

              hass-health-tests =
                pkgs.runCommand "hass-health-tests"
                  {
                    nativeBuildInputs = [ (pkgs.python3.withPackages (ps: [ ps.websockets ])) ];
                  }
                  ''
                    export PYTHONDONTWRITEBYTECODE=1
                    python3 ${./modules/services/hass/_tests/test_hass_health.py} ${./modules/services/hass/hass-health.py}
                    python3 ${./modules/services/hass/_tests/test_monitor_gatus_incident.py} ${./modules/services/hass/monitor-gatus.py}
                    python3 ${./modules/services/hass/_tests/test_family_ops_handoff.py} ${./modules/services/hass/require-family-ops.sh} ${pkgs.jq}/bin/jq ${./modules/services/hass/retire-native.sh}
                    touch "$out"
                  '';
            }
            // lib.optionalAttrs (system == darwinSystem) {
              audio-priority-bar-regressions = import ./hosts/mactraitorpro/_tests/audio-priority-bar.nix {
                darwinConfig = self.darwinConfigurations."MacTraitor-Pro";
                inherit pkgs;
              };

              tinybar-darwin-assertions = import ./modules/desktop/apps/_tests/eval-darwin.nix {
                macTraitorConfig = self.darwinConfigurations."MacTraitor-Pro";
                seqeratopConfig = self.darwinConfigurations.Seqeratop;
                inherit pkgs;
              };

              rex-package-wiring =
                let
                  hasNeorex =
                    host:
                    let
                      cfg = self.darwinConfigurations.${host}.config;
                    in
                    builtins.any (p: (p.pname or "") == "neorex") cfg.home-manager.users.${cfg.user.name}.home.packages;
                in
                assert hasNeorex "MacTraitor-Pro";
                assert hasNeorex "Seqeratop";
                pkgs.runCommand "rex-package-wiring" { } ''
                  touch "$out"
                '';

              mactraitor-fail-closed-activation = import ./hosts/mactraitorpro/_tests/fail-closed-activation.nix {
                macTraitorConfig = self.darwinConfigurations."MacTraitor-Pro";
                seqeratopConfig = self.darwinConfigurations.Seqeratop;
                inherit inputs pkgs;
              };

              dji-mic-mini-receiver-mute-regressions =
                pkgs.runCommand "dji-mic-mini-receiver-mute-regressions"
                  {
                    __noChroot = true;
                    preferLocalBuild = true;
                    allowSubstitutes = false;
                    nativeBuildInputs = [ pkgs.jq ];
                  }
                  ''
                    export CLANG_MODULE_CACHE_PATH="$TMPDIR/clang-module-cache"
                    export SWIFT_MODULECACHE_PATH="$TMPDIR/swift-module-cache"
                    ${pkgs.bash}/bin/bash \
                      ${./packages/dji-mic-mini-receiver-mute/_tests/test-feedback.sh} \
                      ${./packages/dji-mic-mini-receiver-mute}
                    touch "$out"
                  '';

              dji-mic-mini-platform-boundaries =
                let
                  heyCheckSource = builtins.readFile ./scripts/validation.py;
                  heyCheckSelectsDjiChecks =
                    lib.hasInfix "dji-mic-mini-receiver-mute-regressions" heyCheckSource
                    && lib.hasInfix "dji-mic-mini-platform-boundaries" heyCheckSource;
                  boundariesHold =
                    !(builtins.hasAttr "dji-mic-mini-receiver-mute" self.packages.${linuxSystem})
                    && !(builtins.hasAttr "dji-mic-mini-receiver-mute-regressions" self.checks.${linuxSystem})
                    && heyCheckSelectsDjiChecks;
                in
                pkgs.runCommand "dji-mic-mini-platform-boundaries" { } ''
                  if ! ${if boundariesHold then "true" else "false"}; then
                    echo "DJI Mic Mini platform or standard-gate boundaries are not enforced" >&2
                    exit 1
                  fi
                  touch "$out"
                '';
            }
            // lib.optionalAttrs (system == "x86_64-linux") {
              # Declarative behavior tests moved with their config to Family Ops.
              ha-runtime-ownership = import ./modules/services/hass/_tests/eval-runtime-ownership.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              # Pure Nix eval: keep the Homebox pilot private and recoverable.
              homebox-assertions = import ./modules/services/homebox/_tests/eval-homebox.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              obsidian-sync-safety-assertions = import ./modules/services/obsidian-sync/_tests/eval-safety.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                darwinConfig = darwinHosts.MacTraitor-Pro;
                inherit pkgs;
              };

              nuc-container-runtime = import ./hosts/nuc/_tests/container-runtime.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              nuc-mill-docs-git-pull = import ./hosts/nuc/_tests/mill-docs-git-pull.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              nuc-mill-docs-coding-agent = import ./hosts/nuc/_tests/mill-docs-coding-agent.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              nuc-openssh-pq-kex = import ./hosts/nuc/_tests/openssh-pq-kex.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              nuc-tailscale-ssh = import ./hosts/nuc/_tests/tailscale-ssh.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                homeConfig = self.nixosConfigurations.nuc-home.config;
                inherit pkgs;
              };

              nuc-wake-meshify = import ./hosts/nuc/_tests/wake-meshify.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              nuc-ups-monitoring = import ./hosts/nuc/_tests/ups-monitoring.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };

              nuc-deployment-provenance-integration = import ./hosts/nuc/_tests/deployment-provenance.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                expectedAgentsWorkspaceRevision = inputs.agents-workspace.rev;
                inherit pkgs;
              };

              trmnl-agent-message-render =
                pkgs.runCommand "trmnl-agent-message-render"
                  {
                    # Liquid reads the shared template using Ruby's external encoding.
                    RUBYOPT = "-EUTF-8";
                    nativeBuildInputs = [
                      pkgs.bash
                      pkgs.geckodriver
                      pkgs.imagemagick
                      pkgs.python3
                      displayFirefox
                      displayTrmnlGems
                    ];
                  }
                  ''
                    export HOME="$TMPDIR/home"
                    export MOZ_HEADLESS=1
                    export SE_AVOID_STATS=true
                    mkdir -p "$HOME"
                    cp -R ${./config/trmnl/agent-message} source
                    chmod -R u+w source
                    cd source

                    python3 -m http.server 18932 \
                      --bind 127.0.0.1 \
                      --directory ${displayFrameworkAssets} \
                      >"$TMPDIR/framework-server.log" 2>&1 &
                    server_pid=$!
                    trap 'kill "$server_pid"' EXIT
                    server_ready=0
                    for _ in $(seq 1 50); do
                      if python3 -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:18932/css/3.2.0/plugins.css", timeout=1).close()' 2>/dev/null; then
                        server_ready=1
                        break
                      fi
                      sleep 0.1
                    done
                    if [ "$server_ready" -ne 1 ]; then
                      cat "$TMPDIR/framework-server.log" >&2
                      exit 1
                    fi
                    printf '\nframework_asset_host: "http://127.0.0.1:18932"\n' >> .trmnlp.yml

                    ${pkgs.bash}/bin/bash ./test_render.sh
                    touch $out
                  '';

              sparkyfitness-assertions = import ./modules/services/sparkyfitness/_tests/eval-sparkyfitness.nix {
                nixosConfig = self.nixosConfigurations.nuc;
                inherit pkgs;
              };
            }
            // lib.optionalAttrs (system == "x86_64-linux") {
              unas-late-bulk = import ./hosts/unas/tests/late-bulk.nix {
                inherit pkgs inputs;
                inherit (self.nixosConfigurations.unas.config) fileSystems;
              };
              unas-recovery = lib.my.mkServiceVmTest {
                name = "unas-recovery";
                modules = [ ./hosts/unas/modules/time-machine.nix ];
                extraConfig = {
                  environment.systemPackages = with pkgs; [
                    bash
                    bubblewrap
                    coreutils
                    findutils
                    gnugrep
                    gnused
                    gnutar
                    gzip
                    inetutils
                    nix
                    python3
                  ];
                  users.users.monimiller = {
                    isNormalUser = true;
                    uid = 1001;
                  };
                  virtualisation.fileSystems."/data/backup" = {
                    device = "tmpfs";
                    fsType = "tmpfs";
                    options = [
                      "nofail"
                      "x-systemd.requires=systemd-tmpfiles-setup.service"
                      "x-systemd.after=systemd-tmpfiles-setup.service"
                    ];
                  };
                };
                testScript = ''
                  start_all()
                  machine.wait_for_unit("multi-user.target")
                  machine.wait_for_unit("netatalk.service")
                  machine.succeed("findmnt --mountpoint /data/backup --types tmpfs")
                  machine.succeed('test "$(stat -c %u:%g:%a /data/backup/moni/time-machine)" = 1001:100:700')
                  machine.succeed("printf retained > /data/backup/moni/time-machine/existing-backup; systemctl restart netatalk.service")
                  machine.succeed("grep -Fx retained /data/backup/moni/time-machine/existing-backup")
                  machine.succeed("systemctl stop netatalk.service data-backup.mount")
                  machine.succeed("test ! -e /data/backup/moni/time-machine")
                  machine.succeed("systemctl start data-backup.mount; systemctl start netatalk.service")
                  machine.succeed('test "$(stat -c %u:%g:%a /data/backup/moni/time-machine)" = 1001:100:700')
                  machine.succeed("bash ${./.}/bin/tests/unas-recover.bash", timeout=300)
                '';
              };
            }
            // lib.optionalAttrs (system == "x86_64-linux") {
              vm-nuc-lan-routing = import ./hosts/nuc/_tests/lan-routing.nix {
                inherit pkgs;
                nuc = self.nixosConfigurations.nuc.config;
              };
              vm-nuc-agent-restart-guard = import ./hosts/nuc/_tests/agent-restart-guard.nix { inherit pkgs; };
            }
            # NixOS VM tests, auto-discovered from modules/**/_tests/*-test.nix.
            # They need QEMU, so x86_64-linux only — run on NUC or a Linux builder.
            // lib.optionalAttrs (system == "x86_64-linux") (lib.my.discoverVmTests ./modules);
        };
    };
}
