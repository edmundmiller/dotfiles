{ config, pkgs, ... }:
let
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  host = lan.${config.networking.hostName};
in
{
  imports = [ ./disko.nix ];
  system.stateVersion = "26.05";
  boot.loader.systemd-boot.enable = true;
  boot.loader.efi.canTouchEfiVariables = true;
  boot.initrd.availableKernelModules = [
    "xhci_pci"
    "ahci"
    "nvme"
    "usbhid"
    "usb_storage"
    "sd_mod"
  ];
  networking = {
    useDHCP = host.ethernet == null;
    interfaces.${host.ethernet}.ipv4.addresses = [
      {
        address = host.lan;
        prefixLength = 24;
      }
    ];
    defaultGateway = if host.ethernet == null then null else lan.gateway.lan;
    nameservers = [ lan.gateway.lan ];
  };
  services.openssh = {
    enable = true;
    settings = {
      PermitRootLogin = "no";
      PasswordAuthentication = false;
      KbdInteractiveAuthentication = false;
    };
    hostKeys = [
      {
        path = "/persist/ssh_host_ed25519_key";
        type = "ed25519";
      }
    ];
  };
  users.users.emiller = {
    isNormalUser = true;
    extraGroups = [ "wheel" ];
    openssh.authorizedKeys.keys = (import ../../config/ssh/authorized-keys.nix).ownerKeys;
  };
  security.sudo.wheelNeedsPassword = false;
  environment.systemPackages = [ pkgs.btrfs-progs ];

  # Observe the unmounted root tree, not the persistent filesystems mounted over it.
  systemd.services.root-drift = {
    description = "Report root changes without resetting the NUC";
    unitConfig.RequiresMountsFor = [ "/.snapshots" ];
    wantedBy = [ "multi-user.target" ];
    restartTriggers = [ ./disko.nix ];
    path = with pkgs; [
      btrfs-progs
      util-linux
      rsync
    ];
    serviceConfig = {
      Type = "oneshot";
      PrivateMounts = true;
      RuntimeDirectory = "root-drift";
      UMask = "0077";
      Nice = 15;
    };
    script = ''
      set -eu
      mountpoint -q /.snapshots
      root=/run/root-drift
      mount --bind / "$root"
      baseline=/.snapshots/observation-start
      if [ ! -e "$baseline" ]; then
        btrfs subvolume snapshot -r "$root" "$baseline"
      fi
      # ClickHouse merges can remove files while rsync walks the live tree.
      work=$(mktemp -d /.snapshots/drift.XXXXXXXX)
      btrfs subvolume snapshot -r "$root" "$work/current"
      trap 'btrfs subvolume delete "$work/current" && rmdir "$work"' EXIT
      rsync --dry-run -aHAXic --delete --one-file-system "$work/current/" "$baseline/" > /.snapshots/drift.tmp
      mv /.snapshots/drift.tmp /.snapshots/drift-latest
    '';
  };
  systemd.timers.root-drift = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "5min";
      OnCalendar = "daily";
      Persistent = true;
    };
  };
}
