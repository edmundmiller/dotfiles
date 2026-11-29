{
  config,
  lib,
  pkgs,
  ...
}:
let
  showPath = "/data/media/video/shows";
  downloadPath = "/data/media/downloads";
in
{
  fileSystems.${showPath} = {
    device = "unas.home:${showPath}";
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
  users.users.sonarr.uid = 274;
  users.groups.sonarr.gid = 274;

  systemd.services.sonarr = {
    unitConfig.RequiresMountsFor = [
      showPath
      downloadPath
    ];
    bindsTo = [
      "data-media-video-shows.mount"
      "data-media-downloads.mount"
    ];
    serviceConfig.SupplementaryGroups = [ config.users.users.${config.user.name}.group ];
    preStart = lib.mkBefore (
      lib.concatMapStringsSep "\n"
        (path: ''
          actual=$(${pkgs.util-linux}/bin/findmnt --noheadings --raw --mountpoint ${lib.escapeShellArg path} --output SOURCE,FSTYPE)
          if [ "$actual" != ${lib.escapeShellArg "unas.home:${path} nfs4"} ]; then
            echo ${lib.escapeShellArg "Refusing Sonarr access without the NAS NFS mount at ${path}"} >&2
            exit 1
          fi
        '')
        [
          showPath
          downloadPath
        ]
    );
  };
}
