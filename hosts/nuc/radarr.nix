{
  config,
  lib,
  pkgs,
  ...
}:
let
  moviePath = "/data/media/video/movies";
  downloadPath = "/data/media/downloads";
in
{
  fileSystems.${moviePath} = {
    device = "unas.home:${moviePath}";
    fsType = "nfs4";
    options = [
      "nfsvers=4.2"
      "hard"
      "_netdev"
      "nofail"
      "x-systemd.mount-timeout=30s"
    ];
  };

  # Root-squashed NFS uses the service's numeric identity on the NAS.
  users.users.radarr.uid = 275;
  users.groups.radarr.gid = 275;

  systemd.services.radarr = {
    unitConfig.RequiresMountsFor = [
      moviePath
      downloadPath
    ];
    bindsTo = [
      "data-media-video-movies.mount"
      "data-media-downloads.mount"
    ];
    serviceConfig.SupplementaryGroups = [ config.users.users.${config.user.name}.group ];
    preStart = lib.mkBefore (
      lib.concatMapStringsSep "\n"
        (path: ''
          actual=$(${pkgs.util-linux}/bin/findmnt --noheadings --raw --mountpoint ${lib.escapeShellArg path} --output SOURCE,FSTYPE)
          if [ "$actual" != ${lib.escapeShellArg "unas.home:${path} nfs4"} ]; then
            echo ${lib.escapeShellArg "Refusing Radarr access without the NAS NFS mount at ${path}"} >&2
            exit 1
          fi
        '')
        [
          moviePath
          downloadPath
        ]
    );
  };
}
