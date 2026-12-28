let
  owner = builtins.head (import ../../nuc/secrets/secrets.nix)."hass-secrets.age".publicKeys;
  home = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIImdBQnJJfXjIeHWtR6g/iZL4X2ndSx61uOYVrIWfPcl";
in
{
  "hass-secrets.age".publicKeys = [
    owner
    home
  ];
  "nut-monitor-password.age".publicKeys = [
    owner
    home
  ];
}
