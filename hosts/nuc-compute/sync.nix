{
  config,
  lib,
  pkgs,
  productionConfig,
  productionPackages,
  ...
}:
let
  live = "/var/lib/nuc-cutover/sync-live";
  home = "/home/emiller";
  syncthing = productionConfig.services.syncthing;
  scheduled = [
    "obsidian-sync-guard"
    "obsidian-sync-healthcheck-ping"
    "obsidian-vault-git-dirt-check"
    "mill-docs-git-pull"
    "mill-docs-coding-agent"
  ];
  # Reuse the generated commands, including the nuc device names, stale-lock
  # handling, safety checks and Git conflict guards. Do not rerun vault relocation.
  syncService = name: {
    inherit (productionConfig.systemd.services.${name})
      description
      wantedBy
      requiredBy
      before
      after
      wants
      requires
      serviceConfig
      ;
    unitConfig.ConditionPathExists = live;
  };
  proxy = "mill-docs-agents-tailnet-proxy";
  proxySecret = "${home}/.local/share/mill-docs-agents/tailnet-proxy-secret";
in
{
  # The wrapper selects folders by hostname. Re-evaluating it as nuc-compute
  # would disable every folder while overrideFolders is true.
  services.syncthing = {
    inherit (syncthing)
      enable
      package
      user
      group
      configDir
      dataDir
      databaseDir
      openDefaultPorts
      overrideDevices
      overrideFolders
      settings
      ;
  };

  environment.systemPackages = [
    productionPackages.my.obsidian-headless
    productionPackages.git
    productionPackages.git-lfs
  ];

  # The package also ships user and template units outside the cutover gate.
  systemd.user.services.syncthing.enable = false;

  # Split only the sync paths out of daily. The database dump and its
  # Healthchecks ping belong to the home host, not this timer.
  services.restic.backups.sync = {
    inherit (productionConfig.services.restic.backups.daily) exclude timerConfig;
    environmentFile = config.age.secrets.nuc-r2-env.path;
    paths = [
      "${home}/sync"
      "${home}/obsidian-vault"
    ];
    pruneOpts = [ ];
  };

  systemd.services = lib.mkMerge [
    (lib.genAttrs (
      [
        "obsidian-sync-op-env"
        "obsidian-sync"
        "obsidian-sync-mill-docs"
      ]
      ++ scheduled
    ) syncService)
    {
      "syncthing@".enable = false;
      syncthing.unitConfig = {
        ConditionPathExists = live;
        ConditionFileNotEmpty = map (file: "${syncthing.configDir}/${file}") [
          "cert.pem"
          "key.pem"
          "config.xml"
          "index-v2/main.db"
        ];
        ConditionPathIsDirectory = lib.mapAttrsToList (_: folder: "${folder.path}/.stfolder") (
          lib.filterAttrs (_: folder: folder.enable) syncthing.settings.folders
        );
      };
      syncthing-init.unitConfig.ConditionPathExists = live;
      restic-backups-sync.unitConfig.ConditionPathExists = live;
      obsidian-sync-op-env.serviceConfig.UMask = "0077";
      obsidian-sync.unitConfig.ConditionFileNotEmpty = [
        "${home}/.config/obsidian-headless/auth_token"
        "/var/lib/obsidian-sync-guard/state.json"
      ];
      obsidian-sync-mill-docs.unitConfig.ConditionFileNotEmpty = "${home}/mill-docs/.git/HEAD";
      mill-docs-coding-agent = {
        # The queue runs npm exec acpx with the agent command `omp acp`.
        path = [ productionPackages.llm-agents.omp ];
        # The dedicated checkout relied on the old Home Manager Git profile.
        environment =
          removeAttrs productionConfig.systemd.services.mill-docs-coding-agent.environment [
            "PATH"
          ]
          // {
            GIT_CONFIG_GLOBAL = pkgs.writeText "mill-docs-agent-gitconfig" ''
              [user]
                name = Edmund Miller
                email = git@edmundmiller.dev
            '';
          };
        unitConfig.ConditionFileNotEmpty = proxySecret;
      };

      # Replace the old hand-installed user unit. Nothing here needs linger.
      ${proxy} = {
        description = "Mill Docs Agents tailnet Worker proxy";
        wantedBy = [ "multi-user.target" ];
        after = [ "network-online.target" ];
        unitConfig = {
          ConditionPathExists = live;
          ConditionFileNotEmpty = proxySecret;
        };
        environment = {
          MILL_DOCS_AGENTS_UPSTREAM = "https://mill-docs-agents.edmund-a-miller.workers.dev";
          MILL_DOCS_AGENTS_TAILNET_PROXY_SECRET_FILE = proxySecret;
        };
        serviceConfig = {
          User = "emiller";
          Group = "users";
          ExecStart = "${productionPackages.nodejs}/bin/node ${home}/.local/bin/mill-docs-agents-tailnet-proxy.mjs";
          Restart = "always";
          RestartSec = "5s";
          ProtectHome = "read-only";
          NoNewPrivileges = true;
          PrivateTmp = true;
        };
      };
      tailscale-mill-docs-agents = {
        wantedBy = [ "${proxy}.service" ];
        partOf = [ "${proxy}.service" ];
        after = [
          "${proxy}.service"
          "tailscaled.service"
        ];
        unitConfig.ConditionPathExists = live;
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          Restart = "on-failure";
          RestartSec = "5s";
          ExecStop = "${pkgs.tailscale}/bin/tailscale serve clear svc:mill-docs-agents";
        };
        script = ''
          ${pkgs.curl}/bin/curl -fsS --retry 20 --retry-connrefused --retry-delay 2 --max-time 5 -o /dev/null http://127.0.0.1:8788/
          exec ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:mill-docs-agents --https=443 http://127.0.0.1:8788
        '';
      };
    }
  ];

  systemd.timers =
    lib.genAttrs scheduled (name: {
      inherit (productionConfig.systemd.timers.${name}) description wantedBy timerConfig;
      unitConfig.ConditionPathExists = live;
    })
    // {
      restic-backups-sync.unitConfig.ConditionPathExists = live;
    };
}
