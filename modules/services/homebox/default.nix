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
  cfg = config.modules.services.homebox;
  homeboxPackage = pkgs.homebox.overrideAttrs (
    old:
    let
      version = "0.26.2";
      src = pkgs.fetchFromGitHub {
        owner = "sysadminsmedia";
        repo = "homebox";
        tag = "v${version}";
        hash = "sha256-JUhRpUWbydy28Xw7j6oCKJLBmaOxcruWAdkqm+hvouY=";
      };
    in
    {
      inherit version src;
      vendorHash = "sha256-peQaPSbxGn8MnbZPqCi5ptW+dMh9l4W1hB6HqBLTqh4=";
      pnpmDeps = pkgs.fetchPnpmDeps {
        inherit (old) pname;
        inherit version;
        src = "${src}/frontend";
        pnpm = pkgs.pnpm_10;
        fetcherVersion = 3;
        hash = "sha256-oHS2uMWyuqpiK7yWznmZ2mgxPJpWsyOZL2wz6zBu0cc=";
      };
      ldflags = [
        "-s"
        "-w"
        "-extldflags=-static"
        "-X main.version=v${version}"
        "-X main.commit=v${version}"
      ];
    }
  );
in
{
  options.modules.services.homebox = {
    enable = mkBoolOpt false;
    allowRegistration = mkBoolOpt false;
    environmentFile = mkOpt (types.nullOr types.path) null;

    tailscaleService = {
      enable = mkBoolOpt false;
      serviceName = mkOpt types.str "homebox";
    };
  }
  // lib.my.mkRegistry {
    gatus = {
      name = "Homebox";
      order = 120;
      group = "Home";
      url = "https://homebox.cinnamon-rooster.ts.net/";
      conditions = [ "[STATUS] < 500" ];
    };
    homepage = {
      group = "Home";
      name = "Homebox";
      order = 70;
      description = "Household inventory pilot";
      icon = "mdi-package-variant-closed";
      href = "https://homebox.cinnamon-rooster.ts.net/";
      widget = {
        type = "homebox";
        url = "http://127.0.0.1:7745";
        username = "{{HOMEPAGE_VAR_HOMEBOX_USERNAME}}";
        password = "{{HOMEPAGE_VAR_HOMEBOX_PASSWORD}}";
        fields = [
          "items"
          "locations"
          "totalValue"
        ];
      };
    };
  };

  config = mkIf cfg.enable (
    optionalAttrs (!isDarwin) {
      assertions = [
        {
          assertion = cfg.environmentFile != null;
          message = "modules.services.homebox.environmentFile must provide HBOX_AUTH_API_KEY_PEPPER";
        }
      ];

      services.homebox = {
        enable = true;
        package = homeboxPackage;
        settings = {
          HBOX_WEB_HOST = "127.0.0.1";
          HBOX_WEB_PORT = "7745";
          HBOX_OPTIONS_ALLOW_REGISTRATION = boolToString cfg.allowRegistration;
          HBOX_OPTIONS_TRUST_PROXY = "true";
          HBOX_OPTIONS_HOSTNAME = "https://homebox.cinnamon-rooster.ts.net";
          HBOX_OPTIONS_ALLOW_ANALYTICS = "false";
        };
      };

      age.secrets.homebox-env = {
        owner = "homebox";
        group = "homebox";
      };

      systemd.services.homebox.serviceConfig.EnvironmentFile = cfg.environmentFile;

      services.tailscale.serve = mkIf cfg.tailscaleService.enable {
        enable = true;
        services.${cfg.tailscaleService.serviceName}.endpoints."tcp:443" = "http://127.0.0.1:7745";
      };
    }
  );
}
