{ lib, pkgs, ... }:
let
  libraries = [
    "/data/media/video/movies"
    "/data/media/video/shows"
  ];
in
{
  users.users.jellyfin.uid = 995;
  users.groups.jellyfin.gid = 993;

  systemd.services.jellyfin = {
    unitConfig.RequiresMountsFor = libraries;
    bindsTo = [
      "data-media-video-movies.mount"
      "data-media-video-shows.mount"
    ];
    serviceConfig.ReadOnlyPaths = libraries;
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
}
