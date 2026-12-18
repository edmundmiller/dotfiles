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
      exec ${pkgs.python3.interpreter} ${./publish.py} "$@"
    '';
  };
in
{
  options.modules.services.ios-install = {
    enable = lib.mkEnableOption "private iPhone build downloads";
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "iPhone installs";
      group = "Infrastructure";
      url = "http://127.0.0.1:8791/";
      conditions = [ "[STATUS] == 200" ];
    };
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
          Restart = "on-failure";
          ProtectHome = true;
        };
      };

      # A foreground node listener disappears with the unit. Named VIPs and
      # the qBittorrent TCP forward remain under their own owners.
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
          ExecStart = "${lib.getExe config.services.tailscale.package} serve --https=443 http://127.0.0.1:8791";
          Restart = "always";
          RestartSec = "5s";
        };
      };
    }
  );
}
