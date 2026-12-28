# modules/agents/pi/default.nix
#
# Pi coding agent configuration
# https://github.com/badlogic/pi-mono/tree/main/packages/coding-agent
#
# Pi is a terminal-based AI coding assistant. This module:
# - Configures Ghostty keybindings when Ghostty is enabled
# - Auto-discovers prompt templates from config/pi/prompts/
# - Loads generated shared skills from ~/.agents/skills/
# - Loads Pi-specific skills from ~/.pi/agent/skills/
# - Project-local skills should live in .agents/skills/
# - Installs the shared thin core as AGENTS.md
# - Strips // comments from settings.jsonc (pi only supports standard JSON)
#
# Note: The shift+enter keybinding conflicts with OpenCode's binding.
# See config/ghostty/pi-keybindings.conf for details.
#
# Note: settings.json is nix-managed (read-only). Pi will show a warning
# "Could not save settings file" when it tries to persist runtime state
# (e.g., last selected model). This is expected and harmless.
{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.agents.pi;
  ghosttyCfg = config.modules.desktop.term.ghostty;
  inherit (config.dotfiles) configDir;

  # Pre-built node_modules for packages/pi-packages with npm dependencies
  piPkgDeps = import ./lib/_pi-package-deps.nix {
    inherit pkgs;
    piPkgsDir = ../../../packages/pi-packages;
  };

  secretRefsJson = pkgs.writeText "pi-secret-references.json" (builtins.toJSON cfg.secretReferences);
  honchoEnv = lib.optionalAttrs cfg.honcho.enable (
    {
      HONCHO_ENABLED = "true";
      HONCHO_WORKSPACE_ID = cfg.honcho.workspace;
      HONCHO_PEER_NAME = cfg.honcho.peerName;
      HONCHO_AI_PEER = cfg.honcho.aiPeer;
      HONCHO_SESSION_STRATEGY = cfg.honcho.sessionStrategy;
    }
    // lib.optionalAttrs (cfg.honcho.url != "") {
      HONCHO_URL = cfg.honcho.url;
    }
  );
  honchoEnvJson = pkgs.writeText "pi-honcho-env.json" (builtins.toJSON honchoEnv);
  opBin =
    let
      resolved = builtins.tryEval (lib.getExe pkgs._1password-cli);
    in
    if resolved.success then resolved.value else "op";
  opReadTimeoutSeconds = 15;
  piRequiredSecretKeys = lib.unique (
    cfg.requiredSecretKeys ++ lib.optionals cfg.honcho.enable [ "HONCHO_API_KEY" ]
  );
  piRequiredSecretKeysJson = pkgs.writeText "pi-required-secret-keys.json" (
    builtins.toJSON piRequiredSecretKeys
  );
  piSecretPreflightScript = pkgs.writers.writePython3 "pi-secret-preflight" { } ''
    import json
    import os
    import pathlib
    import sys


    required_keys_path = pathlib.Path(
        ${builtins.toJSON piRequiredSecretKeysJson}
    )
    required = [
        key
        for key in json.loads(required_keys_path.read_text(encoding="utf-8"))
        if key
    ]
    if not required:
        raise SystemExit(0)

    dotenv_path = pathlib.Path.home() / ".pi" / "agent" / ".env"
    dotenv_values = {}
    if dotenv_path.exists():
        for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, sep, value = line.partition("=")
            if not sep:
                continue
            dotenv_values[key] = value

    missing = []
    for key in required:
        value = os.environ.get(key)
        if value is None:
            value = dotenv_values.get(key)
        if value is None or value == "":
            missing.append(key)

    if missing:
        print(
            "error: pi startup blocked; missing required secret env var(s): "
            f"{', '.join(missing)}",
            file=sys.stderr,
        )
        print(
            f"error: checked process environment and dotenv file: {dotenv_path}",
            file=sys.stderr,
        )
        print(
            "error: unlock 1Password and run `hey re`, or export these env "
            "vars before starting pi.",
            file=sys.stderr,
        )
        raise SystemExit(42)
  '';
  piPackageWithRuntimeWrapper = import ./lib/_runtime-wrapper.nix {
    inherit lib pkgs piSecretPreflightScript;
  };

  agentCore =
    builtins.readFile "${configDir}/agents/core.md"
    + lib.optionalString (cfg.classifierModel != null) (
      "\n"
      + lib.replaceStrings [ "@classifierModel@" ] [ (builtins.toJSON cfg.classifierModel) ] (
        builtins.readFile "${configDir}/pi/classifier-instructions.md"
      )
    );

  markdownFilesIn =
    dir:
    if builtins.pathExists dir then
      builtins.filter (lib.hasSuffix ".md") (builtins.attrNames (builtins.readDir dir))
    else
      [ ];

  mkPiAgentLinks =
    targetDir: sourceDir: files:
    lib.listToAttrs (
      map (file: {
        name = ".pi/agent/${targetDir}/${file}";
        value.source = "${sourceDir}/${file}";
      }) files
    );

  # Dynamically discover prompt templates from config/pi/prompts/
  promptsDir = "${configDir}/pi/prompts";
  promptLinks = mkPiAgentLinks "prompts" promptsDir (markdownFilesIn promptsDir);

  # Note: skills/catalog/ entries are managed by agent-skills-nix
  # (skills/flake.nix). Shared defaults go to ~/.agents/skills; only Pi-specific
  # skills go to ~/.pi/agent/skills to avoid duplicate discovery conflicts.

  # Parse JSONC settings (strips comments and trailing commas via lib.my.readJsonc)
  piSettingsParsedResult = readJsonc "${configDir}/pi/settings.jsonc";
  piSettingsParsed =
    if !piSettingsParsedResult.success then
      builtins.throw "pi settings.jsonc produced invalid JSON after stripping comments/trailing commas. Run: nix eval --expr 'builtins.fromJSON (builtins.readFile ./result-settings.json)' to debug."
    else
      piSettingsParsedResult.value;

  # Deploy strict JSON: the policy source contains comments and trailing commas.
  piPermissionParsedResult = readJsonc "${configDir}/pi/pi-permission-system.jsonc";
  piPermissionSystemConfig =
    if !piPermissionParsedResult.success then
      builtins.throw "pi pi-permission-system.jsonc produced invalid JSON after stripping comments/trailing commas."
    else
      builtins.toJSON piPermissionParsedResult.value;

  desktopPiHost = ghosttyCfg.enable || config.modules.desktop.macos.enable || isDarwin;
  packageProfiles = builtins.fromJSON (builtins.readFile "${configDir}/pi/package-profiles.json");
  settings = import ./lib/_settings.nix {
    inherit
      cfg
      lib
      piSettingsParsed
      ;
    profilePackages = lib.concatMap (name: packageProfiles.${name}) (lib.unique cfg.packageProfiles);
    piGithubToolsPackage = pkgs.my.pi-github-tools;
    # https://mise.jdx.dev/agents.html: each Bash command gets the tools and
    # [env] of the directory it runs in, as an activated shell would.
    shellCommandPrefix =
      let
        miseCfg = attrByPath [ "modules" "shell" "mise" ] { enable = false; } config;
      in
      if miseCfg.enable then "eval \"$(${escapeShellArg miseCfg.bin} hook-env -s bash)\"" else null;
  };
