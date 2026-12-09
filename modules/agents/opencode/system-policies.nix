# Machine-wide OpenCode config (system directory). Its policies outrank user and
# project config and "Allow always" approvals. Holds the Seqera Terraform freeze.
# Kept apart from default.nix, which owns the writable per-user bootstrap.
{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  inherit (lib) mkAfter mkIf;
  cfg = config.modules.agents.opencode;
  systemConfig = pkgs.writeText "opencode-system.jsonc" (
    builtins.readFile "${config.dotfiles.configDir}/opencode/system.jsonc"
  );
in
{
  config = mkIf cfg.enable (
    if isDarwin then
      {
        # nix-darwin only runs fixed activation phases; append to postActivation.
        system.activationScripts.postActivation.text = mkAfter ''
          echo "installing OpenCode system policies..." >&2
          ${pkgs.coreutils}/bin/install -D -o root -g wheel -m 0644 \
            ${systemConfig} "/Library/Application Support/opencode/opencode.jsonc"
        '';
      }
    else
      {
        environment.etc."opencode/opencode.jsonc".source = systemConfig;
      }
  );
}
