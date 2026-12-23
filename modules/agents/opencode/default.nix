{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  inherit (lib) mkIf;
  inherit (lib.my) mkBoolOpt;
  cfg = config.modules.agents.opencode;
  ghosttyCfg = config.modules.desktop.term.ghostty;
  inherit (config.dotfiles) configDir;
  betteruiPlugin = pkgs.fetchzip {
    url = "https://github.com/anak1n-twelf/rune-betterui/releases/download/v0.7.3/betterui-0.7.3.zip";
    hash = "sha256-wCDK5+6y13w9OWaGEFeU1gk8FegELdZBYw6XSnLrbhI=";
  };
  mcpCfg = config.modules.agents.mcp;
  # Hosted GitHub MCP reads GITHUB_PAT; resolve it per launch, not per shell.
  opencodePackage =
    if mcpCfg.enable && mcpCfg.agents.opencode && (mcpCfg.servers.github.enable or false) then
      pkgs.symlinkJoin {
        name = "opencode-with-github-pat";
        paths = [ pkgs.llm-agents.opencode ];
        nativeBuildInputs = [ pkgs.makeWrapper ];
        postBuild = ''
          wrapProgram "$out/bin/opencode" --run ${
            lib.escapeShellArg (import ../_github-pat.nix { inherit lib pkgs; })
          }
        '';
        inherit (pkgs.llm-agents.opencode) meta;
      }
    else
      pkgs.llm-agents.opencode;
in
{
  options.modules.agents.opencode = {
    enable = mkBoolOpt false;
  };

  config = mkIf cfg.enable {
    # When Ghostty is enabled, add OpenCode-specific keybindings
    modules.desktop.term.ghostty.keybindingFiles = mkIf ghosttyCfg.enable [
      "${configDir}/ghostty/opencode-keybindings.conf"
    ];
    user.packages = [
      opencodePackage
    ];

    # Keep the desktop bundle read-only in Nix Apps so Renovate owns updates.
    environment.systemPackages = lib.optional (
      isDarwin && pkgs.stdenv.hostPlatform.isAarch64
    ) pkgs.my.opencode-dev;

    home-manager.users.${config.user.name} =
      { config, lib, ... }:
      let
        opencodeConfigDir = "${config.home.homeDirectory}/.config/opencode";
      in
      {
        xdg.configFile = {
          "opencode/AGENTS.md".text = builtins.readFile "${configDir}/agents/core.md";

          "opencode/command" = {
            source = "${configDir}/opencode/command";
            recursive = true;
          };
        };

        # OpenCode Dev still reads desktop plugins from Rune's data directory.
        # The app asks once before running it, and again whenever its files change.
        home.file = lib.optionalAttrs isDarwin {
          "Library/Application Support/rune-opencode/plugins/betterui" = {
            source = betteruiPlugin;
            # Keep one directory link: the plugin reader rejects file links outside its root.
            force = true;
          };
          "Library/Application Support/rune-opencode/plugins/pr-status" = {
            source = "${configDir}/opencode/rune-plugins/pr-status";
            recursive = true;
            # A hand-installed copy may already be there; replace it instead of failing.
            force = true;
          };
        };

        # The shared skill activation replaces this directory, so install the
        # desktop-only skill afterwards without exposing it to other agents.
        home.activation.opencode-betterui-skill = mkIf isDarwin (
          lib.hm.dag.entryAfter [ "dotfiles-agent-skills" ] ''
            ${pkgs.coreutils}/bin/install -D -m 0644 \
              ${betteruiPlugin}/skill/betterui/SKILL.md \
              ${lib.escapeShellArg "${opencodeConfigDir}/skills/betterui/SKILL.md"}
          ''
        );

        # Seed writable files once; OpenCode and the TUI settings dialog own them afterwards.
        home.activation.opencode-config-bootstrap = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
          for name in opencode.jsonc cli.json; do
            target="${opencodeConfigDir}/$name"
            if [ ! -e "$target" ]; then
              ${pkgs.coreutils}/bin/install -D -m 0600 "${configDir}/opencode/$name" "$target"
            fi
          done
        '';
      };
  };
}
