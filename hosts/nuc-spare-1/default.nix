{ pkgs, ... }:
{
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
