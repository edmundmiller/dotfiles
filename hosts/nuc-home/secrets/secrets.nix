let
  owner = builtins.head (import ../../nuc/secrets/secrets.nix)."hass-secrets.age".publicKeys;
  home = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIImdBQnJJfXjIeHWtR6g/iZL4X2ndSx61uOYVrIWfPcl";
in
{
  "ha-service-token.age".publicKeys = [
    owner
    home
  ];
  "homebox-env.age".publicKeys = [
    owner
    home
  ];
  "lubelogger-env.age".publicKeys = [
    owner
    home
  ];
  "speedtest-tracker-env.age".publicKeys = [
    owner
    home
  ];
  "nuc-r2-env.age".publicKeys = [
    owner
    home
  ];
  "hass-secrets.age".publicKeys = [
    owner
    home
  ];
  "nut-monitor-password.age".publicKeys = [
    owner
    home
  ];
}
