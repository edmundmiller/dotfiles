{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  cfg = config.modules.desktop.macos.indexing;
  inHome = map (path: "${config.user.home}/${path}");
  manifest = pkgs.writeText "macos-dev-exclusions.json" (
    builtins.toJSON {
      spotlight = cfg.spotlightPaths;
      timeMachine = cfg.timeMachinePaths;
    }
  );
  reconcile = pkgs.writeShellScriptBin "macos-dev-exclusions" ''
    # nixpkgs' default Python (3.14) aborts in `import ctypes` on macOS 27
    # (libffi trampoline assertion), which killed every run. 3.11 imports it.
    exec ${pkgs.python311}/bin/python3 ${../../../config/macos/indexing.py} ${manifest} "$@"
  '';
in
{
  options.modules.desktop.macos.indexing = {
    spotlightPaths = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = inHome [
        "src"
        "repos"
        "Code"
        "dev"
        "Projects"
        "GitHub"
        "Workspace"
        "Development"
        "www"
        "worktrees"
        "orca/workspaces"
        "conductor"
        ".config/dotfiles"
        ".config/workspaces"
        ".codex"
        ".claude"
        ".cursor"
        ".gemini"
        ".grok"
        ".herdr/worktrees"
        ".t3/worktrees"
        ".local/share/rex/workspaces"
        ".amp"
        "Library/Caches"
        "Library/pnpm"
        "Library/Application Support/Claude"
        "Library/Application Support/Codex"
        "Library/Application Support/Cursor"
        "Library/Application Support/Antigravity"
      ];
      description = ''
        Absolute local project and agent directories excluded from Spotlight
        Privacy. Existing directories only; symlinks resolve to their targets.
        Descendants, including node_modules, .direnv and target, are covered.
        Remote Amp Orb filesystems are unaffected.
      '';
    };
    timeMachinePaths = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = inHome [
        ".npm/_cacache"
        ".bun/install/cache"
        ".cache/uv"
        ".cache/pnpm"
        ".cargo/registry"
        ".cargo/git"
        ".local/share/mise/downloads"
        # Keep pnpm's other state and agent settings, history and worktrees backed up.
        "Library/pnpm/store"
      ];
      description = ''
        Absolute disposable cache directories excluded with tmutil's sticky
        exclusion. Source repositories and worktrees remain backed up by default
        because they may contain unpushed work. Library/Caches is already excluded
        by macOS. Add project roots here only if another backup protects them.
      '';
    };
  };

  config = lib.optionalAttrs isDarwin (
    lib.mkIf config.modules.desktop.macos.enable {
      environment.systemPackages = [ reconcile ];

      # sudo changes credentials, not the launchd bootstrap namespace used by
      # Spotlight. Enter the user's session before dropping root privileges.
      # The login agent retries, so report incomplete work in hey re's summary.
      system.activationScripts.postActivation.text = lib.mkAfter ''
        if ! (
          set -o pipefail
          /bin/launchctl asuser "$(/usr/bin/id -u ${lib.escapeShellArg config.user.name})" \
            /usr/bin/sudo -H -u ${lib.escapeShellArg config.user.name} ${reconcile}/bin/macos-dev-exclusions 2>&1 |
            /usr/bin/sed 's/^/macos-dev-exclusions (activation): /' >&2
        ); then
          echo "Development indexing exclusions: skipped; reconciliation failed, retries at login and hourly. Run macos-dev-exclusions --check" >&2
        fi
      '';

      # Retry missing future roots and transient Spotlight failures without
      # crawling repositories or installing one watcher per dependency directory.
      launchd.user.agents.macos-dev-exclusions = {
        command = "${reconcile}/bin/macos-dev-exclusions";
        serviceConfig = {
          RunAtLoad = true;
          StartInterval = 3600;
          ProcessType = "Background";
          LowPriorityIO = true;
          StandardOutPath = "${config.user.home}/Library/Logs/macos-dev-exclusions.log";
          StandardErrorPath = "${config.user.home}/Library/Logs/macos-dev-exclusions.err.log";
        };
      };
    }
  );
}
