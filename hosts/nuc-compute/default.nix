{
  pkgs,
  config,
  lib,
  productionConfig,
  opnixModule,
  ...
}:
let
  live = "/var/lib/nuc-cutover/agentsview-live";
  agents = productionConfig.systemd.services.agentsview-pg;
in
{
  imports = [
    ./amp-orbs.nix
    ./sync.nix
    ./tools.nix
    opnixModule
  ];
  fileSystems."/srv/work" = {
    device = "/dev/disk/by-id/nvme-PCIe_SSD_21050610241091-part1";
    fsType = "btrfs";
    options = [
      "subvol=.work"
      "compress=zstd:1"
      "noatime"
    ];
  };
  fileSystems."/home/emiller/src" = {
    device = "/srv/work/src";
    fsType = "none";
    options = [ "bind" ];
    depends = [ "/srv/work" ];
  };
  fileSystems."/home/emiller/archive" = {
    device = "/srv/work/archive";
    fsType = "none";
    options = [ "bind" ];
    depends = [ "/srv/work" ];
  };
  age.secrets = {
    nuc-r2-env.file = ./secrets/nuc-r2-env.age;
    rex-netrc = {
      file = ./secrets/rex-netrc.age;
      mode = "0600";
    };
    buzz-mill-docs-agent-env = {
      file = ./secrets/buzz-mill-docs-agent-env.age;
      owner = "emiller";
    };
    openai-api-key = {
      file = ./secrets/openai-api-key.age;
      owner = "emiller";
    };
  };
  nix.settings.netrc-file = config.age.secrets.rex-netrc.path;
  services.onepassword-secrets = {
    enable = true;
    secrets = {
      inherit (productionConfig.services.onepassword-secrets.secrets)
        millDocsCodingAgentLinearToken
        millDocsCodingAgentGithubToken
        ;
    };
  };
  systemd.services.opnix-secrets.unitConfig.ConditionPathExists = "/var/lib/nuc-cutover/sync-live";
  users.groups.agentsview = { };
  users.users.agentsview = {
    isSystemUser = true;
    group = "agentsview";
    home = "/var/lib/agentsview";
  };
  systemd.services.agentsview-pg = {
    inherit (agents)
      description
      wantedBy
      wants
      after
      serviceConfig
      ;
    unitConfig.ConditionPathExists = live;
    unitConfig.ConditionFileNotEmpty = "/var/lib/agentsview/.agentsview/config.toml";
  };
  systemd.services.tailscale-agentsview = {
    wantedBy = [ "agentsview-pg.service" ];
    after = [
      "agentsview-pg.service"
      "tailscaled.service"
    ];
    unitConfig.ConditionPathExists = live;
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      Restart = "on-failure";
      RestartSec = "5s";
      ExecStart = "${lib.getExe pkgs.tailscale} serve --bg --service=svc:agentsview --https=443 http://localhost:8087";
    };
  };
  disko.devices.disk.system.device = "/dev/disk/by-id/ata-SATA_SSD_21082525600239";
  boot.initrd.availableKernelModules = [ "rtsx_pci_sdmmc" ];
  boot.kernelModules = [ "kvm-intel" ];
  hardware.cpu.intel.updateMicrocode = true;

  users.users.emiller.openssh.authorizedKeys.keys = [
    (import ../../config/ssh/authorized-keys.nix).nucLanManagementKey
  ];

  zramSwap.enable = true;
  services.fstrim.enable = true;
  services.btrfs.autoScrub = {
    enable = true;
    fileSystems = [ "/" ];
  };
  environment.systemPackages = [ pkgs.smartmontools ];
  nix.settings.experimental-features = [
    "nix-command"
    "flakes"
  ];
}
