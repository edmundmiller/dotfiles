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
  cfg = config.modules.shell.mise;
  inherit (config.dotfiles) configDir;
in
{
  options.modules.shell.mise = {
    enable = mkBoolOpt false;
    # nixpkgs' mise can trail a project's `min_version`, and the Nix toolchain
    # cannot link mise >= 2026.11 on macOS, so a Darwin host can take
    # Homebrew's mise instead.
    homebrew = mkBoolOpt false;
    # Absolute path for callers whose PATH lacks mise, such as agent shells.
    bin = mkOption {
      type = types.str;
      readOnly = true;
      default = if cfg.homebrew then "${config.homebrew.prefix}/bin/mise" else getExe pkgs.mise;
    };
    # Replace ~/.config/mise/config.toml with an empty, read-only file. A tool
    # set there (`mise use -g`) applies in every directory, and a project with
    # `locked = true` then warns on each command that its lockfile lacks it.
    # Host-wide tools belong in Nix or Homebrew.
    ownGlobalConfig = mkBoolOpt false;
  };

  config = mkIf cfg.enable (mkMerge [
    {
      user.packages = optional (!cfg.homebrew) pkgs.mise ++ [ pkgs.nushell ];

      modules.shell.zsh = {
        rcInit = ''
          eval "$(mise activate zsh)"
          _cache mise completion zsh; compdef _mise mise
        '';
        rcFiles = [ "${configDir}/mise/aliases.zsh" ];
      };

      home.configFile = {
        "mise" = {
          source = "${configDir}/mise";
          recursive = true;
        };
      }
      # Shims load the cwd's mise.toml first, so an untrusted checkout breaks every
      # shimmed tool. Older mise rejects the setting as unknown; Homebrew's mise is
      # already newer.
      // optionalAttrs (cfg.homebrew || versionAtLeast pkgs.mise.version "2026.11.2") {
        "mise/conf.d/settings.toml".text = ''
          [settings]
          activate_shims = false
        '';
      }
      // optionalAttrs cfg.ownGlobalConfig {
        "mise/config.toml" = {
          force = true;
          text = ''
            # Managed by Nix (modules/shell/mise); `mise use -g` cannot write here.
            # Install host-wide tools with Nix or Homebrew, project tools in mise.toml.
          '';
        };
      };
    }
    (optionalAttrs isDarwin (mkIf cfg.homebrew { homebrew.brews = [ "mise" ]; }))
  ]);
}
