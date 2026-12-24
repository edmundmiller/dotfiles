{
  config,
  lib,
  pkgs,
  ...
}:
{
  # MITNC-1.0 means MIT + NO CLAUDE, not a non-commercial restriction.
  # Registration needs Apple hardware for Secure Enclave signing roughly every 90 days.
  options.modules.shell.imsg.enable = lib.mkEnableOption "ehmo's Rust iMessage CLI";

  config = lib.mkIf config.modules.shell.imsg.enable {
    "user.packages" = [ pkgs.my.imsg ];
  };
}
