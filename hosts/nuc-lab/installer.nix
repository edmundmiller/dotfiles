{
  config,
  lib,
  pkgs,
  ...
}:
let
  install = pkgs.writeShellScript "nuc-lab-install" ''
    export PATH=${
      lib.makeBinPath [
        config.nix.package
        pkgs.btrfs-progs
        pkgs.coreutils
        pkgs.curl
        pkgs.openssh
        pkgs.systemd
        pkgs.util-linux
        pkgs.zstd
      ]
    }:/run/current-system/sw/bin
    exec ${pkgs.python3}/bin/python3 -I ${../spares/install-system.py} nuc-lab "$@"
  '';
  command = pkgs.writeShellScript "nuc-lab-command" ''
    case "''${SSH_ORIGINAL_COMMAND:-}" in
      system-base|system-install|system-verify)
        exec /run/wrappers/bin/sudo -n ${pkgs.util-linux}/bin/flock -n /run/lock/nixos-deploy.lock ${pkgs.coreutils}/bin/timeout 1200 ${install} "$1" "$2" "$SSH_ORIGINAL_COMMAND" ;;
      *) exit 64 ;;
    esac
  '';
  recovery = pkgs.writeShellScript "open-wearables-review" ''
    case "''${SSH_ORIGINAL_COMMAND:-}" in
      summary) set -- ;;
      diagnostics) set -- --diagnose ;;
      *) exit 64 ;;
    esac
    exec /run/wrappers/bin/sudo -n ${pkgs.coreutils}/bin/env -i HOME=/root \
      PATH=${
        lib.makeBinPath [
          config.virtualisation.podman.package
          pkgs.gitMinimal
          pkgs.systemd
        ]
      }:/run/current-system/sw/bin \
      ${pkgs.python3}/bin/python3 -I ${../../scripts/open-wearables-review.py} "$@" </dev/null
  '';
  keys = pkgs.writeShellScript "nuc-lab-actions-key" ''
    export PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.jq
        pkgs.tailscale
      ]
    }
    command=${command}
    recovery=${recovery}
    ${builtins.readFile ./actions-key.sh}
  '';
in
{
  services.tailscale.enable = true;
  systemd.services.tailscaled.unitConfig.ConditionPathIsMountPoint = "/var/lib/tailscale";
  systemd.tmpfiles.rules = [ "d /persist/nuc-lab-install 0700 root root -" ];
  # sshd rejects helpers under the group-writable Nix store, including symlinks.
  environment.etc."ssh/nuc-lab-actions-key" = {
    source = keys;
    mode = "0555";
  };
  services.openssh.authorizedKeysCommand = "/etc/ssh/nuc-lab-actions-key %u %t %k %C";
  services.openssh.authorizedKeysCommandUser = "nobody";
}
