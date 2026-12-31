{
  lib,
  productionConfig,
  productionPackages,
  ...
}:
let
  home = "/home/emiller";
  live = "/var/lib/nuc-cutover/tools-live";
  production = productionConfig.systemd.services;
  userTool = {
    wantedBy = [ "default.target" ];
    unitConfig = {
      ConditionUser = "emiller";
      ConditionPathExists = live;
    };
    serviceConfig.WorkingDirectory = home;
  };
in
{
  # The marker directory is root:root 0700. Allow stat of a known name, not listing or writes.
  systemd.tmpfiles.rules = [
    "a+ /var/lib/nuc-cutover - - - - u:emiller:--x"
  ];
  users.users.emiller = {
    linger = true;
    shell = productionPackages.zsh;
    packages = builtins.filter (
      pkg:
      builtins.elem (lib.getName pkg) [
        "pi-with-runtime-wrapper"
        "codex-with-github-pat"
        "codex"
      ]
    ) productionConfig."user.packages";
  };
  programs.zsh.enable = true;
  programs.ssh.knownHosts.disk-fleet-hub.publicKey =
    builtins.elemAt (import ../nuc-home/secrets/secrets.nix)."homepage-env.age".publicKeys
      1;
  programs.ssh.extraConfig = lib.mkAfter ''
    Host disk-fleet-hub
      HostName ${(builtins.fromJSON (builtins.readFile ../home-network.json)).nuc-home.lan}
      HostKeyAlias disk-fleet-hub
      IdentityFile ~/.ssh/disk-fleet
    Host *
    Include ${productionConfig.services.rex.package}/share/rex/ssh_config.d/50-rex.conf
  '';
  environment.systemPackages = with productionPackages; [
    productionConfig.services.rex.package
    my.pi-roam-server
    chromium
    git
    git-lfs
    gh
    jq
    ripgrep
    sqlite
    python3
    nodejs
    bun
    claude-code
    mise
    uv
    prek
  ];

  systemd.services.agent-trace-archive = {
    inherit (production.agent-trace-archive)
      description
      serviceConfig
      startLimitBurst
      startLimitIntervalSec
      ;
    unitConfig.ConditionPathExists = live;
  };
  systemd.timers.agent-trace-archive = {
    inherit (productionConfig.systemd.timers.agent-trace-archive) wantedBy timerConfig;
    unitConfig.ConditionPathExists = live;
  };

  # Reuse the enrolled tsnet hostname, socket permissions and notify protocol.
  systemd.services.rex = {
    enableDefaultPath = false;
    inherit (production.rex)
      description
      wantedBy
      after
      wants
      environment
      serviceConfig
      ;
    unitConfig = {
      inherit (production.rex.unitConfig) AssertPathExists;
      ConditionPathExists = live;
      ConditionFileNotEmpty = [
        "/var/lib/rex/host-id"
        "/var/lib/rex/tsnet/node/tailscaled.state"
      ];
    };
  };

  # No Home Manager on compute. Keep the owner's settings separate from device plugins.
  environment.etc."pi/pi.json".text = productionConfig.environment.etc."pi/pi.json".text;
  environment.etc."pi/roam.json".source = ../../config/pi/roam.json;
  systemd.user.tmpfiles.users.emiller.rules = [
    "L %h/.config/pi/server/default/pi.json - - - - /etc/pi/roam.json"
  ];
  systemd.services.pi-roam = {
    enableDefaultPath = false;
    inherit (production.pi-roam)
      description
      wantedBy
      wants
      environment
      serviceConfig
      restartTriggers
      ;
    after = [ "network-online.target" ];
    unitConfig = {
      ConditionPathExists = live;
      ConditionFileNotEmpty = [
        "${home}/.config/pi/server/default/pi.json"
        "${home}/.local/share/pi/pis/default/server/store.sqlite"
      ];
    };
  };

  # Production's launcher fixes --runner-id nuc and serves both src and the dotfiles checkout.
  systemd.services.amp-nascent-manuscript-runner = {
    enableDefaultPath = false;
    inherit (production.amp-nascent-manuscript-runner)
      description
      wantedBy
      after
      wants
      environment
      serviceConfig
      ;
    unitConfig = {
      ConditionPathExists = live;
      ConditionFileIsExecutable = "${home}/.amp/bin/amp";
      ConditionPathIsDirectory = [
        "${home}/src"
        "${home}/.config/dotfiles"
      ];
      ConditionFileNotEmpty = [
        "${home}/.local/share/amp/device-id.json"
        "${home}/.local/share/amp/secrets.json"
      ];
    };
  };

  systemd.user.services.pi-env = lib.mkMerge [
    userTool
    {
      description = "pi-env agent (Radius)";
      unitConfig.ConditionFileNotEmpty = [
        "${home}/.local/share/pi/env/agent.json"
        "${home}/.local/share/pi/env/credentials.json"
      ];
      serviceConfig = {
        ExecStart = "${home}/.local/share/pi/env/bin/pi-env agent";
        Restart = "always";
        RestartSec = 2;
      };
    }
  ];
  systemd.user.services.t3code = lib.mkMerge [
    userTool
    {
      description = "T3 Code server";
      startLimitIntervalSec = 300;
      startLimitBurst = 5;
      environment = {
        T3CODE_HOME = "${home}/.t3";
        T3_BOOT_SERVICE_UNIT = "t3code.service";
      };
      unitConfig.ConditionFileNotEmpty = "${home}/.t3/userdata/statev2.sqlite";
      serviceConfig = {
        ExecStart = "${home}/.t3/runtime/versions/0.1.9/t3 __service-launcher";
        KillMode = "mixed";
        OOMPolicy = "continue";
        Restart = "always";
        RestartSec = 5;
        CPUWeight = 1000;
        IOWeight = 1000;
        MemoryLow = "1536M";
        OOMScoreAdjust = 100;
        ManagedOOMPreference = "avoid";
        StandardOutput = "append:${home}/.t3/userdata/logs/boot-service.log";
        StandardError = "append:${home}/.t3/userdata/logs/boot-service.log";
      };
    }
  ];

  # The original is transient. Never copy its login environment or runtime sockets.
  systemd.user.services.hc-serve-dd760321 = lib.mkMerge [
    userTool
    {
      description = "Herdr core server";
      environment = {
        HC_RUNTIME = "1";
        HERDR_BACKEND = "native";
        PATH = lib.mkForce "${home}/.local/bin:${home}/.amp/bin:/etc/profiles/per-user/emiller/bin:/run/wrappers/bin:/run/current-system/sw/bin";
      };
      serviceConfig = {
        Type = "exec";
        ExecStart = "${home}/.local/bin/herdr-core serve";
        KillMode = "process";
        StandardOutput = "null";
        StandardError = "append:${home}/.local/state/herdr-core/default/core.log";
      };
    }
  ];
}
