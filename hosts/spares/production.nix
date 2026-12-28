{ config, pkgs, ... }:
let
  databases =
    {
      nuc-home = [ "hass" ];
      nuc-compute = [
        "agentsview"
        "dagster"
      ];
    }
    .${config.networking.hostName};
in
{
  time.timeZone = "America/Chicago";
  services.tailscale.enable = true;
  services.postgresql = {
    enable = true;
    package = pkgs.postgresql_16;
    ensureDatabases = databases;
    ensureUsers = map (name: {
      inherit name;
      ensureDBOwnership = true;
    }) databases;
  };
}
