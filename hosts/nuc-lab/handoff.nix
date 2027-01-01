{ config, pkgs, ... }:
let
  lan = builtins.fromJSON (builtins.readFile ../home-network.json);
  home = lan.nuc-home.lan;
  hostKey = builtins.elemAt (import ../nuc-home/secrets/secrets.nix)."latitude-env.age".publicKeys 1;
  knownHosts = pkgs.writeText "home-host-key" "${home} ${hostKey}\n";
  images = builtins.fromJSON (builtins.readFile ../nuc-home/app-stack-images.json);
  ids = pkgs.lib.unique (pkgs.lib.concatMap builtins.attrValues (builtins.attrValues images));
in
{
  # Verify the actual app mounts after their nofail boot jobs have finished.
  boot.supportedFilesystems = [ "nfs" ];
  systemd.services.lab-preflight = {
    wantedBy = [ "multi-user.target" ];
    wants = [ "network-online.target" ];
    after = [
      "network-online.target"
      "systemd-udev-trigger.service"
      "audiobooks.mount"
      "data-media-video-movies.mount"
      "data-media-video-shows.mount"
      "data-media-downloads.mount"
    ];
    unitConfig.RequiresMountsFor = [
      "/persist"
      "/srv/workloads"
    ];
    path = with pkgs; [
      coreutils
      openssh
      util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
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
        mount=/data/media/$export
        if [ "$dir" = audiobooks ]; then mount=/audiobooks; fi
        if [ "$(findmnt -rn -M "$mount" -o SOURCE,FSTYPE)" = "unas.home:/data/media/$export nfs4" ] &&
          timeout 10 stat -f "$mount" >/dev/null; then
          touch "$dir.ok"
        fi
      done
    '';
  };
  # A failed copy must not strand the signed reboot or enable a writer. Report
  # completed stages in the boot receipt; keep partial files out of live paths.
  systemd.services.lab-stage = {
    wantedBy = [ "multi-user.target" ];
    after = [
      "lab-preflight.service"
      "tailscaled.service"
    ];
    requires = [ "lab-preflight.service" ];
    unitConfig.RequiresMountsFor = [
      "/srv/workloads"
      "/var/lib/containers"
      "/var/lib/nuc-cutover"
    ];
    path = with pkgs; [
      config.virtualisation.podman.package
      coreutils
      jq
      openssh
      tailscale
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
        test "$(findmnt -M /var/lib/containers -no FSROOT)" = /@workloads/containers
        touch containers.ok
        # tailscaled can accept local API calls before receiving its netmap.
        for attempt in {1..30}; do
          if timeout 5 tailscale status --json | jq -e '.BackendState == "Running" and .Self.Tags == ["tag:nuc-lab"]' >/dev/null; then
            touch tailnet.ok
            break
          fi
          sleep 2
        done
        test -f tailnet.ok
        if ssh -4 -a -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -o ClearAllForwardings=yes \
            -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile=${knownHosts} \
            -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -o ServerAliveInterval=10 \
            -i /persist/lab-transfer/id_ed25519 emiller@${home} sh </dev/null; then exit 1; else test "$?" = 64; fi
        touch restricted
        for name in apple-health-sync-ping-url audiobooks-r2-env latitude-env nuc-r2-env qb-tailscale-auth qb-webui sparkyfitness-env; do
          test -s "/run/agenix/$name"
        done
        touch credentials
        cache=/srv/workloads/.lab-images
        export TMPDIR="$cache"
        for id in ${pkgs.lib.escapeShellArgs ids}; do
          image="localhost/nuc-cutover:$id"
          if ! podman image exists "$image"; then
            podman load -q -i "$cache/$id.tar" >/dev/null
          fi
          actual=$(podman image inspect --format '{{.Id}}' "$image")
          test "''${actual#sha256:}" = "$id"
        done
        touch images
        for volume in latitude_{postgres,redis,redis_bullmq,clickhouse,seaweedfs}_data; do
          podman volume create --ignore "$volume" >/dev/null
          test "$(podman volume inspect --format '{{.Mountpoint}}' "$volume")" = "/var/lib/containers/storage/volumes/$volume/_data"
        done
        touch volumes
      ''}";
    };
  };
  # No boot dependency: only the signed, explicit handoff starts this unit.
  # Report per-app progress even on failure so another install can resume it.
  systemd.services.lab-move = {
    environment = {
      KNOWN_HOSTS = knownHosts;
      HOME_IP = home;
    };
    path = with pkgs; [
      coreutils
      curl
      findutils
      gnutar
      openssh
      rsync
      systemd
      util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      UMask = "0077";
      TimeoutStartSec = 1080;
      ExecStart = "-${pkgs.writeShellScript "lab-move" (builtins.readFile ./move.sh)}";
    };
  };
}
