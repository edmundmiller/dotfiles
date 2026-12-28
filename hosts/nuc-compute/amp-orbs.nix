{ lib, pkgs, ... }:
let
  home = "/var/lib/amp-orbs";
in
{
  imports = [
    ../_amp-orbs.nix
    ./orb-disk.nix
  ];

  virtualisation.podman.enable = true;
  services.btrfs.autoScrub.fileSystems = [ home ];

  systemd.services.amp-orb-storage = {
    description = "Verify the dedicated NVMe orb filesystem";
    wantedBy = [ "multi-user.target" ];
    unitConfig.RequiresMountsFor = [ home ];
    path = [
      pkgs.util-linux
      pkgs.coreutils
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    script = ''
      set -eu
      test "$(findmnt -nr -M ${home} -o FSTYPE,PARTLABEL)" = 'btrfs nuc-spare-2-orbs'
      chmod 0700 ${home}
      chown amp-orbs:amp-orbs ${home}
    '';
  };

  # Amp filters AMP_* from the provider environment. Set admission limits at dispatch.
  environment.etc."amp-orbs/dispatch".source = lib.mkForce (
    pkgs.writeShellScript "spare-orb-dispatch" ''
      set -eu
      test "$(${pkgs.util-linux}/bin/findmnt -nr -M ${home} -o FSTYPE,PARTLABEL)" = 'btrfs nuc-spare-2-orbs'
      export AMP_ORB_MAX_ACTIVE=1 DOTFILES_ORB_MEMORY_GIB=8
      exec ${pkgs.bash}/bin/bash ${../../config/amp-orbs/dispatch.sh} "$@"
    ''
  );
}
