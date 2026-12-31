{ pkgs, ... }:
let
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  home = lan.nuc-home.lan;
  hostKey = builtins.elemAt (import ../nuc-home/secrets/secrets.nix)."latitude-env.age".publicKeys 1;
  knownHosts = pkgs.writeText "home-host-key" "${home} ${hostKey}\n";
  images = builtins.fromJSON (builtins.readFile ../nuc-home/app-stack-images.json);
  ids = pkgs.lib.unique (pkgs.lib.concatMap builtins.attrValues (builtins.attrValues images));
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
  # A failed copy must not strand the signed reboot or enable a writer. Report
  # completed stages in the boot receipt; keep partial files out of live paths.
  systemd.services.lab-stage = {
    wantedBy = [ "multi-user.target" ];
    after = [ "lab-preflight.service" ];
    requires = [ "lab-preflight.service" ];
    unitConfig.RequiresMountsFor = [ "/srv/workloads" ];
    path = with pkgs; [
      age
      coreutils
      openssh
      gnutar
      util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      UMask = "0077";
      TimeoutStartSec = 600;
      ExecStart = "-${pkgs.writeShellScript "stage-lab-inputs" ''
        set -euo pipefail
        cd /run/lab-preflight
        for check in storage vaapi audiobooks.ok movies.ok shows.ok downloads.ok; do
          test -f "$check"
        done
        test "$(findmnt -M /srv/workloads -no FSROOT)" = /@workloads
        pull() {
          ssh -4 -a -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o ClearAllForwardings=yes \
            -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile=${knownHosts} \
            -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -o ServerAliveInterval=10 \
            -i /persist/lab-transfer/id_ed25519 emiller@${home} "$1" </dev/null
        }
        if pull sh; then exit 1; else test "$?" = 64; fi
        touch restricted
        dir=/persist/lab-transfer/credentials
        if [ ! -d "$dir" ]; then
          batch=$(mktemp -d /persist/lab-transfer/incoming.XXXXXXXX)
          pull credentials | tar -C "$batch" -xf - --no-same-owner
          for name in apple-health-sync-ping-url audiobooks-r2-env latitude-env nuc-r2-env qb-tailscale-auth qb-webui sparkyfitness-env; do
            test -f "$batch/$name.age" && test ! -L "$batch/$name.age" || exit 1
            age -d -i /persist/ssh_host_ed25519_key "$batch/$name.age" >/dev/null
          done
          mv -T "$batch" "$dir"
        fi
        touch credentials
        cache=/srv/workloads/.lab-images
        install -d -m700 "$cache"
        for id in ${pkgs.lib.escapeShellArgs ids}; do
          if [ ! -f "$cache/$id.tar" ]; then
            test "$(df -B1 --output=avail "$cache" | tail -1)" -gt 118111600640
            pull "$id" > "$cache/$id.partial"
            tar -tf "$cache/$id.partial" manifest.json >/dev/null
            mv "$cache/$id.partial" "$cache/$id.tar"
          fi
        done
        touch images
      ''}";
    };
  };
}