in
{
  options.modules.agents.pi = {
    enable = mkBoolOpt false;
    roam.enable = mkBoolOpt false;
    enabledModels = mkOption {
      type = types.listOf types.str;
      default = piSettingsParsed.enabledModels or [ ];
      description = "Base Pi models enabled for model cycling. Defaults to config/pi/settings.jsonc.";
    };
    defaultProvider = mkOption {
      type = types.nullOr types.str;
      default = null;
      description = "Optional override for Pi settings defaultProvider. Null keeps config/pi/settings.jsonc.";
    };
    defaultModel = mkOption {
      type = types.nullOr types.str;
      default = null;
      description = "Optional override for Pi settings defaultModel. Null keeps config/pi/settings.jsonc.";
    };
    classifierModel = mkOption {
      type = types.nullOr (
        types.submodule {
          options = {
            provider = mkOption {
              type = types.str;
              description = "Pi classifier provider ID.";
            };
            id = mkOption {
              type = types.str;
              description = "Classifier model ID within the provider.";
            };
          };
        }
      );
      # Jev everywhere; a host overrides it (Seqeratop uses OpenRouter's Luna Decisions).
      default = {
        provider = "typesafe";
        id = "jev-latest";
      };
      description = "Host classifier for Pi agent instructions and session highlights. Null disables both. Credentials use Pi auth.json or provider environment variables.";
    };
    computerUse.enable = mkOption {
      type = types.bool;
      default = false;
      description = "Explicitly opt into Pi GUI/browser computer-use tools and their native helper permissions.";
    };
    gitTools.enable = mkOption {
      type = types.bool;
      default = config.modules.shell.git.enable;
      description = "Enable Pi GitHub tools when shell git tooling is enabled.";
    };
    statusUi.enable = mkOption {
      type = types.bool;
      default = desktopPiHost;
      description = "Enable Pi status and usage quota UI packages on interactive desktop hosts.";
    };
    contextMemory.enable = mkOption {
      type = types.bool;
      default = false;
      description = "Opt into pi-context in addition to the base pi-memory integration. Honcho has its own toggle.";
    };
    honcho = {
      enable = mkBoolOpt false;
      workspace = mkOption {
        type = types.str;
        default = "pi";
        description = "Honcho workspace ID for pi-honcho-memory.";
      };
      peerName = mkOption {
        type = types.str;
        default = "Edmund";
        description = "Human peer name used by pi-honcho-memory.";
      };
      aiPeer = mkOption {
        type = types.str;
        default = "pi";
        description = "AI peer name used by pi-honcho-memory.";
      };
      sessionStrategy = mkOption {
        type = types.enum [
          "repo"
          "git-branch"
          "directory"
        ];
        default = "directory";
        description = "Session scoping strategy for pi-honcho-memory.";
      };
      url = mkOption {
        type = types.str;
        default = "";
        description = "Optional Honcho base URL override for pi-honcho-memory.";
      };
    };
    secretReferences = mkOption {
      type = types.attrsOf types.str;
      default = { };
      description = "1Password secret references materialized into ~/.pi/agent/.env";
    };
    requiredSecretKeys = mkOption {
      type = types.listOf types.str;
      default = [ ];
      example = [ "HONCHO_API_KEY" ];
      description = ''
        Additional pi secrets that must be present at runtime startup.
        Missing required keys fail pi startup in a wrapper preflight, but
        activation/rebuild remains non-fatal.
      '';
    };
    packageProfiles = mkOption {
      type = types.listOf (types.enum (builtins.attrNames packageProfiles));
      default = lib.optional desktopPiHost "desktop";
      description = "Pi package groups: desktop adds image attachments, coordination adds Intercom and semaphore locks, diagnostics enables Observatory recording.";
    };
    extraPackages = mkOption {
      type = types.listOf (types.either types.str types.attrs);
      default = [ ];
      description = "Additional pi package paths or filtered package entries to inject into settings.json packages list";
    };
  };

  config = mkIf cfg.enable {
    assertions = settings.piConflictAssertions ++ [
      {
        assertion = !cfg.roam.enable || isDarwin;
        message = "Pi Roam currently supports macOS only.";
      }
    ];

    # Teach Hex dictation the product name only where Pi Roam is installed.
    modules.desktop.apps.hex.vocabulary = mkIf cfg.roam.enable {
      "Pi Roam" = [
        "pyroam"
        "pie roam"
        "pi rome"
        "pie rome"
        "pyrome"
      ];
    };

    # When Ghostty is enabled, add pi-specific keybindings
    # mkAfter ensures pi's shift+enter binding wins over opencode's
    modules.desktop.term.ghostty.keybindingFiles = mkIf ghosttyCfg.enable (mkAfter [
      "${configDir}/ghostty/pi-keybindings.conf"
    ]);

    "user.packages" = [
      (lib.hiPrio piPackageWithRuntimeWrapper)
      pkgs.llm-agents."beads-rust"
      pkgs.llm-agents.rtk
      pkgs.llm-agents.toon
      pkgs.llm-agents.zat
      pkgs.bun # still needed for extensions/packages workspace
      pkgs.delta # syntax-highlighted diffs
    ]
    ++ lib.optionals (cfg.roam.enable && isDarwin) [ pkgs.my.pi-roam ];
    env.BUN_INSTALL = mkDefault "$HOME/.bun";
    env.PATH = mkAfter [ "$HOME/.bun/bin" ];
    # PI_SKIP_VERSION_CHECK already set by llm-agents wrapper, but keep for bun-installed tools
    env.PI_SKIP_VERSION_CHECK = "1";
    env.PI_EMPHASIS_GUIDANCE = "0";
    # Keep Pi pointed at the nix-managed agent root so package discovery,
    # settings.json, and permission policy files are loaded consistently.
    # Individual writable files (sessions, auth, cache) live alongside the
    # managed symlinks under ~/.pi/agent.
    env.PI_CODING_AGENT_DIR = "$HOME/.pi/agent";
    # pi-github-tools reads GITHUB_PAT; the runtime wrapper resolves it at launch.
    environment.shellAliases = {
      nbt = "pi -nbt";
    };

    # Pi configuration via home-manager
    # - skills/catalog/ → ~/.agents/skills/
    # - project-local skills should live in .agents/skills/
    # - ~/.agents/skills/ auto-discovered by Pi natively
    # - AGENTS.md contains the bounded shared core
    # - settings.json stripped of comments (pi only supports standard JSON)
    home-manager.users.${config.user.name} =
      { lib, ... }:
      {
        xdg.configFile."pi/server/default/pi.json" = lib.mkIf cfg.roam.enable {
          source = "${configDir}/pi/roam.json";
        };

        home.file = import ./lib/_home-files.nix {
          statusUi = cfg.statusUi.enable;
          inherit (cfg) classifierModel;
          inherit
            builtins
            configDir
            agentCore
            piPkgDeps
            piPermissionSystemConfig
            promptLinks
            ;
          piPstack = pkgs.my.pistack;
          piThimble = pkgs.my.pi-thimble;
          piMpl = pkgs.my.pi-mpl;
          inherit (settings) piSettingsValidated;
        };

        home.activation = import ./lib/_activation.nix {
          inherit
            pkgs
            secretRefsJson
            honchoEnvJson
            opBin
            opReadTimeoutSeconds
            escapeShellArg
            ;
          hmLib = lib;
        };
      };
  };
}
