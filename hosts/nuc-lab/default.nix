{ lib, pkgs, ... }:
{
  imports = [
    ./workload-disk.nix
    ./root-reset.nix
    ./installer.nix
  ];
  networking.hostName = "nuc-lab";
  disko.devices.disk.system.device = "/dev/disk/by-id/ata-SATA_SSD_21111524000111";
  # Use the SATA ESP's fallback loader without editing firmware boot entries.
  boot.loader.efi.canTouchEfiVariables = lib.mkForce false;
  boot.initrd.availableKernelModules = [ "sdhci_pci" ];
  boot.kernelModules = [ "kvm-intel" ];
  hardware.cpu.intel.updateMicrocode = true;
  environment.systemPackages = [ pkgs.smartmontools ];
  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];
}
