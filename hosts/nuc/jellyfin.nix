{ lib, pkgs, ... }:
let
  libraries = [
    "/data/media/video/movies"
    "/data/media/video/shows"
  ];
in
{
  # The i5-10210U has Gen9.5 graphics. Newer OpenCL runtimes dropped it.
  hardware.graphics = {
    enable = true;
    extraPackages = [
      pkgs.intel-media-driver
      pkgs.intel-compute-runtime-legacy1
    ];
  };

  # Direct play is negotiated by the client. Only fallback streams use VAAPI.
  services.jellyfin = {
    forceEncodingConfig = true;
    hardwareAcceleration = {
      enable = true;
      type = "vaapi";
      device = "/dev/dri/renderD128";
    };
    transcoding = {
      enableHardwareEncoding = true;
      hardwareEncodingCodecs.hevc = true;
      hardwareDecodingCodecs = {
        h264 = true;
        hevc = true;
        hevc10bit = true;
        mpeg2 = true;
        vp9 = true;
      };
      enableToneMapping = true;
      enableSubtitleExtraction = true;
      throttleTranscoding = true;
    };
  };

  systemd.services.jellyfin = {
    unitConfig.RequiresMountsFor = libraries;
    bindsTo = [
      "data-media-video-movies.mount"
      "data-media-video-shows.mount"
    ];
    serviceConfig = {
      SupplementaryGroups = [ "render" ];
      ReadOnlyPaths = libraries;
    };
    preStart = lib.mkBefore (
      lib.concatMapStringsSep "\n" (path: ''
        actual=$(${pkgs.util-linux}/bin/findmnt --noheadings --raw --mountpoint ${lib.escapeShellArg path} --output SOURCE,FSTYPE)
        if [ "$actual" != ${lib.escapeShellArg "unas.home:${path} nfs4"} ]; then
          echo ${lib.escapeShellArg "Refusing Jellyfin access without the NAS NFS mount at ${path}"} >&2
          exit 1
        fi
      '') libraries
    );
  };

  # Rollout reports this unit independently: a failed GPU probe must not stop
  # direct play. Check the live index without minting an admin token.
  systemd.services.jellyfin-playback-check = {
    wantedBy = [ "jellyfin.service" ];
    after = [ "jellyfin.service" ];
    partOf = [ "jellyfin.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      TimeoutStartSec = 90;
      User = "jellyfin";
      Group = "jellyfin";
      SupplementaryGroups = [ "render" ];
      ReadOnlyPaths = libraries;
    };
    script = ''
      ${pkgs.curl}/bin/curl -fsS --retry 15 --retry-delay 2 --retry-connrefused \
        --max-time 3 http://127.0.0.1:8096/health
      for root in ${lib.escapeShellArgs libraries}; do
        count=$(${pkgs.sqlite}/bin/sqlite3 -readonly /var/lib/jellyfin/data/jellyfin.db \
          "SELECT count(*) FROM BaseItems WHERE Path LIKE '$root/%' AND Type IN ('MediaBrowser.Controller.Entities.TV.Episode', 'MediaBrowser.Controller.Entities.Movies.Movie');")
        echo "$root: $count indexed videos"
        test "$count" -gt 0
      done
      ${pkgs.jellyfin-ffmpeg}/bin/ffmpeg -nostdin -v error -xerror \
        -init_hw_device vaapi=va:/dev/dri/renderD128 -init_hw_device opencl=ocl@va \
        -filter_hw_device va -f lavfi -i testsrc2=size=1280x720:rate=24 \
        -vf format=nv12,hwupload -frames:v 24 -c:v h264_vaapi -f null -
    '';
  };
}
