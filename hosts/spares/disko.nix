{ config, lib, ... }:
{
  disko.devices.disk.system = {
    type = "disk";
    content = {
      type = "gpt";
      partitions = {
        ESP = {
          label = "${config.networking.hostName}-efi";
          size = "2G";
          type = "EF00";
          content = {
            type = "filesystem";
            format = "vfat";
            mountpoint = "/boot";
            mountOptions = [ "umask=0077" ];
          };
        };
        system = {
          label = "${config.networking.hostName}-system";
          size = "100%";
          content = {
            type = "btrfs";
            subvolumes =
              lib.mapAttrs
                (_: mountpoint: {
                  inherit mountpoint;
                  mountOptions = [
                    "compress=zstd:1"
                    "noatime"
                  ];
                })
                (
                  {
                    "@root" = "/";
                    "@home" = "/home";
                    "@nix" = "/nix";
                    "@persist" = "/persist";
                    "@snapshots" = "/.snapshots";
                  }
                  // lib.optionalAttrs (!(config.disko.devices.disk ? orbs)) {
                    "@amp-orbs" = "/var/lib/amp-orbs";
                  }
                );
            postCreateHook = ''
              (
                top=$(mktemp -d)
                mount "$device" "$top" -o subvolid=5
                trap 'umount "$top"; rmdir "$top"' EXIT
                chmod 0700 "$top" "$top/@persist" "$top/@snapshots"
                if [ -d "$top/@amp-orbs" ]; then chmod 0700 "$top/@amp-orbs"; fi
                if [ ! -e "$top/@root-blank" ]; then
                  test -z "$(ls -A "$top/@root")" || exit 1
                  btrfs subvolume snapshot -r "$top/@root" "$top/@root-blank"
                fi
              )
            '';
          };
        };
      };
    };
  };
  fileSystems."/persist".neededForBoot = true;
}
