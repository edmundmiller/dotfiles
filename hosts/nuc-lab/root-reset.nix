{
  config,
  lib,
  utils,
  ...
}:
let
  inherit (config.fileSystems."/") device;
  disk = "${utils.escapeSystemdPath device}.device";
in
{
  # Keep the UID/GID allocation maps available before activation assigns users.
  fileSystems = lib.genAttrs [ "/var/lib/nixos" "/var/lib/systemd" "/var/lib/tailscale" ] (path: {
    device = "/persist/lab-state/${baseNameOf path}";
    fsType = "none";
    options = [ "bind" ];
    depends = [ "/persist" ];
    neededForBoot = true;
  });

  boot.initrd.systemd.services.reset-lab-root = {
    description = "Replace the lab root with a writable snapshot before mounting it";
    requiredBy = [ "sysroot.mount" ];
    before = [ "sysroot.mount" ];
    requires = [ disk ];
    after = [ disk ];
    # Initrd cleanup pulls sysroot.mount's dependencies in again. Never
    # exchange the live root out from under an already mounted /sysroot.
    unitConfig = {
      DefaultDependencies = false;
      ConditionPathIsMountPoint = "!/sysroot";
    };
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
    };
    script = ''
      set -eu
      mkdir -p /run/lab-top
      mount -t btrfs -o subvolid=5,compress=zstd:1,noatime ${lib.escapeShellArg device} /run/lab-top
      trap 'cd /; umount /run/lab-top' EXIT
      cd /run/lab-top

      test -s @persist/ssh_host_ed25519_key
      test "$(btrfs property get -ts @root-blank ro)" = ro=true
      test -z "$(ls -A @root-blank)"
      btrfs subvolume show @root >/dev/null

      # Migrate once, offline, after the previous shutdown wrote its random seed.
      state=@persist/lab-state
      if [ ! -e "$state" ] && [ ! -e @root-before-reset ]; then
        staging=$(mktemp -d @persist/lab-state.XXXXXXXX)
        cp -a @root/etc/machine-id @root/var/lib/{nixos,systemd} "$staging/"
        if [ -d @root/var/lib/tailscale ]; then
          cp -a @root/var/lib/tailscale "$staging/"
        else
          mkdir -m700 "$staging/tailscale"
        fi
        mv -T "$staging" "$state"
      fi
      [[ $(cat "$state/machine-id") =~ ^[0-9a-f]{32}$ ]]
      test -s "$state/nixos/uid-map"
      test -s "$state/nixos/gid-map"
      test -d "$state/systemd"
      test -d "$state/tailscale"

      # Keep the original tree for recovery. Exchange leaves @root bootable
      # even if power fails between staging the snapshot and retiring the old one.
      if [ ! -e @root-before-reset ]; then
        btrfs subvolume snapshot -r @root @root-before-reset
      fi
      if [ -e @root-swap ]; then
        btrfs subvolume delete -R @root-swap
      fi
      btrfs subvolume snapshot @root-blank @root-swap
      install -Dm444 "$state/machine-id" @root-swap/etc/machine-id
      mv --exchange --no-copy -T @root-swap @root
    '';
  };
}
