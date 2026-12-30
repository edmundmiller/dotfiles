{ lib, ... }:
{
  # Evaluate this module alone for provisioning after booting the SATA system.
  disko.devices.disk.orbs = {
    type = "disk";
    device = "/dev/disk/by-id/nvme-Samsung_SSD_970_EVO_Plus_1TB_S59ANM0W302035F";
    content = {
      type = "gpt";
      partitions.work = {
        size = "100%";
        label = "nuc-lab-work";
        content = {
          type = "btrfs";
          subvolumes =
            lib.mapAttrs
              (_: mountpoint: {
                inherit mountpoint;
                mountOptions = [
                  "compress=zstd:1"
                  "noatime"
                  "nofail"
                  "x-systemd.device-timeout=10s"
                ];
              })
              {
                "@workloads" = "/srv/workloads";
                "@development" = "/srv/development";
                "@amp-orbs" = "/var/lib/amp-orbs";
              };
        };
      };
    };
  };
}
