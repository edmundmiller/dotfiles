{ pkgs, ... }:
{
  imports = [ ./amp-orbs.nix ];
  disko.devices.disk.system.device = "/dev/disk/by-id/ata-SATA_SSD_21082525600239";
  boot.initrd.availableKernelModules = [ "rtsx_pci_sdmmc" ];
  boot.kernelModules = [ "kvm-intel" ];
  hardware.cpu.intel.updateMicrocode = true;

  users.users.emiller.openssh.authorizedKeys.keys = [
    (import ../../config/ssh/authorized-keys.nix).nucLanManagementKey
  ];

  zramSwap.enable = true;
  services.fstrim.enable = true;
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [ "/" ];
  };
  environment.systemPackages = [ pkgs.smartmontools ];
  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];
}
