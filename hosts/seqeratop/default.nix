{
  config,
  lib,
  pkgs,
  ...
}:
{
  imports = [
    ./agento11y.nix
    ./seqera-skills.nix
  ];

  config = {
    modules = {
      editors = {
        default = "nvim";
        emacs.enable = true;
        vim.enable = true;
        zed.enable = true;
        file-associations = {
          enable = true;
          editor = "zed";
        };
      };
      dev = {
        nextflow.enable = true;
        node.enable = true;
        node.useFnm = true;
        python.enable = true;
        python.conda.enable = true;
      };

      shell = {
        "1password".enable = true;
        amoxide.enable = true;
        agentBrowser.enable = true;
        druk.enable = true;
        skillkit.enable = true;
        mise = {
          enable = true;
          # Frontier's min_version is ahead of nixpkgs' mise.
          homebrew = true;
          ownGlobalConfig = true;
        };
        git.enable = true;
        git.hunk.enable = true;
        git.diffs.enable = true;
        jj.enable = true;
        acpx.enable = true;
        cliamp.enable = true;
        # Rex owns panes and sessions on this Mac; Herdr stays a server-side hc CLI.
        herdr.enable = false;
        rex = {
          enable = true;
          slack.enable = true;
        };
        zsh.enable = true;
        mo.enable = true;
        # Weekly Sunday preview so disk pressure is visible before it slows the Mac.
        mo.diskReport.enable = true;
        mo.agentPrune.enable = true;
        mo.cachePrune.enable = true;
        # Scan roots for `mo purge` (build-artifact cleanup). This list
        # REPLACES mole's built-in defaults, so anything omitted here is
        # never scanned. Nonexistent dirs are a harmless no-op and are kept
        # so coverage kicks in automatically if they ever appear.
        #
        # Deliberate omissions:
        #   ~/Library/CloudStorage — mole scans this by default, but purging
        #     artifacts inside iCloud/Google Drive propagates deletions to
        #     other machines and can force-download dataless files.
        #   ~/Repos — same inode as ~/repos on case-insensitive APFS.
        mo.purgePaths = [
          # Actually in use on this host
          "~/src"
          "~/repos"
          "~/.codex/worktrees"
          # Mole defaults, kept for future coverage
          "~/.claude/worktrees"
          "~/www"
          "~/dev"
          "~/Projects"
          "~/GitHub"
          "~/Code"
          "~/Workspace"
          "~/Development"
        ];
      };

      agents = {
        default = "pi";
        browse.enable = true;
        mcp = {
          enable = true;
          agents.amp = true;
          servers = {
            browse.enable = true;
            github.enable = true;
            openrouter.enable = true;
            # Work integrations stay on this host, never in the shared catalog.
            seqera = {
              enable = true;
              url = "https://mcp.seqera.io/mcp";
              # Launches stay available; protect shared Platform state.
              denyTools = [
                "platform_delete_action"
                "platform_delete_compute_env"
                "platform_delete_credentials"
                "platform_delete_data_link"
                "platform_delete_data_link_content"
                "platform_delete_dataset"
                "platform_delete_organization"
                "platform_delete_pipeline"
                "platform_delete_studio"
                "platform_create_credentials"
                "platform_update_credentials"
                "platform_create_organization"
                "platform_update_organization"
                "platform_create_compute_env"
                "platform_update_compute_env"
              ];
            };
            rocketlane = {
              enable = true;
              url = "https://rocket-mcp.rl-platforms.rocketlane.com/mcp";
              description = "Rocketlane projects, tasks, phases, timesheets and users.";
            };
            # Needs an Avoma Organization/Enterprise plan or the API Access add-on.
            avoma = {
              enable = true;
              url = "https://mcp.avoma.com/mcp";
              description = "Avoma meetings, transcripts, notes and scorecards.";
            };
            # Read meetings recorded locally by the enabled Hex app.
            hex = {
              enable = true;
              transport = "stdio";
              command = "/run/current-system/sw/bin/hex";
              args = [
                "mcp"
                "--meetings-dir"
                "${config.user.home}/.blood-hex/meetings"
              ];
            };
            # Screen Studio serves this endpoint only while the app is open.
            screen-studio = {
              enable = true;
              url = "http://127.0.0.1:38240/mcp";
              description = "Record, edit, transcribe and export Screen Studio videos; needs the app open.";
              denyTools = [
                "project_export_link"
                "app_preferences_update"
              ];
            };
          };
        };
        pi = {
          enable = true;
          classifierModel = {
            provider = "openrouter";
            id = "openai/gpt-6-luna-decisions";
          };
          defaultProvider = "anthropic";
          defaultModel = "claude-opus-5-6";
          # Ctrl+P cycle for the human: Opus 5.6, Astra, Fable (Rex coordinator),
          # then Opus 5.5 for side-by-side checks of prompts tuned on it.
          # Agents can still pick any available model with --model.
          enabledModels = [
            "anthropic/claude-opus-5-6"
            "openai-codex/gpt-6.3-astra"
            "anthropic/claude-fable-5-2"
            "anthropic/claude-opus-5-5"
          ];
          roam.enable = true;
        };
        agentsview.enable = true;
        traces.localArchive = true;
        # Monday 08:00 headless Pi review of last week's repeated patches.
        archReview.enable = true;
        claude.enable = true;
        # Use the native installer (~/.local/bin/claude); llm-agents lags releases.
        claude.package.enable = false;
        codex = {
          enable = true;
        };
        opencode.enable = true;
      };

      services = {
        obsidian-sync.enable = false;
        containers = {
          enable = true;
          provider = "orbstack";
        };
        ssh.enable = true;
        mosh.enable = true;
      };

      desktop.macos.enable = true;
      desktop.macos.loadwatch.enable = true;
      # Everything else is removed on `hey re`; `hey login-items` shows drift.
      # Spaceman starts from its own launchd agent (modules/desktop/apps/spaceman.nix).
      desktop.macos.loginItems = {
        enable = true;
        apps = [
          "/Applications/Cloudflare WARP.app"
          "/Applications/Okta Verify.app"
          "/Applications/Nextflow Desktop.app"
          "/Applications/Avoma.app"
          # Registers itself through SMAppService; listed so the config matches reality.
          "/Applications/Google Drive.app"
          "/Applications/Claude.app"
          "/Applications/Raycast.app"
          "${config.user.home}/Applications/Hex.app"
          "/Applications/CleanShot X.app"
          "/Applications/LookAway.app"
          "/Applications/BetterDisplay.app"
          "/Applications/Amphetamine.app"
          "/Applications/BUSY.app"
          "/Applications/Rex.app"
        ];
      };

      desktop = {
        apps.audioPriorityBar.enable = true;
        apps.meetingBusylight = {
          enable = true;
          meetingEndStatus = "offline";
        };
        apps.hex = {
          enable = true;
          vocabularySecrets = [
            "personal"
            "work"
          ];
          inherit (lib.importJSON ../../config/hex/managed-settings.json) settings modes;
        };
        apps.pedalMeet.enable = true;
        apps.raycast.enable = true;
        apps.spaceman.enable = true;
        apps.streamdeckNeo.enable = true;
        apps.tinybar.enable = true;
        # Replaces Harper Desktop. Signed with the login Keychain's Apple
        # Development identity so Accessibility survives rebuilds.
        apps.tinytype = {
          enable = true;
          signingIdentity = "66173A0D95AA16EF29DD0E30704CFE8EA2909057";
        };
        apps.tldraw.enable = true;
        term = {
          ghostty = {
            enable = true;
            macosTerminalProfileName = "Seqera";
            # Stylix drives ghostty colors from the Seqera Dark base16 scheme
            # (see modules.theme.stylix below); the theme stack owns the matching
            # Herdr/Pi/Hunk adapters and links named Seqera Ghostty themes.
            configInit = ''
              font-family = JetBrains Mono
              font-size = 14
            '';
          };
          themeStack = {
            enable = true;
            variant = "seqera";
          };
        };
      };

      # Stylix: drive the whole theme from the Seqera brand palette so
      # ghostty, vim/bat/btop/etc. all match the existing SeqeraDark
      # configuration. Scheme yaml is mirrored from
      # config/ghostty/themes/SeqeraDark.
      theme.stylix = {
        enable = true;
        polarity = "dark";
        base16Scheme = "${config.dotfiles.configDir}/themes/seqera-dark.yaml";
        # Use the module's generated solid-color placeholder instead of a
        # machine-local Downloads path, so evaluation is reproducible.
        fallbackImageColor = "201637"; # Seqera deep purple (base00)
        fonts.monospace = {
          package = pkgs.jetbrains-mono;
          name = "JetBrains Mono";
        };
      };
    };

    # Override the primary user for this host
    system.primaryUser = "edmundmiller";

    # Touch ID for sudo. reattach moves panes started by the Rex server
    # into the GUI session, where pam_tid can reach the sensor. It needs the
    # lid open or the Magic Keyboard connected.
    security.pam.services.sudo_local = {
      touchIdAuth = true;
      reattach = true;
    };

    ## CPU
    # 11 cores; pairs with determinateNix.customSettings.cores = 2
    # (modules/darwin-base.nix). nix-darwin's max-jobs = auto would
    # resolve to 11 here, and auto x all-cores lets 121 threads run.
    determinateNix.customSettings.max-jobs = lib.mkDefault 6;

    # Configure nix-homebrew for proper privilege management
    nix-homebrew = {
      enable = true;
      user = "edmundmiller";
      # Rosetta isn't installed and no declared brew needs Intel; managing the
      # /usr/local prefix without it only warned on every activation.
      enableRosetta = false;
      autoMigrate = true; # Migrate existing homebrew installation
      mutableTaps = true; # Allow mutable taps for flexibility
    };

    # Use homebrew to install casks and Mac App Store apps
    homebrew = {
      enable = true;

      onActivation = {
        extraEnv.HOMEBREW_BUNDLE_CASK_SKIP = "rooms"; # Unsupported postflight keywords in pinned Homebrew.
        extraFlags = [ "--quiet" ]; # Reduce Homebrew activation chatter
      };
    }
    // (import ./homebrew.nix);

    environment.systemPackages = with pkgs; [
      llm-agents.qmd
      my.airband
      my.betteraudio
      my.calinator
      my.emeraldian
      my.excalidraw-cli
      my.grafatui # Prometheus dashboards in the terminal; no auth support, so no Grafana Cloud config
      my.zele
      my.quill
      my.work-calendar-busy
    ];

    # Finicky (homebrew.nix) owns http(s) and routes per config/finicky/finicky.js.
    # macOS asks once to confirm the default-browser change.
    system.activationScripts.postActivation.text = lib.mkAfter ''
      if ! sudo -u ${config.system.primaryUser} ${pkgs.duti}/bin/duti -s se.johnste.finicky http \
        || ! sudo -u ${config.system.primaryUser} ${pkgs.duti}/bin/duti -s se.johnste.finicky https; then
        echo "Warning: could not make Finicky the default browser" >&2
      fi
    '';

    home-manager.users.${config.user.name} =
      { lib, ... }:
      {
        # Seqera public key (op://Employee/Seqera Key) on disk. The matching
        # private key is ~/.ssh/id_ed25519 on this host.
        home.file.".finicky.js".source = "${config.dotfiles.configDir}/finicky/finicky.js";

        home.file.".ssh/seqera.pub".text =
          "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKLH5ywipRADaxVcZ/kK2Pg9kwRZyj/ABEurj+5KXHty Seqera Key\n";

        # All SSH uses on-disk keys, never the 1Password agent, so agents
        # (and locked-screen or lid-shut runs) cannot raise approval prompts.
        # id_ed25519 is already a GitHub auth key and the signing key; other
        # hosts fall back to ssh's default key files or their own IdentityFile.
        # Included first via ~/.ssh/1password-quiet-hours.conf (modules/services/ssh.nix),
        # so these values win over the later `Host *` 1Password agent setting.
        home.file.".ssh/on-disk-keys.conf".text = ''
          Host github.com
              IdentityFile ~/.ssh/id_ed25519
              IdentitiesOnly yes

          Host *
              IdentityAgent none
        '';

        # sf CLI's bundled plugin-telemetry (3.7.2) spawns a detached
        # upload.js per invocation that finishes its upload but never exits:
        # the AppInsights reporter leaves un-unref'd libuv handles, so each
        # process parks in kevent forever holding ~84MB. 229 of them had
        # accumulated here and filled swap. Disabling telemetry stops the
        # spawns entirely.
        home.sessionVariables = {
          SF_DISABLE_TELEMETRY = "true";
        };

        home.activation.removeLegacyQmd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          rm -f "$HOME/.bun/bin/qmd" "$HOME/.cache/npm/bin/qmd"
        '';

        home.activation.removeLegacyBunClis = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          legacy="$HOME/.bun/bin/excalidraw"
          if [ -L "$legacy" ]; then
            case "$(readlink "$legacy")" in
              ../install/global/node_modules/*|"$HOME"/.bun/install/global/node_modules/*)
                rm "$legacy"
                ;;
            esac
          fi
        '';
      };

  };
}
