{ pkgs, ... }:
let
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
in
{
  # Probe the exports in a private mount namespace before moving any writer.
  boot.supportedFilesystems = [ "nfs" ];
  hardware.graphics = {
    enable = true;
    extraPackages = [ pkgs.intel-media-driver ];
  };
  systemd.services.lab-preflight = {
    wantedBy = [ "multi-user.target" ];
    wants = [ "network-online.target" ];
    after = [
      "network-online.target"
      "systemd-udev-trigger.service"
    ];
    unitConfig.RequiresMountsFor = [
      "/persist"
      "/srv/workloads"
    ];
    path = with pkgs; [
      coreutils
      openssh
      nfs-utils
      util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      PrivateMounts = true;
      RuntimeDirectory = "lab-preflight";
      RuntimeDirectoryMode = "0700";
      UMask = "0077";
      TimeoutStartSec = 120;
    };
    script = ''
      set -eu
      cd "$RUNTIME_DIRECTORY"
      key=/persist/lab-transfer/id_ed25519
      install -d -m700 /persist/lab-transfer
      if [ ! -e "$key" ]; then
        ssh-keygen -q -t ed25519 -N "" -C lab-transfer -f "$key"
      fi
      ssh-keygen -y -f "$key" > transfer.pub
      test "$(findmnt -M /srv/workloads -no FSROOT)" = /@workloads
      test "$(df -B1 --output=avail /srv/workloads | tail -1)" -gt 107374182400
      touch storage
      if timeout 25 ${pkgs.jellyfin-ffmpeg}/bin/ffmpeg -nostdin -v error -xerror \
        -init_hw_device vaapi=va:/dev/dri/renderD128 -filter_hw_device va \
        -f lavfi -i testsrc2=size=1280x720:rate=24 -vf format=nv12,hwupload \
        -frames:v 24 -c:v h264_vaapi -f null -; then
        touch vaapi
      fi
      for export in books/audiobooks video/movies video/shows downloads; do
        dir="''${export##*/}"
        mkdir "$dir"
        if timeout 15 mount.nfs -o ro,nosuid,nodev,noexec,vers=4.2,retry=0 \
          "${lan.unas.lan}:/data/media/$export" "$PWD/$dir"; then
          touch "$dir.ok"
        fi
      done
    '';
  };
}
