{ pkgs, ... }:
{
  disko.devices.disk.system.device = "/dev/disk/by-id/ata-SATA_SSD_21101925600099";
  boot.initrd.availableKernelModules = [ "rtsx_pci_sdmmc" ];
  boot.kernelModules = [ "kvm-intel" ];
  hardware.cpu.intel.updateMicrocode = true;

  services.fstrim.enable = true;
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [ "/" ];
  };
  environment.systemPackages = [ pkgs.smartmontools ];
}
