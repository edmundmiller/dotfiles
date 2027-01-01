{ config, pkgs, ... }:
let
  # Pinned to lab's persistent ED25519 host key, not the deployment signer.
  lab = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDjBYcf2zUDjpMEQUfMya6Amp65BkczKmDnNBeb+kFCQ";
  names = [
    "apple-health-sync-ping-url"
    "audiobooks-r2-env"
    "latitude-env"
    "nuc-r2-env"
    "qb-tailscale-auth"
    "qb-webui"
    "sparkyfitness-env"
  ];
  images = builtins.fromJSON (builtins.readFile ./app-stack-images.json);
  ids = pkgs.lib.unique (pkgs.lib.concatMap builtins.attrValues (builtins.attrValues images));
  # The forced command never accepts a path, shell expression or Podman options.
  export = pkgs.writeShellScript "lab-export" ''
    set -eu
    export PATH=${
      pkgs.lib.makeBinPath [
        pkgs.coreutils
        pkgs.gnutar
        pkgs.util-linux
        pkgs.systemd
        config.virtualisation.podman.package
        pkgs.tailscale
        pkgs.jq
      ]
    }:/run/current-system/sw/bin
    test "$(uname -n)" = nuc-home
    test "$(findmnt -M /srv/production -no UUID)" = 41aaed4b-02ae-438f-b3e3-2066ba43992d
    systemctl is-active --quiet lab-handoff.service
    case "$1" in
      move:*|status:*)
        ${builtins.readFile ./lab-export.sh}
        ;;
      credentials)
        exec tar -C /run/lab-handoff/ready -cf - ${
          pkgs.lib.escapeShellArgs (map (n: n + ".age") names)
        } ;;
      ${pkgs.lib.concatStringsSep "|" ids})
        image="localhost/nuc-cutover:$1"
        actual=$(${config.virtualisation.podman.package}/bin/podman image inspect --format '{{.Id}}' "$image")
        test "''${actual#sha256:}" = "$1"
        exec ${config.virtualisation.podman.package}/bin/podman save "$image" ;;
      *) exit 64 ;;
    esac
  '';
  command = pkgs.writeShellScript "lab-request" ''
    exec /run/wrappers/bin/sudo -n ${pkgs.coreutils}/bin/timeout 900 ${export} "''${SSH_ORIGINAL_COMMAND:-}"
  '';
in
{
  # Dedicated key generated on lab, signed deployment receipt 53053959829.
  users.users.emiller.openssh.authorizedKeys.keys = [
    ''from="192.168.1.63",restrict,expiry-time="20270101160000Z",command="${command}" ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINrk846/89fJclDUFL3P3zkp+wYlDpqJsNjAUpuo0GwH lab-transfer''
  ];
  systemd.services.restic-backups-audiobooks.unitConfig.ConditionPathExists =
    "/var/lib/nuc-cutover/audiobookshelf-live";
  systemd.timers.restic-backups-audiobooks.unitConfig.ConditionPathExists =
    "/var/lib/nuc-cutover/audiobookshelf-live";
  # Stage only ciphertext in volatile storage. No network listener or service stops.
  systemd.services.lab-handoff = {
    description = "Prepare lab credentials for the NUC migration";
    wantedBy = [ "multi-user.target" ];
    path = [
      pkgs.age
      pkgs.coreutils
      pkgs.util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      RuntimeDirectory = "lab-handoff";
      RuntimeDirectoryMode = "0700";
      UMask = "0077";
      ProtectSystem = "strict";
      ProtectHome = true;
      PrivateNetwork = true;
      NoNewPrivileges = true;
    };
    script = ''
      set -eu
      test "$(uname -n)" = nuc-home
      test "$(findmnt -M /srv/production -no UUID)" = 41aaed4b-02ae-438f-b3e3-2066ba43992d
      stage=$(mktemp -d "$RUNTIME_DIRECTORY/stage.XXXXXXXX")
      for source in ${pkgs.lib.escapeShellArgs (map (name: config.age.secrets.${name}.path) names)}; do
        test -s "$source"
        age -r '${lab}' -o "$stage/$(basename "$source").age" "$source"
      done
      mv -T "$stage" "$RUNTIME_DIRECTORY/ready"
    '';
  };
}
