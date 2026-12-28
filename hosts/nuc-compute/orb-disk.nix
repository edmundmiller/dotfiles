{
  # Keep this independently evaluable: provisioning the NVMe must never target SATA.
  disko.devices.disk.orbs = {
    type = "disk";
    device = "/dev/disk/by-id/nvme-PCIe_SSD_21050610241091";
    imageSize = "81G";
    content = {
      type = "gpt";
      partitions.orbs = {
        size = "100%";
        label = "nuc-spare-2-orbs";
        content = {
          type = "btrfs";
          mountpoint = "/var/lib/amp-orbs";
          mountOptions = [
            "compress=zstd:1"
            "noatime"
            "nofail"
            "x-systemd.device-timeout=10s"
          ];
        };
      };
    };
  };
}
