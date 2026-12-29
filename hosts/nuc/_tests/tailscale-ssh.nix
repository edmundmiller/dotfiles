{
  nixosConfig,
  homeConfig,
  pkgs,
}:
let
  cfg = nixosConfig.config;
  serveUnit = cfg.systemd.services.tailscale-serve.serviceConfig;
  targets = builtins.mapAttrs (
    _: service: service.endpoints."tcp:443"
  ) cfg.services.tailscale.serve.services;
  cards = pkgs.lib.mergeAttrsList (
    pkgs.lib.flatten (map builtins.attrValues cfg.services.homepage-dashboard.services)
  );
  serviceCards = {
    AgentsView = "agentsview";
    Audiobookshelf = "audiobookshelf";
    Gatus = "gatus";
    "Home Assistant" = "homeassistant";
    Homebox = "homebox";
    Homebridge = "homebridge";
    Jellyfin = "jellyfin";
    LubeLogger = "lubelogger";
    "Mill Docs Agents" = "mill-docs-agents";
    "Music Assistant" = "music-assistant";
    "Open Wearables" = "open-wearables";
    Prowlarr = "prowlarr";
    Radarr = "radarr";
    Sonarr = "sonarr";
    "Speedtest Tracker" = "speedtest-tracker";
  };
  flags = cfg.services.tailscale.extraSetFlags;
  count = flag: builtins.length (builtins.filter (candidate: candidate == flag) flags);
  assertions = [
    {
      test = count "--ssh" == 1;
      msg = "NUC must advertise Tailscale SSH exactly once.";
    }
    {
      test = count "--advertise-routes=192.168.1.0/24" == 1;
      msg = "NUC must preserve its LAN subnet advertisement.";
    }
    {
      test = count "--operator=emiller" == 1;
      msg = "NUC must preserve emiller as the Tailscale operator.";
    }
    {
      test =
        cfg.virtualisation.oci-containers.containers.speedtest-tracker.environment.APP_URL
        == "https://speedtest-tracker.cinnamon-rooster.ts.net";
      msg = "Speedtest Tracker must generate links for its HTTPS service hostname.";
    }
  ]
  ++ pkgs.lib.mapAttrsToList (card: name: {
    test =
      builtins.hasAttr name targets
      &&
        pkgs.lib.removeSuffix "/" (cards.${card}.href or "") == "https://${name}.cinnamon-rooster.ts.net"
        + pkgs.lib.optionalString (name == "open-wearables") "/docs";
    msg = "Homepage must link ${card} to its HTTPS service svc:${name}.";
  }) serviceCards
  ++ pkgs.lib.mapAttrsToList (
    name: _:
    let
      args = pkgs.lib.splitString " " homeConfig.systemd.services."tailscale-${name}".script;
    in
    {
      test =
        builtins.hasAttr name targets
        && builtins.elem "--service=svc:${name}" args
        && builtins.elem "--https=443" args;
      msg = "${name} must keep the same HTTPS service name on both sides of the handoff.";
    }
  ) (import ../_lib/household-apps.nix)
  ++
    map
      (
        route:
        let
          endpoints = cfg.services.tailscale.serve.services.${route.name}.endpoints;
          arr = builtins.elem route.name [
            "sonarr"
            "radarr"
            "prowlarr"
          ];
          app = cfg.services.${route.name};
        in
        {
          test =
            endpoints."tcp:443" == "http://127.0.0.1:${route.port}"
            && (
              arr
              ->
                app.settings.server.bindaddress == "127.0.0.1"
                && app.settings.auth.method == "External"
                && !app.openFirewall
            );
          msg = "${route.name} must use its private backend.";
        }
      )
      [
        {
          name = "radarr";
          port = "7878";
        }
        {
          name = "sonarr";
          port = "8989";
        }
        {
          name = "prowlarr";
          port = "9696";
        }
        {
          name = "lubelogger";
          port = "5000";
        }
        {
          name = "speedtest-tracker";
          port = "8765";
        }
      ];
  failures = builtins.filter (assertion: !assertion.test) assertions;
in
pkgs.runCommand "nuc-tailscale-ssh" { } ''
  if [ ${toString (builtins.length failures)} -ne 0 ]; then
    cat >&2 <<'EOF'
  NUC Tailscale SSH assertions failed:
  ${builtins.concatStringsSep "\n" (map (failure: "- ${failure.msg}") failures)}
  EOF
    exit 1
  fi

  ${pkgs.python3.interpreter} ${./serve-cleanup.py} ${
    pkgs.lib.escapeShellArgs (
      [
        serveUnit.ExecStop
        (builtins.toJSON targets)
      ]
      ++ serveUnit.ExecStart
    )
  }

  touch "$out"
''
