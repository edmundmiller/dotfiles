{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  root = "/var/lib/ios-install";
  publisher = pkgs.writeShellApplication {
    name = "ios-publish";
    runtimeInputs = [ pkgs.openssl ];
    text = ''
      cd ${root}
      export IOS_INSTALL_HOST=${lib.escapeShellArg config.networking.hostName}
      exec ${pkgs.python3.interpreter} ${./publish.py} "$@"
    '';
  };
in
{
  options.modules.services.ios-install = {
    enable = lib.mkEnableOption "private iPhone build downloads";
  };

  config = lib.mkIf config.modules.services.ios-install.enable (
    lib.optionalAttrs (!isDarwin) {
      environment.systemPackages = [ publisher ];
      users.groups.ios-install = { };
      systemd.tmpfiles.rules = [ "d ${root} 2750 ${config.user.name} ios-install -" ];

      systemd.services.ios-install-index.serviceConfig = {
        Type = "oneshot";
        User = config.user.name;
        ExecStart = "${lib.getExe publisher} --refresh";
      };
      systemd.services.ios-install = {
        wantedBy = [ "multi-user.target" ];
        requires = [ "ios-install-index.service" ];
        after = [ "ios-install-index.service" ];
        serviceConfig = {
          DynamicUser = true;
          User = "ios-reader";
          Group = "ios-install";
          WorkingDirectory = root;
          Environment = "XDG_CONFIG_HOME=%t/ios-install";
          RuntimeDirectory = "ios-install";
          ExecStart = "${lib.getExe pkgs.caddy} run --adapter caddyfile --config ${./Caddyfile}";
          ExecStartPost = "${lib.getExe pkgs.curl} -fsS --retry 5 --retry-connrefused --retry-delay 1 --max-time 3 -o /dev/null http://127.0.0.1:8791/";
          Restart = "on-failure";
          ProtectHome = true;
        };
      };

      # Port 443 is Audiobookshelf's public Funnel. Keep IPAs on a separate
      # tailnet-only listener that disappears with the unit.
      systemd.services.ios-install-https = {
        wantedBy = [ "multi-user.target" ];
        after = [
          "tailscaled.service"
          "ios-install.service"
        ];
        wants = [
          "tailscaled.service"
          "ios-install.service"
        ];
        unitConfig.StartLimitIntervalSec = 0;
        serviceConfig = {
          ExecStart = "${lib.getExe config.services.tailscale.package} serve --https=8843 http://127.0.0.1:8791";
          Restart = "always";
          RestartSec = "5s";
        };
      };
    }
  );
}
