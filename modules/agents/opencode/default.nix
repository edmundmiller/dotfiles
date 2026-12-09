{
  config,
  lib,
  pkgs,
  ...
}:
let
  inherit (lib) mkIf;
  inherit (lib.my) mkBoolOpt;
  cfg = config.modules.agents.opencode;
  ghosttyCfg = config.modules.desktop.term.ghostty;
  inherit (config.dotfiles) configDir;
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
      pkgs.llm-agents.opencode
    ];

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
