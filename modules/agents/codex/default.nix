{
  config,
  lib,
  pkgs,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.agents.codex;
  inherit (config.dotfiles) configDir;

  agentCore = builtins.readFile "${configDir}/agents/core.md";
  miseCfg = attrByPath [ "modules" "shell" "mise" ] { enable = false; } config;
  codexVaultRestoreGuard = pkgs.writeTextFile {
    name = "codex-vault-restore-guard";
    destination = "/bin/codex-vault-restore-guard";
    executable = true;
    text = "#!${pkgs.python3}/bin/python3\n${builtins.readFile "${configDir}/codex/hooks/vault_restore_guard.py"}";
  };
  mcpCfg = config.modules.agents.mcp;
  # Hosted GitHub MCP reads GITHUB_PAT; resolve it per launch, not per shell.
  codexPackage =
    if mcpCfg.enable && mcpCfg.agents.codex && (mcpCfg.servers.github.enable or false) then
      pkgs.symlinkJoin {
        name = "codex-with-github-pat";
        paths = [ pkgs.llm-agents.codex ];
        nativeBuildInputs = [ pkgs.makeWrapper ];
        postBuild = ''
          wrapProgram "$out/bin/codex" --run ${
            escapeShellArg (import ../_github-pat.nix { inherit lib pkgs; })
          }
        '';
        inherit (pkgs.llm-agents.codex) meta;
      }
    else
      pkgs.llm-agents.codex;
  codexHomeAssistantLauncher = pkgs.writeShellScriptBin "codex-ha" ''
    CODEX_HOME_ASSISTANT_SECRET_REFERENCE=${escapeShellArg cfg.homeAssistantMcp.secretReference}
    OP_BIN=${escapeShellArg (lib.getExe pkgs._1password-cli)}
    CODEX_BIN=${escapeShellArg (lib.getExe pkgs.llm-agents.codex)}
    ${builtins.readFile "${configDir}/codex/codex-ha.sh"}
  '';
in
{
  options.modules.agents.codex = {
    enable = mkBoolOpt false;
    homeAssistantMcp.enable = mkBoolOpt false // {
      description = "Install the codex-ha credential launcher; select the server separately in modules.agents.mcp.";
    };
    homeAssistantMcp.secretReference = mkOption {
      type = types.str;
      default = "";
      description = "1Password reference exposed to token-backed Codex sessions by codex-ha.";
    };
  };

  config = mkIf cfg.enable {
    assertions = [
      {
        assertion = !cfg.homeAssistantMcp.enable || cfg.homeAssistantMcp.secretReference != "";
        message = "modules.agents.codex.homeAssistantMcp.secretReference is required when Home Assistant MCP is enabled";
      }
    ];

    user.packages = [
      (lib.hiPrio codexPackage)
      codexVaultRestoreGuard
    ]
    ++ optionals cfg.homeAssistantMcp.enable [ codexHomeAssistantLauncher ];

    # Codex has no file to source before a command, but runs each one as
    # `zsh -lc`, so zsh's startup files stand in for Claude's $CLAUDE_ENV_FILE
    # (https://mise.jdx.dev/agents.html). CODEX_THREAD_ID marks those shells.
    modules.shell.zsh.envPostInit = mkIf miseCfg.enable ''
      if [[ -n ''${CODEX_THREAD_ID-} && ! -o interactive ]]; then
        eval "$(${escapeShellArg miseCfg.bin} hook-env -s zsh)"
      fi
    '';

    home.file = {
      # Keep startup context bounded; task procedures load through skills and routers.
      ".codex/AGENTS.md".text = agentCore;
    };

    home-manager.users.${config.user.name} =
      { lib, ... }:
      {
        home.activation.codex-config-bootstrap = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
          codex_dir="$HOME/.codex"
          rules_dir="$codex_dir/rules"
          rules_template_dir="${configDir}/codex/rules"
          target="$codex_dir/config.toml"
          template="${configDir}/codex/config.toml"

          ${pkgs.coreutils}/bin/mkdir -p "$codex_dir"

          # Bootstrap sandbox allow-rules as local writable files so Codex can
          # amend them in place (e.g. execpolicy updates).
          ${pkgs.coreutils}/bin/mkdir -p "$rules_dir"
          for src in "$rules_template_dir"/*; do
            [ -e "$src" ] || continue

            name="$(${pkgs.coreutils}/bin/basename "$src")"
            dest="$rules_dir/$name"

            # Preserve any existing local edits; only replace old HM symlinks
            # and bootstrap files that are still missing.
            if [ -L "$dest" ]; then
              ${pkgs.coreutils}/bin/rm -f "$dest"
            fi

            if [ ! -e "$dest" ]; then
              ${pkgs.coreutils}/bin/cp "$src" "$dest"
            fi

            ${pkgs.coreutils}/bin/chmod u+w "$dest" 2>/dev/null || true
          done

          # Codex mutates config.toml (plugins, approvals, model switching).
          # Keep a writable local file and only bootstrap from template when needed.
          if [ -L "$target" ]; then
            tmp="$(${pkgs.coreutils}/bin/mktemp)"
            ${pkgs.coreutils}/bin/cp "$target" "$tmp" 2>/dev/null || ${pkgs.coreutils}/bin/cp "$template" "$tmp"
            ${pkgs.coreutils}/bin/rm -f "$target"
            ${pkgs.coreutils}/bin/mv "$tmp" "$target"
          elif [ ! -e "$target" ]; then
            ${pkgs.coreutils}/bin/cp "$template" "$target"
          fi

          ${pkgs.coreutils}/bin/chmod u+w "$target" 2>/dev/null || true
          ${pkgs.python3}/bin/python3 ${./retire-worker-lanes.py} "$target"
        '';

        home.activation.codex-vault-restore-guard-install =
          lib.hm.dag.entryAfter [ "codex-config-bootstrap" ]
            ''
              ${codexVaultRestoreGuard}/bin/codex-vault-restore-guard --install "$HOME/.codex/hooks.json"
            '';
      };
  };
}
