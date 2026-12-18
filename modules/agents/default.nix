{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.modules.agents;
  miseCfg = lib.attrByPath [ "modules" "shell" "mise" ] { enable = false; } config;
  # Starts the host's default coding agent, or `--agent NAME`, with an optional
  # first prompt. Each agent spells "start interactive with this message" its own way.
  codingAgent = pkgs.writeShellApplication {
    name = "coding-agent";
    text = ''
      agent=''${DEFAULT_CODING_AGENT:-${cfg.default}}
      if [[ ''${1:-} == --agent ]]; then
        agent=''${2:?--agent needs a command name}
        shift 2
      fi
      prompt=''${1:-}
      if [[ $agent == amp && -n $prompt ]]; then
        # Amp has no prompt argument; a piped message starts an interactive session.
        exec amp < <(printf '%s\n' "$prompt")
      fi
      exec "$agent" ''${prompt:+"$prompt"}
    '';
  };
in
{
  options.modules.agents.default = lib.mkOption {
    type = lib.types.strMatching "[A-Za-z0-9._-]+";
    default = "pi";
    example = "amp";
    description = ''
      Host-wide default coding agent command. Exported as `DEFAULT_CODING_AGENT`
      (a repo can override it with mise) and launched by `coding-agent`.
    '';
  };

  config = {
    env.DEFAULT_CODING_AGENT = cfg.default;
    user.packages = [
      codingAgent
      pkgs.my.bend
      pkgs.my.callstack-diff
      pkgs.my.fx
      pkgs.my.sgrep
    ];

    # The quoted option is the one modules/options.nix aliases into
    # home-manager, so the CLI lands on PATH everywhere and Darwin's copyApps
    # installs Darkline.app; the plain `user.packages` list above only reaches
    # NixOS user profiles.
    "user.packages" = [ pkgs.my.darkline ];

    # Darkline's CLI is also a stdio MCP server over local PDFs; every host
    # reconciling agent MCP gets it (see config/agents/mcp.nix).
    modules.agents.mcp.servers.darkline.enable = lib.mkDefault config.modules.agents.mcp.enable;

    # mise ships a skill for the running version (https://mise.jdx.dev/agents.html)
    # and links it into ~/.agents/skills, where Pi, Codex and OpenCode look.
    # Releases before 2026.12.9 have no skill and link nothing.
    home-manager.users.${config.user.name} =
      { lib, ... }:
      {
        home.activation.mise-agent-skill = lib.mkIf miseCfg.enable (
          lib.hm.dag.entryAfter [ "dotfiles-agent-skills" ] ''
            ${lib.escapeShellArg miseCfg.bin} --cd "$HOME" skills sync --global >/dev/null ||
              echo "mise skill: skipped; '${miseCfg.bin} skills sync --global' failed" >&2
          ''
        );
      };
  };
}
