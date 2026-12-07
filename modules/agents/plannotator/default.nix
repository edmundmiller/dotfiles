{
  config,
  lib,
  pkgs,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.agents.plannotator;
  version = "0.29.23";
  piExtensionVersion = version;
  system = pkgs.stdenv.hostPlatform.system;
  releases = {
    aarch64-darwin = {
      asset = "plannotator-darwin-arm64";
      hash = "sha256-tn6yDczBlkbNVVTimBnzsJ2WNW9Ea/i+b/f2SLjdIos=";
    };
    x86_64-darwin = {
      asset = "plannotator-darwin-x64";
      hash = "sha256-k0/yA8fwuWyFpWr41tFv/S/NnzUepGJxd+bud7bNPoo=";
    };
    aarch64-linux = {
      asset = "plannotator-linux-arm64";
      hash = "sha256-SkqNodQLs0yKxfU5lgOI0JxQPafAPo1KsPMAhk6z60Y=";
    };
    x86_64-linux = {
      asset = "plannotator-linux-x64";
      hash = "sha256-+QSg52vC1HYerj16Sa9Gl1WkmN79Z7pgq8eHhbeKAcs=";
    };
  };
  release = releases.${system} or (throw "Plannotator does not publish a binary for ${system}");
  plannotator = pkgs.stdenvNoCC.mkDerivation {
    pname = "plannotator";
    inherit version;
    src = pkgs.fetchurl {
      url = "https://github.com/backnotprop/plannotator/releases/download/v${version}/${release.asset}";
      inherit (release) hash;
    };
    dontUnpack = true;
    installPhase = ''
      runHook preInstall
      install -Dm755 "$src" "$out/bin/plannotator"
      runHook postInstall
    '';
    meta = {
      description = "Visual review surface for coding-agent plans and diffs";
      homepage = "https://github.com/backnotprop/plannotator";
      license = with licenses; [
        asl20
        mit
      ];
      mainProgram = "plannotator";
      platforms = builtins.attrNames releases;
      sourceProvenance = [ sourceTypes.binaryNativeCode ];
    };
  };
  codexEnabled = config.modules.agents.codex.enable;
  herdrEnabled = config.modules.shell.herdr.enable;
  runtimes = [
    "pi"
    "claude"
    "codex"
    "opencode"
    "amp"
  ];
  runtimeEnabled = genAttrs runtimes (
    name:
    if name == "amp" then config.modules.agents.mcp.agents.amp else config.modules.agents.${name}.enable
  );
  agentEnabled = name: cfg.enable && runtimeEnabled.${name} && cfg.agents.${name}.enable;
  mcpAgentEnabled =
    name: agentEnabled name && name != "pi" && config.modules.agents.mcp.agents.${name};
  inboxConnected =
    name:
    mcpAgentEnabled name
    && config.modules.agents.mcp.enable
    && config.modules.agents.mcp.servers.plannotator-inbox.enable
    && !elem name config.modules.agents.mcp.servers.plannotator-inbox.excludeAgents;
  supportedAgentEnabled = any (name: runtimeEnabled.${name}) runtimes || herdrEnabled;
  inboxNote = builtins.readFile ../../../config/agents/plannotator-inbox.md;
  piExtensions = builtins.path {
    path = "${config.dotfiles.configDir}/pi/extensions";
    name = "pi-extensions";
  };
in
{
  options.modules.agents.plannotator = {
    enable = mkOption {
      type = types.bool;
      default = supportedAgentEnabled;
      defaultText = literalExpression "any enabled supported agent or Herdr";
      description = "Install Plannotator and configure each enabled supported agent.";
    };
    prompts.enable = mkBoolOpt true // {
      description = "Include the Inbox note only for enabled, connected agents.";
    };
    agents = genAttrs runtimes (name: {
      enable = mkBoolOpt true // {
        description = "Integrate Plannotator with ${name} when that agent is enabled.";
      };
    });
    package = mkOption {
      type = types.nullOr types.package;
      default = plannotator;
      description = "Pinned CLI package, or null to use the native installation.";
    };
    command = mkOption {
      type = types.str;
      readOnly = true;
      default =
        if cfg.package == null then "${config.user.home}/.local/bin/plannotator" else getExe cfg.package;
      description = "CLI executable shared by agent integrations and the Inbox service.";
    };
  };

  config = mkMerge [
    (mkIf codexEnabled {
      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation.plannotator-codex-cleanup = lib.hm.dag.entryAfter [ "codex-config-bootstrap" ] ''
            ${pkgs.python3}/bin/python3 ${./cleanup_codex.py} \
              --codex-hooks "$HOME/.codex/hooks.json"
          '';
        };
    })

    # Adopt only the upstream Claude note, allowing formatter-added blank lines.
    # Back it up before HM
    # takes ownership, or retires it when disabled. Edited notes are left alone.
    (mkIf config.modules.agents.claude.enable {
      home-manager.users.${config.user.name} = { lib, ... }: {
        home.activation.plannotator-note-migration = lib.hm.dag.entryBefore [ "checkLinkTargets" ] ''
          note="$HOME/.claude/rules/plannotator-inbox.md"
          if [ -f "$note" ] && [ ! -L "$note" ] &&
             ${pkgs.diffutils}/bin/diff -B -q "$note" ${../../../config/agents/plannotator-inbox.md} >/dev/null; then
            backup="$HOME/.local/state/plannotator/notes-backup"
            ${pkgs.coreutils}/bin/mkdir -p "$backup"
            destination="$(${pkgs.coreutils}/bin/mktemp "$backup/claude.XXXXXX")"
            ${pkgs.coreutils}/bin/mv "$note" "$destination"
          fi
        '';
      };
    })

    (mkIf cfg.enable {
      user.packages = optional (cfg.package != null) cfg.package;
      modules.agents.mcp.enable = mkDefault true;

      # Upstream registers the Inbox tool and reply wake only when opted in.
      env.PLANNOTATOR_INBOX_TOOL = "1";
      # Nix owns integrations. Opening the Inbox must not add
      # Codex hooks or rewrite the host-owned MCP configuration.
      env.PLANNOTATOR_INBOX_CONNECT = "0";
      env.PLANNOTATOR_INBOX_NOTES = "0";
      env.PLANNOTATOR_AUTO_UPDATE = if cfg.package == null then "1" else "0";

      # All tools stay local. Machine links provide a combined view, not remote MCP.
      modules.agents.mcp.servers.plannotator-inbox = {
        enable = mkDefault (any mcpAgentEnabled runtimes);
        transport = mkDefault "stdio";
        command = mkDefault cfg.command;
        args = mkDefault [
          "inbox"
          "mcp"
        ];
        excludeAgents = filter (name: !mcpAgentEnabled name) runtimes;
      };

      home.file = mkIf (agentEnabled "pi") {
        ".pi/agent/extensions/lazy-plannotator.ts".source = "${piExtensions}/lazy-plannotator.ts";
      };

      home-manager.users.${config.user.name} =
        {
          lib,
          ...
        }:
        {
          xdg.configFile = mkIf (cfg.prompts.enable && inboxConnected "opencode") {
            "opencode/AGENTS.md".text = lib.mkAfter ("\n" + inboxNote);
          };
          home.file = mkIf cfg.prompts.enable (mkMerge [
            (mkIf (agentEnabled "pi") {
              ".pi/agent/AGENTS.md".text = lib.mkAfter ("\n" + inboxNote);
            })
            (mkIf (inboxConnected "claude") {
              ".claude/rules/plannotator-inbox.md".text = inboxNote;
            })
            (mkIf (inboxConnected "codex") {
              ".codex/AGENTS.md".text = lib.mkAfter ("\n" + inboxNote);
            })
            (mkIf (inboxConnected "amp") {
              ".config/amp/AGENTS.md".text = lib.mkAfter ("\n" + inboxNote);
            })
          ]);
        };

      modules.agents.pi.extraPackages = mkIf (agentEnabled "pi") [
        {
          source = "npm:@plannotator/pi-extension@${piExtensionVersion}";
          # The thin registrar loads at session start when Inbox is enabled;
          # otherwise it defers the package entrypoint until first use.
          extensions = [ ];
        }
      ];
    })
  ];
}
