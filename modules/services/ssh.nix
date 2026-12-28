{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
with lib;
with lib.my;
let
  cfg = config.modules.services.ssh;
  lan = builtins.fromJSON (builtins.readFile ../../hosts/home-network.json);
  # macOS: 1Password only exposes the agent under Group Containers (spaces
  # require quoting). Linux: ~/.1password/agent.sock is the 1P convention.
  onePassPath =
    if isDarwin then
      ''"~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"''
    else
      "~/.1password/agent.sock";
  authorizedKeys = (import ../../config/ssh/authorized-keys.nix).ownerKeys;
in
{
  options.modules.services.ssh = {
    enable = mkBoolOpt false;
  };

  config = mkIf cfg.enable (mkMerge [
    {
      user.packages = with pkgs; [ unstable.sshuttle ];

      users.users.${config.user.name}.openssh.authorizedKeys.keys = authorizedKeys;

      environment.shellAliases.utd = "sshuttle --dns -r pubssh 10.0.0.0/8 129.110.0.0/16";

      programs.ssh.extraConfig =
        optionalString isDarwin (builtins.readFile ../../config/ssh/1password-quiet-hours.conf)
        + ''
          Host *
              IdentityAgent ${onePassPath}

          Host pubssh
              HostName pubssh.utdallas.edu
              User eam150030

          Host europa
              HostName europa.trecis.cloud
              User emiller

          Host ganymede
              HostName ganymede.utdallas.edu
              User eam150030

          Host juno
              HostName juno.hpcre.utdallas.edu
              User eam150030

          Host mz
              HostName mz.utdallas.edu
              User eam150030

          Host sysbio
              HostName sysbio.utdallas.edu
              User eam150030

          Host zhanggpu?
              HostName %h.utdallas.edu
              User eam150030

          Host mk
              HostName mk.utdallas.edu
              User eam150030

          Host promoter
              HostName promoter.utdallas.edu
              User emiller

          Host nuc-home
              HostName ${lan.nuc-home.lan}
              User emiller

          Host nuc-compute
              HostName ${lan.nuc-compute.lan}
              User emiller

          # NUC server (Tailscale/MagicDNS)
          Host nuc
              HostName nuc.cinnamon-rooster.ts.net
              User emiller
              ForwardAgent yes
        '';
    }

    # Darwin: enable Remote Login for SSH over Tailscale.
    (optionalAttrs isDarwin {
      services.openssh.enable = true;

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          # User config only: system ssh_config rejects `~` in Include. Hosts may
          # route SSH to on-disk keys there; a missing file is ignored.
          home.file.".ssh/1password-quiet-hours.conf".text =
            "Include ~/.ssh/on-disk-keys.conf\n"
            + builtins.readFile ../../config/ssh/1password-quiet-hours.conf;
          home.activation.ssh-quiet-hours = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
            ${pkgs.bash}/bin/bash ${../../config/ssh/install-quiet-hours.sh}
          '';
        };

      # Remote Login restricts SSH to members of the com.apple.access_ssh
      # group. Ensure our user is enrolled so SSH bootstrap is not
      # blocked by the PAM service ACL (pam_sacl).
      # nix-darwin only runs a fixed set of activation phases; a custom-named
      # script would be silently ignored, so append to postActivation.
      system.activationScripts.postActivation.text = mkAfter ''
        echo "ensuring ${config.user.name} has SSH access (com.apple.access_ssh)..." >&2
        if ! /usr/sbin/dseditgroup -o checkmember -m ${config.user.name} com.apple.access_ssh 2>/dev/null | grep -q '^yes'; then
          /usr/sbin/dseditgroup -o edit -a ${config.user.name} -t user com.apple.access_ssh
        fi
      '';
    })

    # NixOS-specific openssh configuration
    (optionalAttrs (!isDarwin) {
      services.openssh = {
        enable = true;
        settings.KbdInteractiveAuthentication = false;
        settings.PasswordAuthentication = false;
      };
    })
  ]);
}
