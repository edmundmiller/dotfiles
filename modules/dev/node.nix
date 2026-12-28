# modules/dev/node.nix --- https://nodejs.org/en/
#
# JS is one of those "when it's good, it's alright, when it's bad, it's a
# disaster" languages.
{
  config,
  lib,
  pkgs,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.dev.node;
  node = pkgs.node-lts; # Node 24 LTS; newer than nixos-unstable while Node 25+ still has EPIPE issues.
in
{
  options.modules.dev.node = {
    enable = mkBoolOpt false;
    enableGlobally = mkBoolOpt false;
    useFnm = mkBoolOpt false; # Use fnm (Fast Node Manager) for Node version management
    bunGlobalPackages = mkOpt (types.listOf types.str) [ ]; # Packages to install via bun install -g
  };

  config = mkIf cfg.enable (mkMerge [
    # fnm (Fast Node Manager), lazily initialised by config/fnm/lazy.zsh.
    (mkIf cfg.useFnm {
      # Nix's node before homebrew so #!/usr/bin/env node gets LTS, not homebrew's bleeding edge.
      # fnm overrides it per session once lazy-loaded; a project's mise pin beats both.
      env.PATH = mkBefore [ "${node}/bin" ];

      modules.shell.zsh.rcFiles = [ "${config.dotfiles.configDir}/fnm/lazy.zsh" ];
    })

    (mkIf (cfg.bunGlobalPackages != [ ]) {
      system.activationScripts.extraActivation.text =
        let
          packages = escapeShellArgs cfg.bunGlobalPackages;
          bunInstall = "${config.user.home}/.bun";
          bunBin = "${config.user.home}/.bun/bin";
        in
        ''
          echo "Ensuring bun global packages:" ${packages} >&2
          sudo -u ${escapeShellArg config.user.name} HOME=${escapeShellArg config.user.home} BUN_INSTALL=${escapeShellArg bunInstall} PATH=${escapeShellArg bunBin}:$PATH ${pkgs.bun}/bin/bun ${../../config/bun/ensure-globals.js} ${packages}
        '';
    })

    (mkIf cfg.enableGlobally {
      user.packages =
        with pkgs;
        [
          bun
          yarn
          pnpm
        ]
        ++ lib.optionals (!cfg.useFnm) [ node ];

      environment.shellAliases = {
        ya = "yarn";
      };

      env.BUN_INSTALL = "$HOME/.bun";
      env.PATH = mkAfter [
        "$HOME/.bun/bin" # bun global packages
      ];
    })

    {
      # nvm rejects npm prefix overrides from both the environment and npmrc.
      env.NPM_CONFIG_USERCONFIG = "$XDG_CONFIG_HOME/npm/config";
      env.NPM_CONFIG_CACHE = "$XDG_CACHE_HOME/npm";
      # npm 11 warns that `tmp` is no longer a supported config key. Let npm use
      # the platform temp dir (TMPDIR/TMP/TEMP) instead of exporting NPM_CONFIG_TMP.
      env.NODE_REPL_HISTORY = "$XDG_CACHE_HOME/node/repl_history";

      # Scrub inherited prefix overrides from long-running app processes. npm
      # rejects combining `before` and `min-release-age`; keep only the latter.
      modules.shell.zsh.envInit = ''
        unset NPM_CONFIG_PREFIX npm_config_prefix
        unset NPM_CONFIG_BEFORE npm_config_before
      '';

      # Add npm global bin to PATH
      env.PATH = [ "$XDG_CACHE_HOME/npm/bin" ];

      # Homebrew's Node trusts only its own CA bundle, which lacks GTS Root R4
      # (registry.npmjs.org); Pi Roam's plugin installs run that npm.
      home.configFile."npm/config".text = ''
        cache=$XDG_CACHE_HOME/npm
        min-release-age=1
        cafile=/etc/ssl/certs/ca-certificates.crt
      '';
    }
  ]);
}
