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
  cfg = config.modules.services.tailscale;
in
{
  options.modules.services.tailscale = {
    enable = mkBoolOpt false;
  };

  config = mkIf cfg.enable (mkMerge [
    {
      environment.shellAliases = {
        # Note: 'ts' conflicts with 'task sync' alias in modules/shell/zsh/default.nix
        tsc = "tailscale";
        tsu = "tailscale up";
        tsd = "tailscale down";
        tss = "tailscale status";
      };
    }

    (optionalAttrs (!isDarwin) {
      services.tailscale.enable = true;
      services.tailscale.openFirewall = true;
      # Allow user to run `tailscale serve` without sudo for locally managed services
      services.tailscale.extraSetFlags = [ "--operator=${config.user.name}" ];

      # One writer owns all named services. Retry if tailscaled is not ready yet;
      # registering routes does not require the application backends to be up.
      systemd.services.tailscale-serve = mkIf config.services.tailscale.serve.enable {
        unitConfig.StartLimitIntervalSec = 0;
        serviceConfig = {
          Restart = "on-failure";
          RestartSec = "2s";
          # Withdraw named services without resetting node-level forwarding.
          ExecStop = "${lib.getExe config.services.tailscale.package} serve set-config --all ${
            pkgs.writeText "tailscale-serve-empty.json" (
              builtins.toJSON {
                version = "0.0.1";
                services = { };
              }
            )
          }";
        };
      };

      # Tailscale routes MagicDNS through tailscale0; global DNS needs public resolvers.
      services.resolved.enable = true;
      systemd.services.systemd-resolved.serviceConfig.ExecStart = mkForce [
        ""
        "${pkgs.systemd-resolved-mdns}/lib/systemd/systemd-resolved"
      ];
      networking.nameservers = [
        "8.8.8.8"
        "1.1.1.1"
      ];
    })

    # The standalone GUI app owns the macOS tunnel. Rex provides remote
    # terminals independently; do not run Nix tailscaled alongside the app.
    (optionalAttrs isDarwin {
      homebrew.casks = [ "tailscale-app" ];
      environment.etc = {
        "resolver/cinnamon-rooster.ts.net".text = ''
          nameserver 100.100.100.100
          search_order 1
          timeout 2
        '';
      };
    })
  ]);
}
