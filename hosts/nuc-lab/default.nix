{ lib, pkgs, ... }:
{
  imports = [
    ./workload-disk.nix
    ./root-reset.nix
    ./installer.nix
    ./handoff.nix
    ./services.nix
  ];
  networking.hostName = "nuc-lab";
  disko.devices.disk.system.device = "/dev/disk/by-id/ata-SATA_SSD_21111524000111";
  # Use the SATA ESP's fallback loader without editing firmware boot entries.
  boot.loader.efi.canTouchEfiVariables = lib.mkForce false;
  boot.initrd.availableKernelModules = [ "sdhci_pci" ];
  boot.kernelModules = [ "kvm-intel" ];
  hardware.cpu.intel.updateMicrocode = true;
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [
      "/"
      "/srv/workloads"
    ];
  };
  # The lab resets @root at boot. Retain both filesystems' scrub records.
  systemd.tmpfiles.rules = [
    "d /persist/lab-state/btrfs 0700 root root -"
    "L /var/lib/btrfs - - - - /persist/lab-state/btrfs"
  ];
  environment.systemPackages = [ pkgs.smartmontools ];
  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];
}
