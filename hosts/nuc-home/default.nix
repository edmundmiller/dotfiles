{
  pkgs,
  lib,
  config,
  productionPackages,
  ...
}:
let
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  verify = pkgs.writeShellScript "ha-verify" ''
    export PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.diffutils
        pkgs.inetutils
        pkgs.jq
        pkgs.systemd
        pkgs.util-linux
      ]
    }
    ${builtins.readFile ./ha-verify.sh}
  '';
  release = pkgs.writeShellScript "ha-release" ''
    export PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.jq
        pkgs.nodejs
        pkgs.systemd
        pkgs.util-linux
      ]
    }
    verifier=${verify}
    ${builtins.readFile ./ha-release.sh}
  '';
  installSystem = pkgs.writeShellScript "nuc-home-install" ''
    export AUDIOBOOK_REPAIR=${./repair-audiobookshelf.py}
    export PATH=${
      lib.makeBinPath [
        config.nix.package
        pkgs.coreutils
        pkgs.curl
        pkgs.diffutils
        pkgs.openssh
        pkgs.systemd
        pkgs.zstd
      ]
    }:/run/current-system/sw/bin
    exec ${pkgs.python3}/bin/python3 -I ${../spares/install-system.py} ${verify} "$@"
  '';
  haCommand = pkgs.writeShellScript "ha-command" ''
    case "$1:''${SSH_ORIGINAL_COMMAND:-}" in
      custody:ha-verify|release:ha-verify|rollback:ha-verify|system:ha-verify|revert:ha-verify) exec /run/wrappers/bin/sudo -n ${verify} </dev/null ;;
      system:system-base|revert:system-base|system:system-install|revert:system-install|system:repair-audiobookshelf)
        exec /run/wrappers/bin/sudo -n ${pkgs.util-linux}/bin/flock -n /run/lock/nixos-deploy.lock ${pkgs.coreutils}/bin/timeout 1200 ${installSystem} "$1" "$2" "$SSH_ORIGINAL_COMMAND" ;;
      release:ha-release|rollback:ha-rollback) exec /run/wrappers/bin/sudo -n ${pkgs.util-linux}/bin/flock -n /run/lock/nixos-deploy.lock ${release} "$SSH_ORIGINAL_COMMAND" ;;
      *) exit 64 ;;
    esac
  '';
  haKeys = pkgs.writeShellScript "ha-actions-key" ''
    export PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.jq
        pkgs.tailscale
      ]
    }
    command=${haCommand}
    ${builtins.readFile ./ha-actions-key.sh}
  '';
in
{
  # sshd rejects a command beneath the group-writable Nix store, even through a symlink.
  environment.etc."ssh/ha-actions-key" = {
    source = haKeys;
    mode = "0555";
  };
  services.openssh.authorizedKeysCommand = "/etc/ssh/ha-actions-key %u %t %k %C";
  services.openssh.authorizedKeysCommandUser = "nobody";
  imports = [
    # D-Bus scans system.path, which includes the revision-bearing nixos-version
    # CLI. Use generation 22's revision only for this scan. All packages still
    # come from the current configuration, so real policy changes trigger reloads.
    (
      { extendModules, ... }:
      let
        scan = extendModules {
          modules = [
            { system.configurationRevision = lib.mkForce "9057f00b5140435a40675d5b2ac3b78095935d9f"; }
          ];
        };
      in
      {
        options.services.dbus.packages = lib.mkOption {
          apply = map (p: if toString p == toString config.system.path then scan.config.system.path else p);
        };
      }
    )
    ./lab-handoff.nix
    ./household.nix
    ./household-apps.nix
    ./app-stacks.nix
    ./media.nix
    ./monitoring.nix
    ./user-household.nix
    (import ../../modules/services/ios-install {
      inherit lib pkgs;
      isDarwin = false;
      config = {
        modules.services.ios-install.enable = true;
        user.name = "emiller";
        networking.hostName = "nuc-home";
        services.tailscale.package = pkgs.tailscale;
      };
    }).config
    ../nuc/ups.nix
    {
      age.secrets =
        lib.genAttrs
          [
            "gatus-email-worker"
            "gatus-email-ingest"
            "gatus-notion-api"
            "gatus-notion-ingest"
            "healthchecks-api-key-readonly"
            "homepage-env"
            "qb-tailscale-auth"
            "qb-webui"
          ]
          (name: {
            file = ./secrets + "/${name}.age";
          });
    }
  ];
  nixpkgs.overlays = [ (_: _: { inherit (productionPackages) unstable; }) ];
  boot.kernel.sysctl."net.ipv4.ip_forward" = 1;
  services.tailscale.extraSetFlags = [ "--advertise-routes=192.168.1.0/24" ];
  networking.hosts.${lan.unas.lan} = [ "unas.home" ];
  fileSystems =
    lib.genAttrs [ "/data/media/video/movies" "/data/media/video/shows" "/data/media/downloads" ]
      (mount: {
        device = "unas.home:${mount}";
        fsType = "nfs4";
        options = [
          "nfsvers=4.2"
          "hard"
          "_netdev"
          "nofail"
          "x-systemd.mount-timeout=30s"
        ];
      });
  age.secrets.hass-secrets = {
    file = ./secrets/hass-secrets.age;
    owner = "hass";
    group = "hass";
    mode = "0400";
  };
  age.secrets.nut-monitor-password.file = ./secrets/nut-monitor-password.age;
  systemd.services = lib.genAttrs [ "upsdrv" "upsd" "upsmon" ] (_: {
    unitConfig.ConditionPathExists = "/var/lib/nuc-cutover/home-live";
  });
  disko.devices.disk.system.device = "/dev/disk/by-id/ata-SATA_SSD_21101925600099";
  disko.devices.disk.production = {
    type = "disk";
    device = "/dev/disk/by-id/nvme-PCIe_SSD_22012510000266_1";
    destroy = false;
    content = {
      type = "btrfs";
      extraArgs = [
        "-L"
        "nuc-production"
      ];
      mountpoint = "/srv/production";
      mountOptions = [
        "compress=zstd:1"
        "noatime"
      ];
    };
  };
  boot.initrd.availableKernelModules = [ "rtsx_pci_sdmmc" ];
  boot.kernelModules = [ "kvm-intel" ];
  hardware.cpu.intel.updateMicrocode = true;

  services.fstrim.enable = true;
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [
      "/"
      "/srv/production"
    ];
  };
  environment.systemPackages = [ pkgs.smartmontools ];
}
