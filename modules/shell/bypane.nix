{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.modules.shell.bypane;
in
{
  options.modules.shell.bypane.enable = lib.my.mkBoolOpt false;

  config = lib.mkIf cfg.enable {
    "user.packages" = [ pkgs.my.bypane ];
    home.configFile."bypane/config.json".text = builtins.toJSON {
      autoDock = true;
      activityAutoDock = false;
      splitDirection = "right";
      splitRatio = 44;
    };

    # Pi uses native MCP through codemode; do not install upstream's mutable
    # setup wizard, agent hooks, or a second MCP adapter.
    modules.agents.mcp.servers.bypane.enable = lib.mkDefault config.modules.agents.pi.enable;
    home.file = lib.mkIf config.modules.agents.pi.enable {
      ".pi/agent/skills/bypane".source = "${pkgs.my.bypane}/lib/node_modules/@bypane/cli/skills/bypane";
    };
  };
}
