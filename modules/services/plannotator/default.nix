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
  cfg = config.modules.services.plannotator;
  agentCfg = config.modules.agents.plannotator;
  dataDir = "${config.user.home}/.plannotator";
  environment = {
    HOME = config.user.home;
    PLANNOTATOR_INBOX_TOOL = "1";
    PLANNOTATOR_INBOX_TAILSCALE = if cfg.tailscale.enable then "1" else "0";
    PLANNOTATOR_INBOX_CONNECT = "0";
    PLANNOTATOR_INBOX_NOTES = "0";
    PLANNOTATOR_AUTO_UPDATE = if agentCfg.package == null then "1" else "0";
  };
  prepareConfig = optionalString (cfg.allowedLogins != [ ]) ''
    install -d -m 0700 ${escapeShellArg dataDir}
    cd ${escapeShellArg dataDir}
    temporary="$(mktemp config.json.XXXXXX)"
    trap 'rm -f "$temporary"' EXIT
    source=/dev/null
    if [ -f config.json ]; then source=config.json; fi
    ${pkgs.jq}/bin/jq -s --argjson logins ${escapeShellArg (builtins.toJSON cfg.allowedLogins)} '
      (if length == 0 then {} else .[0] end)
      | if type != "object" then error("Plannotator config must be an object") else . end
      | .inboxTailscaleAllow = $logins
    ' "$source" > "$temporary"
    chmod 0600 "$temporary"
    mv "$temporary" config.json
  '';
  darwinStart = pkgs.writeShellScript "plannotator-inbox-start" ''
    set -eu
    ${prepareConfig}
    exec ${escapeShellArg agentCfg.command} inbox --no-open
  '';
in
{
  options.modules.services.plannotator = {
    enable = mkBoolOpt false;
    tailscale.enable = mkBoolOpt (!isDarwin) // {
      description = "Publish the Inbox on the tailnet. Keep disabled on Seqeratop.";
    };
    allowedLogins = mkOpt (types.listOf types.str) [ ];
  }
  // mkRegistry {
    homepage =
      if cfg.tailscale.enable then
        {
          name = "Plannotator Inbox";
          group = "Home";
          order = 45;
          description = "Agent questions and reviews";
          icon = "mdi-inbox-outline";
          href = "https://${config.networking.hostName}.cinnamon-rooster.ts.net:46033/";
        }
      else
        null;
  };

  config = mkMerge [
    (mkIf cfg.enable {
      assertions = [
        {
          assertion = agentCfg.enable;
          message = "The Plannotator Inbox service requires modules.agents.plannotator.enable.";
        }
        {
          assertion = !cfg.tailscale.enable || cfg.allowedLogins != [ ];
          message = "The Plannotator Inbox requires explicit Tailscale logins when publishing.";
        }
      ];
    })

    (optionalAttrs isDarwin (
      mkIf cfg.enable {
        launchd.user.agents.plannotator-inbox.serviceConfig = {
          # Plannotator's own login-item label and markers: agents then start the
          # Inbox through this job instead of spawning unsupervised copies.
          Label = "ai.plannotator.inbox";
          ProgramArguments = [ (toString darwinStart) ];
          EnvironmentVariables = environment // {
            PATH = "/etc/profiles/per-user/${config.user.name}/bin:/run/current-system/sw/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin";
            PLANNOTATOR_DATA_DIR = dataDir;
            PLANNOTATOR_INBOX_LOGIN_ITEM = "1";
          };
          WorkingDirectory = config.user.home;
          RunAtLoad = true;
          # A copy that finds another Inbox answering exits 0; only restart real failures.
          KeepAlive.SuccessfulExit = false;
          ThrottleInterval = 5;
          StandardOutPath = "${config.user.home}/Library/Logs/plannotator-inbox.log";
          StandardErrorPath = "${config.user.home}/Library/Logs/plannotator-inbox.err.log";
          Umask = 63;
        };
      }
    ))

    (optionalAttrs (!isDarwin) (
      mkIf cfg.enable {
        # The service and local agents share their home, never a remote MCP port.
        systemd.services.plannotator-inbox = {
          description = "Plannotator Inbox";
          wantedBy = [ "multi-user.target" ];
          wants = optionals cfg.tailscale.enable [ "tailscaled.service" ];
          after = [ "network-online.target" ] ++ optionals cfg.tailscale.enable [ "tailscaled.service" ];
          path = [
            pkgs.git
            "/etc/profiles/per-user/${config.user.name}"
          ]
          ++ optionals cfg.tailscale.enable [ pkgs.tailscale ];
          inherit environment;
          preStart = ''
            set -eu
            ${prepareConfig}
          '';
          serviceConfig = {
            User = config.user.name;
            WorkingDirectory = config.user.home;
            ExecStart = "${escapeShellArg agentCfg.command} inbox --no-open";
            Restart = "always";
            RestartSec = "5s";
            UMask = "0077";
          };
        };
      }
    ))
  ];
}
