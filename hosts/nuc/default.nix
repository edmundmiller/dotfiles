# Go nuc yourself (2026-02-26)
{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:
let
  householdApps = import ./_lib/household-apps.nix;
  hostSystem = pkgs.stdenv.hostPlatform.system;
  ampRunnerBinary = "/home/emiller/.amp/bin/amp";
  ampRunnerWorkingDirectory = "/home/emiller/src";
  ampNascentManuscriptRunner = pkgs.writeShellScript "amp-nascent-manuscript-runner" ''
    set -eu
    export PATH="/home/emiller/.local/bin:/etc/profiles/per-user/emiller/bin:/run/current-system/sw/bin:$PATH"

    if [ ! -x ${lib.escapeShellArg ampRunnerBinary} ]; then
      echo "Amp CLI is missing; install it with https://ampcode.com/install.sh" >&2
      exit 1
    fi
    if [ ! -d ${lib.escapeShellArg ampRunnerWorkingDirectory} ]; then
      echo "Amp runner checkout is missing: ${ampRunnerWorkingDirectory}" >&2
      exit 1
    fi

    exec ${lib.escapeShellArg ampRunnerBinary} \
      --no-tui \
      --runner-id nuc \
      --discover-dirs \
      --dir /home/emiller/.config/dotfiles \
      --remote-control-terminal
  '';
  bettyDjPython = pkgs.python3.withPackages (ps: [ ps.websockets ]);
  bettyBookPlayer = pkgs.writeShellApplication {
    name = "betty-book-player";
    text = ''
      exec ${bettyDjPython}/bin/python ${inputs.agents-workspace}/agents/betty/automations/book-player.py "$@"
    '';
  };
  wakeMeshify = pkgs.writeShellApplication {
    name = "wake-meshify";
    runtimeInputs = [ pkgs.wakeonlan ];
    text = ''
      exec wakeonlan -i 192.168.1.255 a8:5e:45:51:a2:e0
    '';
  };

  millDocsGitPullHealthcheckPingUrl = "https://hc-ping.com/1a661f7e-cf0c-4a67-9343-64635347c50d";
  obsidianOpRefs = {
    emailRef = "op://Agents/Obsidian/Email";
    passwordRef = "op://Agents/Obsidian/password";
    itemRef = "op://Agents/Obsidian/Security/one-time password";
    encryptionPasswordRef = "op://Agents/Obsidian/Security/Encryption Password";
    tokenFile = "/etc/opnix-token";
  };
  millDocsVaultPath = "/home/emiller/mill-docs";
  millDocsCodingAgentStateDir = "/var/lib/mill-docs-coding-agent";
  millDocsCodingAgentAcpxDir = "${millDocsCodingAgentStateDir}/acpx";
  millDocsCodingAgentRepo = "/var/lib/mill-docs-coding-agent/repo";
  millDocsBuzzGitUrl = "https://millers.communities.buzz.xyz/git/fdb266e13b8a216bcb47132c5451fa4cac6b70730bd6d9952b9609362cc84d4c/mill-docs";
  millDocsGithubGitUrl = "git@github.com:edmundmiller/mill-docs.git";
  millDocsCodingAgent = pkgs.writeShellApplication {
    name = "mill-docs-coding-agent";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.bash
      pkgs.git
      pkgs.git-lfs
      pkgs.gh
      pkgs.nodejs
      pkgs.openssh
      pkgs.my.buzz
    ];
    text = ''
      set -euo pipefail
      state_dir=${lib.escapeShellArg millDocsCodingAgentStateDir}
      repo=${lib.escapeShellArg millDocsCodingAgentRepo}
      export NOSTR_PRIVATE_KEY="$BUZZ_PRIVATE_KEY"
      export GIT_LFS_SKIP_SMUDGE=1
      install -d -m 0700 "$state_dir"

      if [ ! -d "$repo/.git" ]; then
        git -c credential.useHttpPath=true -c credential.helper=${pkgs.my.buzz}/bin/git-credential-nostr clone --origin origin ${lib.escapeShellArg millDocsBuzzGitUrl} "$repo"
      fi
      cd "$repo"
      test -z "$(git status --porcelain)" || {
        echo "dedicated coding-agent checkout is dirty: $repo" >&2
        exit 1
      }
      git remote set-url origin ${lib.escapeShellArg millDocsBuzzGitUrl}
      git config credential.helper ${pkgs.my.buzz}/bin/git-credential-nostr
      git config credential.useHttpPath true
      if git remote get-url github >/dev/null 2>&1; then
        git remote set-url github ${lib.escapeShellArg millDocsGithubGitUrl}
      else
        git remote add github ${lib.escapeShellArg millDocsGithubGitUrl}
      fi
      git fetch origin main
      git fetch github main
      git switch main
      git merge --ff-only origin/main
      unset NOSTR_PRIVATE_KEY BUZZ_PRIVATE_KEY

      cd agents
      if [ ! -f node_modules/.package-lock.json ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then
        npm ci
      fi
      export PATH="/etc/profiles/per-user/emiller/bin:$PATH"
      LINEAR_API_KEY="$(< "$CREDENTIALS_DIRECTORY/linear-api-key")"
      GH_TOKEN="$(< "$CREDENTIALS_DIRECTORY/github-token")"
      OPENAI_API_KEY="$(< "$CREDENTIALS_DIRECTORY/openai-api-key")"
      BUZZ_FEEDBACK_STATUS_SECRET="$(< /home/emiller/.local/share/mill-docs-agents/tailnet-proxy-secret)"
      export LINEAR_API_KEY GH_TOKEN OPENAI_API_KEY BUZZ_FEEDBACK_STATUS_SECRET
      exec node scripts/run-coding-agent-queue.ts --once
    '';
  };
  factoryProductPassStateDir = "/var/lib/factory-product-pass-edmund";
  factoryProductPassSettings = pkgs.writeText "factory-product-pass-settings.json" (
    builtins.toJSON {
      sessionDefaultSettings = {
        model = "claude-opus-5";
        reasoningEffort = "medium";
      };
    }
  );
  factoryProductPassDroid = pkgs.writeShellApplication {
    name = "factory-product-pass-droid";
    runtimeInputs = [ pkgs.bun ];
    text = ''
      export HOME=${lib.escapeShellArg factoryProductPassStateDir}
      export XDG_CACHE_HOME="$HOME/.cache"
      export XDG_CONFIG_HOME="$HOME/.config"
      exec bunx --bun droid@0.186.0 --settings ${factoryProductPassSettings} "$@"
    '';
  };
  factoryProductPassCanary = pkgs.writeShellApplication {
    name = "factory-product-pass-canary";
    runtimeInputs = [
      pkgs.my.acpx
      factoryProductPassDroid
    ];
    text = ''
      exec acpx --agent 'factory-product-pass-droid exec --output-format acp' --cwd /var/empty --deny-all --no-terminal --timeout 120 --format text --verbose exec \
        'Reply exactly FACTORY_ACP_READY followed by your available model. Do not access files, repositories, terminals, or external services.'
    '';
  };
  legacyMillDocsPath = "/home/emiller/sync/mill-docs";
  millDocsDeviceName = "nuc-mill-docs";
  obsidianExcludedFolders = ".git,.beads,.claude,.github,.scripts,.opencode,.pi,.qmd,.tn,.config,.agents,.goose,.hooks,.pytest_cache,node_modules,TaskNotes,OLD_VAULT,.mdbase,.amp,scripts,.trash,.obsidian/plugins-disabled-20260505-160148,.obsidian/plugins-disabled-20260505-162506,.obsidian/plugins-disabled-all-20260505-164607,.obsidian/quarantine-resynced-corrupt-title-files-20260506-082607,.obsidian/quarantine-resynced-corrupt-title-files-20260506-082626,06_Attachments/YouTube,src";
  ob = "${pkgs.my.obsidian-headless}/bin/ob";
  op = "${pkgs._1password-cli}/bin/op";
  qmd = pkgs.writeShellScriptBin "qmd" ''
    export NODE_LLAMA_CPP_GPU=off
    exec ${pkgs.llm-agents.qmd}/bin/qmd "$@"
  '';
  nixPrivateGithub = pkgs.writeShellApplication {
    name = "nix-private-github";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.curl
      pkgs.diffutils
      pkgs.flock
      pkgs.git
      pkgs.gnugrep
      pkgs.gnused
      pkgs.jq
      pkgs.systemd
      config.system.build.nuc-agent-restart-guard
    ];
    text = builtins.readFile ../../bin/nix-private-github;
  };
  millDocsObsidianLoginScript = pkgs.writeShellScript "obsidian-sync-mill-docs-login" ''
    set -euo pipefail
    if ${ob} login 2>&1 | grep -q "Logged in"; then
      echo "Using existing Obsidian Sync session from obsidian-sync.service"
      exit 0
    fi
    echo "Obsidian Sync session not ready yet; start obsidian-sync.service first." >&2
    exit 1
  '';

  millDocsObsidianSetupScript = pkgs.writeShellScript "obsidian-sync-mill-docs-setup" ''
    set -euo pipefail
    if ${ob} sync-list-local 2>/dev/null | grep -q '${millDocsVaultPath}'; then
      echo "mill-docs vault already configured"
      exit 0
    fi
    mkdir -p '${millDocsVaultPath}'
    echo "Running sync-setup for mill-docs..."
    ${ob} sync-setup \
      --vault 'mill-docs' \
      --path '${millDocsVaultPath}' \
      --password "$(${op} read '${obsidianOpRefs.encryptionPasswordRef}')" \
      --device-name '${millDocsDeviceName}'
  '';

  millDocsObsidianConfigScript = pkgs.writeShellScript "obsidian-sync-mill-docs-config" ''
    set -euo pipefail
    ${ob} sync-config \
      --path '${millDocsVaultPath}' \
      --mode bidirectional \
      --device-name '${millDocsDeviceName}' \
      --excluded-folders '${obsidianExcludedFolders}'
  '';

  millDocsObsidianSyncScript = pkgs.writeShellScript "obsidian-sync-mill-docs-start" ''
    set -euo pipefail
    rm -rf '${millDocsVaultPath}/.obsidian/.sync.lock'
    exec ${ob} sync --path '${millDocsVaultPath}' --continuous
  '';

  millDocsGitUnmergedGuardScript = pkgs.writeShellScript "mill-docs-git-unmerged-guard" ''
    set -euo pipefail

    repo="$1"
    if ! unmerged="$(${pkgs.git}/bin/git -C "$repo" ls-files --unmerged)"; then
      echo "could not inspect the git index in $repo" >&2
      exit 2
    fi

    if [ -n "$unmerged" ]; then
      echo "git index has unresolved conflicts in $repo; skipping automated pull to preserve local state" >&2
      ${pkgs.git}/bin/git --no-pager -C "$repo" diff --name-only --diff-filter=U >&2 || true
      exit 75
    fi
  '';

  millDocsGitUntrackedCollisionGuardScript = pkgs.writeShellScript "mill-docs-git-untracked-collision-guard" ''
    set -euo pipefail

    repo="$1"
    upstream="$2"
    identical_paths=()
    conflicting_paths=()

    while IFS= read -r -d "" candidate; do
      if ! ${pkgs.git}/bin/git -C "$repo" cat-file -e "$upstream:$candidate" 2>/dev/null; then
        continue
      fi

      local_blob="$(${pkgs.git}/bin/git -C "$repo" hash-object -- "$candidate")"
      remote_blob="$(${pkgs.git}/bin/git -C "$repo" rev-parse "$upstream:$candidate")"
      if [ "$local_blob" = "$remote_blob" ]; then
        identical_paths+=("$candidate")
      else
        conflicting_paths+=("$candidate")
      fi
    done < <(${pkgs.git}/bin/git -C "$repo" ls-files --others --exclude-standard -z)

    if [ "''${#conflicting_paths[@]}" -ne 0 ]; then
      echo "untracked files differ from their upstream versions; refusing to remove them:" >&2
      for candidate in "''${conflicting_paths[@]}"; do
        printf '  %s\n' "$candidate" >&2
      done
      exit 1
    fi

    for candidate in "''${identical_paths[@]}"; do
      current_blob="$(${pkgs.git}/bin/git -C "$repo" hash-object -- "$candidate")"
      remote_blob="$(${pkgs.git}/bin/git -C "$repo" rev-parse "$upstream:$candidate")"
      if [ "$current_blob" != "$remote_blob" ]; then
        echo "untracked file changed during collision check; refusing to remove it: $candidate" >&2
        exit 1
      fi
    done

    for candidate in "''${identical_paths[@]}"; do
      ${pkgs.coreutils}/bin/rm -- "$repo/$candidate"
      printf 'removed byte-identical untracked upstream collision: %s\n' "$candidate"
    done
  '';

  millDocsGitPullScript = pkgs.writeShellScript "mill-docs-git-pull" ''
    set -euo pipefail

    export PATH=${
      lib.makeBinPath [
        pkgs.git-lfs
        pkgs.openssh
      ]
    }:$PATH

    log_file="$(${pkgs.coreutils}/bin/mktemp)"
    exec > >(${pkgs.coreutils}/bin/tee -a "$log_file") 2>&1

    ping_healthcheck() {
      local url="$1"
      ${pkgs.curl}/bin/curl -fsS -m 10 --retry 5 --data-binary "@$log_file" "$url" >/dev/null || true
    }

    healthcheck_failed=false
    ${pkgs.curl}/bin/curl -fsS -m 10 --retry 5 '${millDocsGitPullHealthcheckPingUrl}/start' >/dev/null || true
    trap 'status=$?; if [ "$status" -eq 0 ] && [ "$healthcheck_failed" = false ]; then ping_healthcheck "${millDocsGitPullHealthcheckPingUrl}"; else ping_healthcheck "${millDocsGitPullHealthcheckPingUrl}/fail"; fi; rm -f "$log_file"; exit "$status"' EXIT

    cd '${millDocsVaultPath}'

    if ! ${pkgs.git}/bin/git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
      echo "${millDocsVaultPath} is not a git repository; skipping"
      exit 0
    fi

    if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ] || [ -f .git/MERGE_HEAD ]; then
      echo "git operation already in progress in ${millDocsVaultPath}; manual intervention required" >&2
      exit 1
    fi

    stop_for_unmerged_index() {
      guard_status=0
      ${millDocsGitUnmergedGuardScript} '${millDocsVaultPath}' || guard_status=$?
      if [ "$guard_status" -eq 0 ]; then
        return
      fi
      if [ "$guard_status" -eq 75 ]; then
        healthcheck_failed=true
        exit 0
      fi
      exit "$guard_status"
    }

    stop_for_local_changes() {
      local_changes="$(${pkgs.git}/bin/git status --porcelain)"
      if [ -n "$local_changes" ]; then
        echo "working tree has local changes; skipping git pull"
        exit 0
      fi
    }

    stop_for_unmerged_index
    stop_for_local_changes

    if ! upstream="$(${pkgs.git}/bin/git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)"; then
      echo "current branch has no upstream; skipping git pull"
      exit 0
    fi

    if ! ${pkgs.git}/bin/git lfs fsck --pointers HEAD; then
      echo "current HEAD contains files that should be Git LFS pointers; refusing to pull" >&2
      exit 1
    fi

    ${pkgs.git}/bin/git fetch --quiet
    ${millDocsGitUntrackedCollisionGuardScript} '${millDocsVaultPath}' "$upstream"
    stop_for_unmerged_index
    stop_for_local_changes
    ${pkgs.git}/bin/git pull --rebase
  '';

in
{

  nixpkgs.overlays = [
    (_final: prev: {
      pythonPackagesExtensions = prev.pythonPackagesExtensions ++ [
        (_pythonFinal: pythonPrev: {
          # ExtractYear(Now()) uses the active zone, not UTC. Keep both Django
          # assertions running during the six-hour New Year gap in Chicago.
          django = pythonPrev.django.overridePythonAttrs (old: {
            postPatch = (old.postPatch or "") + ''
              substituteInPlace tests/field_defaults/tests.py \
                --replace-fail 'timezone.now().year' 'timezone.localdate().year'
            '';
          });
          inline-snapshot = pythonPrev.inline-snapshot.overridePythonAttrs (old: {
            # Nixpkgs' Black version changes the generated documentation snippets.
            # Keep the package's 1,400+ behavioral tests while skipping those fixtures.
            disabledTests = (old.disabledTests or [ ]) ++ [ "test_docs" ];
          });
        })
      ];
    })
  ];

  system.activationScripts = {
    removeLegacyZele = ''
      rm -f /home/emiller/.bun/bin/zele /home/emiller/.cache/npm/bin/zele
    '';

    relocateMillDocsVault = {
      text = ''
        LEGACY_PATH="${legacyMillDocsPath}"
        TARGET_PATH="${millDocsVaultPath}"
        mkdir -p /home/emiller /home/emiller/sync

        if [ -d "$LEGACY_PATH" ] && [ ! -L "$LEGACY_PATH" ] && [ ! -e "$TARGET_PATH" ]; then
          mv "$LEGACY_PATH" "$TARGET_PATH"
        fi

        if [ -e "$TARGET_PATH" ]; then
          if [ -e "$LEGACY_PATH" ] || [ -L "$LEGACY_PATH" ]; then
            if [ ! -L "$LEGACY_PATH" ] || [ "$(readlink -f "$LEGACY_PATH")" != "$TARGET_PATH" ]; then
              rm -rf "$LEGACY_PATH"
            fi
          fi
          ln -sfn "$TARGET_PATH" "$LEGACY_PATH"
          chown -h emiller:users "$LEGACY_PATH"
          chown -R emiller:users "$TARGET_PATH"
        fi
      '';
    };

  };

  # Allow __noChroot derivations for occasional upstream packages that still
  # assume networked builds.
  nix.settings.sandbox = "relaxed";

  # Run terminals as the NUC user; retain the enrolled identity in /var/lib/rex.
  services.rex.enable = true;
  services.rex.user = "emiller";
  services.rex.group = "users";
  services.rex.socketMode = "0600";
  services.rex.tailscale = {
    enable = true;
    hostname = "nuc-rex";
  };

  age.secrets.rex-netrc = {
    owner = "root";
    group = "root";
    mode = "0600";
  };
  nix.settings.netrc-file = config.age.secrets.rex-netrc.path;

  # nix-ld for dynamically linked binaries (e.g. sag TTS)
  programs.nix-ld = {
    enable = true;
    libraries = with pkgs; [
      alsa-lib # libasound.so.2 for sag audio playback
    ];
  };
  home-manager.users.${config.user.name} = {
    # Disable dconf on headless server - no dbus session available
    dconf.enable = false;
    xdg.configFile."pi/server/default/pi.json".source = ../../config/pi/roam.json;
  };

  system.build.nix-private-github = nixPrivateGithub;

  environment.systemPackages = with pkgs; [
    bettyBookPlayer
    wakeMeshify
    nixPrivateGithub
    taskwarrior3
    sqlite
    jq # For agent skills that parse JSON (e.g. homeassistant)
    chromium # Browser automation runtime
    nodejs # Agent/plugin runtime support
    (python3.withPackages (
      ps: with ps; [
        google-api-python-client
        google-auth-oauthlib
        google-auth-httplib2
      ]
    )) # For node-gyp and Scintillate Google Workspace skill deps
    gcc
    gnumake # For node-gyp native compilation
    cmake # For node-llama-cpp (qmd dependency)
    claude-code # CLI backend for local agents
    bun # For pi CLI backend (npm: @mariozechner/pi-coding-agent)
    prek # Agent quality-gate runner used by vault/repo AGENTS instructions
    uv # For vault sync scripts (PEP 723 inline deps)
    home-assistant-cli # hass-cli: agent-friendly HA REST API wrapper
    himalaya # IMAP/SMTP CLI for Fastmail triage by Scintillate/agents
    inputs.nix-steipete-tools.packages.${hostSystem}.sag # TTS runtime support
    rtk # Terminal command output compression
    qmd # thin wrapper around llm-agents.nix qmd forcing CPU mode on this NUC
    my.buzz
    my.codex-acp
    my.pi-roam-server
    my.zele # packaged upstream+patches zele CLI
    factoryProductPassDroid # isolated Factory device-login environment for Edmund
    factoryProductPassCanary # no-tools ACP authentication check for that environment
    my.tnote # packaged TaskNotes CLI; no boot-time mutable checkout/bun install
  ];
  imports = [
    ../_server.nix
    ../_home.nix
    ../shared/disk-health
    inputs.rex.nixosModules.default
    ./hardware-configuration.nix
    ./disko.nix
    ./backups.nix
    ./audiobookshelf.nix
    ./jellyfin.nix
    ./household-handoff.nix
    ./radarr.nix
    ./sonarr.nix
    ./arr-serve.nix
    ./media-integrations.nix
    ./ups.nix
    ./amp-orbs.nix
    ./note4c-voice.nix
    ./_agent-restart-guard.nix
  ];

  # Music Assistant player protocols allocate dynamic ports and require an
  # unrestricted local interface; eno1 is the NUC's private home LAN.
  networking.firewall.trustedInterfaces = [ "eno1" ];

  services.tailscale.serve = {
    enable = true;
    services.mill-docs-agents.endpoints."tcp:443" = "http://127.0.0.1:8788";
  };

  # Tailscale 1.98.8 set-config infers the listener protocol from the backend.
  # Keep HTTPS on the VIP while proxying to plain HTTP on loopback.
  systemd.services.tailscale-serve.serviceConfig.ExecStart = lib.mkForce (
    lib.mapAttrsToList (
      name: service:
      assert builtins.attrNames service.endpoints == [ "tcp:443" ] && service.advertised != false;
      let
        serve = "${lib.getExe config.services.tailscale.package} serve --bg --service=svc:${name} --https=443 ${service.endpoints."tcp:443"}";
      in
      if name == "jellyfin" || builtins.hasAttr name householdApps then
        toString (
          pkgs.writeShellScript "serve-local-${name}" ''
            test ! -e /var/lib/nuc-cutover/${name}-moved || exit 0
            exec ${lib.getExe config.services.tailscale.package} "$@" serve --bg --service=svc:${name} --https=443 ${
              lib.escapeShellArg service.endpoints."tcp:443"
            }
          ''
        )
      else
        serve
    ) config.services.tailscale.serve.services
  );

  # A reboot must not reopen the old library or advertise its stale copy.
  systemd.services.jellyfin.unitConfig.ConditionPathExists = "!/var/lib/nuc-cutover/jellyfin-moved";
  systemd.services.jellyfin-playback-check.unitConfig.ConditionPathExists =
    "!/var/lib/nuc-cutover/jellyfin-moved";
  systemd.services.jellyfin-network-check.unitConfig.ConditionPathExists =
    "!/var/lib/nuc-cutover/jellyfin-moved";

  # Preserve Gatus's local probe while the library runs on nuc-home.
  systemd.sockets.jellyfin-loopback = {
    wantedBy = [ "sockets.target" ];
    unitConfig.ConditionPathExists = "/var/lib/nuc-cutover/jellyfin-moved";
    listenStreams = [ "127.0.0.1:8096" ];
  };
  systemd.services.jellyfin-loopback.serviceConfig = {
    DynamicUser = true;
    ExecStart = "${config.systemd.package}/lib/systemd/systemd-socket-proxyd nuc-home.cinnamon-rooster.ts.net:8096";
  };

  # Roam reads device plugin sources at startup, separately from the owner's pi.json.
  environment.etc."pi/pi.json".text = builtins.toJSON {
    plugins.sources = (lib.importJSON ../../config/pi/roam.json).plugins.sources;
  };

  # Keep Roam available without an interactive login. Radius relays remote sessions.
  systemd.services.pi-roam = {
    description = "Pi Roam workspace server";
    restartTriggers = [ config.environment.etc."pi/pi.json".source ];
    wantedBy = [ "multi-user.target" ];
    after = [
      "network-online.target"
      "home-manager-emiller.service"
    ];
    wants = [ "network-online.target" ];
    environment = {
      HOME = "/home/emiller";
      PATH = lib.mkForce "/etc/profiles/per-user/emiller/bin:/run/current-system/sw/bin";
      # Match pi-roam-browser's Playwright 1.66.1 lookup without downloading a foreign binary.
      PLAYWRIGHT_BROWSERS_PATH = pkgs.linkFarm "roam-browsers" {
        "chromium-1260/chrome-linux64/chrome" = lib.getExe pkgs.chromium;
      };
    };
    serviceConfig = {
      User = "emiller";
      WorkingDirectory = "/home/emiller";
      ExecStart = "${lib.getExe pkgs.my.pi-roam-server} server --host 127.0.0.1 --port 8799";
      Restart = "always";
      RestartSec = "10s";
      UMask = "0077";
      # Startup can print a one-time owner sign-in link.
      StandardOutput = "null";
      StandardError = "null";
    };
  };

  # Amp owns its mutable, self-updating CLI binary and login state. Nix owns
  # the boot-persistent runner process and the directories it serves.
  # Preserve the existing systemd service name for operational continuity.
  systemd.services.amp-nascent-manuscript-runner = {
    description = "Amp runner for NUC repositories and dotfiles";
    wantedBy = [ "multi-user.target" ];
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
    path = [ pkgs.unstable.pixi ];
    environment = {
      HOME = "/home/emiller";
      XDG_CACHE_HOME = "/home/emiller/.cache";
      XDG_CONFIG_HOME = "/home/emiller/.config";
    };
    serviceConfig = {
      Type = "simple";
      User = "emiller";
      Group = "users";
      WorkingDirectory = ampRunnerWorkingDirectory;
      ExecStart = ampNascentManuscriptRunner;
      Restart = "always";
      RestartSec = "10s";
      UMask = "0077";
    };
  };

  # Shared threads use their own account, credentials, and checkouts. Never add
  # this user to wheel or reuse emiller's Amp installation or repository trees.
  users.groups.amp = { };
  users.users.amp = {
    isSystemUser = true;
    group = "amp";
    home = "/var/lib/amp";
    createHome = true;
    homeMode = "0700";
    shell = pkgs.bashInteractive;
  };
  systemd.services.amp-shared-runner = {
    description = "Amp shared workspace runner for NUC";
    wantedBy = [ "multi-user.target" ];
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
    # Bootstrap with the official installer and an independent Amp login first.
    unitConfig.ConditionFileIsExecutable = "/var/lib/amp/.amp/bin/amp";
    path = [
      "/run/current-system/sw"
      pkgs.bashInteractive
      pkgs.coreutils
      pkgs.curl
      pkgs.git
      pkgs.openssh
      pkgs.unstable.pixi
    ];
    environment = {
      HOME = "/var/lib/amp";
      XDG_CACHE_HOME = "/var/lib/amp/.cache";
      XDG_CONFIG_HOME = "/var/lib/amp/.config";
    };
    serviceConfig = {
      Type = "simple";
      User = "amp";
      Group = "amp";
      StateDirectory = "amp";
      StateDirectoryMode = "0700";
      WorkingDirectory = "/var/lib/amp/workspaces";
      ExecStart = "/var/lib/amp/.amp/bin/amp --no-tui --runner-id nuc-shared --share --amp-env --discover-dirs --remote-control-terminal";
      Restart = "always";
      RestartSec = "10s";
      UMask = "0077";
      ProtectHome = true;
      ProtectSystem = "strict";
      PrivateTmp = true;
      NoNewPrivileges = true;
      CapabilityBoundingSet = "";
    };
  };

  # Keep NUC on an LTS kernel for ZFS. nixos-unstable's default
  # linuxPackages currently tracks 7.0.x, where zfs-kernel-2.4.1 is marked
  # broken and blocks evaluation before deploy activation.
  boot.kernelPackages = lib.mkForce pkgs.linuxPackages_6_12;

  # NUC root pool imports cleanly by default; make the upstream default explicit
  # to silence the NixOS ZFS force-import warning.
  boot.zfs.forceImportRoot = false;

  ## Modules
  modules = {
    editors = {
      default = "nvim";
      vim.enable = true;
    };
    hardware = {
      bluetooth.enable = true;
      fs = {
        enable = true;
        zfs.enable = true;
        ssd.enable = true;
      };
    };
    dev = {
      node = {
        enable = true;
        enableGlobally = true;
      };
    };
    shell = {
      # bugwarrior.enable = false;  # Module removed
      amoxide.enable = true;
      agentBrowser.enable = true;
      bypane.enable = true;
      git.enable = true;
      zsh.enable = true;
      displayctl.enable = true;
      herdr.enable = true;
    };
    agents = {
      mcp = {
        enable = true;
        agents.amp = true;
        servers = {
          github.enable = true;
          notion.enable = true;
          snipd.enable = true;
        };
      };
      # Claude's CLI is a backend here; keep its existing permissions/settings.
      claude.pstack.enable = true;
      traces.localArchive = true;
      codex.enable = true;
      opencode.enable = true;
      pi.enable = true;
    };
    services = {
      disk-health = {
        enable = true;
        # Defer the dashboard entry until a guarded Gatus change is supported.
        registry.gatus = null;
      };
      audiobookshelf = {
        enable = true;
        tailscaleService.enable = true;
      };
      agentsview = {
        enable = true;
        tailscaleService.enable = true;
      };
    }
    // {
      containers.enable = true;
      music-assistant = {
        enable = true;
        tailscaleService.enable = true;
      };
      hass = {
        enable = true;
        postgres.enable = true;
        matter.enable = true;
        zbt2.enable = true;
        healthcheck = {
          enable = true;
          tokenFile = config.age.secrets.ha-service-token.path;
          # Retain this existing notice, but alert on new or escalated Repairs.
          expectedWarnings = [ "backup/automatic_backup_failed@2026-04-17T04:28:36.370422+00:00" ];
          # The printer is switched off on purpose.
          expectedOffline = [ "brother" ];
        };
        homebridge.enable = true;
        # ciao includes every interface address in one unsplittable probe.
        # Advertise on the home LAN, not container bridges and tailnet interfaces.
        homebridge.settings.bridge.bind = [ "eno1" ];
        homebridge.tailscaleService.enable = true;
        tailscaleService.enable = true;
        customLovelaceModules = with pkgs.home-assistant-custom-lovelace-modules; [
          mushroom # Modern card collection (light, entity, cover, climate, etc.)
          mini-graph-card # Sparkline graphs for sleep vitals
          mini-media-player # Better media player card
          card-mod # CSS customization
        ];
        extraComponents = [
          "homekit" # Expose HA entities to Apple Home/Siri (HomePods)
          "homekit_controller" # Discover Apple Home devices (Matter/Thread via Apple TV/HomePod)
          "apple_tv" # Apple TV control + remote
          "roomba" # iRobot Roomba vacuum (config-flow: add via UI after deploy)
          "reolink" # Reolink cameras/NVR/Home Hub (config-flow: set up via UI)
          "samsungtv" # Samsung TV integration
          "cast" # Chromecast/Google Cast
          "nanoleaf" # Nanoleaf lights used by HA scenes
          "mobile_app" # HA Companion app (iOS/Android)
          "bluetooth" # BLE device discovery
          "spotify" # Spotify playback control (config-flow: add via UI after deploy)
          "music_assistant" # Music Assistant server/player bridge (config-flow: add via UI after deploy)
          "elevenlabs" # ElevenLabs TTS/STT (config-flow: add API key via UI)
          "google_translate" # Existing TTS config entry requires gtts in the Nix runtime
          # Config-flow integrations: bundle dependencies here; keep credentials in HA.
          "elgato" # Elgato Light, not Stream Deck
          "brother" # Brother Printer over local SNMP
          "busybar"
          "jellyfin"
          "syncthing"
          "laundrify"
          "letpot" # Wi-Fi hydroponic gardens
          "meater"
          "mealie"
          "monarch_money"
          "mullvad" # Reports HA's egress, not the isolated qBittorrent VPN
          "nextdns" # Leave Alchemy-owned profile controls disabled in HA
          "open_router"
          "ourgroceries"
          "iron_os" # Pinecil V2 with Bluetooth and IronOS >= 2.21
          "simplefin"
          "steam_online"
          "tailscale" # Read-only device monitoring, not tailnet connectivity
          "trmnl" # Device status/sleep schedule; content remains Family Ops-owned
          "uptime"
          "wake_on_lan" # Desktop button still needs its verified Ethernet MAC
          "waze_travel_time"
          "withings"
          "zha" # Zigbee Home Automation via ZBT-2 dongle
          "thread" # Thread border router via ZBT-2 dongle
          "otbr" # OpenThread Border Router (ZBT-2 Thread radio)
          "xiaomi_miio" # Xiaomi air purifier (zhimi.airpurifier.mb3 x2)
          "mcp" # MCP client (config-flow: connect Pantry Persona via OAuth)
          "mcp_server" # MCP server (config-flow: add via UI after deploy)
          # Devices set up via local token (manual mode, no cloud).
          # Tokens stored at op://Agents/Xiaomi/{couch,bedroom}_purifier_{ip,token,mac,model}
          # Extractor: https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor
        ];
      };
      gatus = {
        enable = true;
        tailscaleService.enable = true;
        alerting.telegram.enable = false;
        alerting.endpoints = [ "Home Assistant Runtime" ];
        # Family Ops owns this route; the isolated failure/recovery pair passed.
        alerting.email = {
          enable = true;
          url = "https://mill-docs-agents.edmund-a-miller.workers.dev/api/monitoring/gatus-email";
          tokenFile = config.age.secrets.gatus-email-worker.path;
          ingestTokenFile = config.age.secrets.gatus-email-ingest.path;
        };
        alerting.notion = {
          enable = true;
          tokenFile = config.age.secrets.gatus-notion-api.path;
          ingestTokenFile = config.age.secrets.gatus-notion-ingest.path;
          dataSourceId = "e5899731-9190-4f81-b5e0-36ccbc5a5f00";
          evidenceUrl = "https://gatus.cinnamon-rooster.ts.net/";
        };
        healthcheck = {
          enable = true;
          pingUrl = "https://hc-ping.com/a6bbb4df-b118-4262-9881-9939f3ac7e76";
        };
        healthchecks.readonlyApiKeyFile = config.age.secrets.healthchecks-api-key-readonly.path;
      };
      homepage = {
        enable = true;
        tailscaleService.enable = true;
        environmentFile = config.age.secrets.homepage-env.path;
        environmentSecrets = [
          {
            envVar = "HOMEPAGE_VAR_HEALTHCHECKS_API_KEY";
            inherit (config.age.secrets.healthchecks-api-key-readonly) path;
          }
        ];
      };
      homebox = {
        enable = true;
        allowRegistration = false;
        environmentFile = config.age.secrets.homebox-env.path;
        tailscaleService.enable = true;
      };
      jellyfin = {
        enable = true;
        tailscaleService.enable = true;
      };
      lubelogger = {
        enable = true;
        environmentFile = config.age.secrets.lubelogger-env.path;
        tailscaleService.enable = true;
      };
      latitude = {
        enable = true;
        environmentFile = config.age.secrets.latitude-env.path;
      };
      speedtest-tracker = {
        enable = true;
        environmentFile = config.age.secrets.speedtest-tracker-env.path;
        tailscaleService.enable = true;
      };
      sparkyfitness = {
        enable = true;
        environmentFile = config.age.secrets.sparkyfitness-env.path;
        tailscaleService.enable = true;
      };
      prowlarr = {
        enable = true;
        tailscaleService.enable = true;
      };
      qb = {
        enable = true;
        authKeyFile = "/run/agenix/qb-tailscale-auth";
        webuiCredentialsFile = "/run/agenix/qb-webui";
        mullvadExitNode = "us-dal-wg-707.mullvad.ts.net";
      };
      torrential.enable = true;
      radarr = {
        enable = true;
        tailscaleService.enable = true;
      };
      sonarr = {
        enable = true;
        tailscaleService.enable = true;
      };
      deploy-rs.enable = true;
      mosh.enable = true;
      ssh.enable = true;
      syncthing.enable = true;
      tailscale.enable = true;
      ios-install.enable = true;
      obsidian-sync = {
        enable = true;
        mode = "desktop"; # bidirectional — agents edit vault files on NUC
        vaultName = "llm-wiki";
        op = obsidianOpRefs;
        healthcheck = {
          enable = true;
          pingUrl = "https://hc-ping.com/1be68603-d0da-4a8a-9885-0461985d977f";
        };
      };
      vault-sync = {
        enable = false; # TODO: re-enable after creating cubox-api-key.age and snipd-api-key.age
        # cuboxApiKeyFile = config.age.secrets.cubox-api-key.path;
        # snipdApiKeyFile = config.age.secrets.snipd-api-key.path;
      };
      opencode.enable = false;
      open-wearables = {
        enable = true;
        enableFrontend = false;
        appleHealthSync = {
          enable = true;
          pingUrlFile = config.age.secrets.apple-health-sync-ping-url.path;
          # Defer the dashboard entry until a guarded Gatus change is supported.
          registry.gatus = null;
          # Healthchecks v3 read-only identifier, not the ping UUID.
          checkKey = "19f4ca808b54fd419458247cebc93b77d7ab3a4f";
        };
      };

      transmission.enable = false;
    };

    # theme.active = "alucard";
  };

  time.timeZone = "America/Chicago";

  boot.kernel.sysctl."net.ipv4.ip_forward" = 1;
  services.tailscale.extraSetFlags = [
    "--advertise-routes=192.168.1.0/24"
    "--ssh"
  ];
  systemd.tmpfiles.rules = [
    "d /var/lib/amp/workspaces 0700 amp amp -"
    "d ${millDocsVaultPath} 0755 emiller users -"
    "d ${millDocsCodingAgentAcpxDir} 0700 emiller users -"
    "d ${factoryProductPassStateDir} 0700 emiller users -"

  ];

  # Provision these encrypted files before enabling the downloader.
  age.secrets.qb-tailscale-auth = lib.mkIf config.modules.services.qb.enable {
    file = ./secrets/qb/tailscale-auth.age;
    owner = "root";
    group = "root";
    mode = "0400";
  };
  age.secrets.qb-webui = lib.mkIf config.modules.services.qb.enable {
    file = ./secrets/qb/webui.age;
    owner = "root";
    group = "root";
    mode = "0400";
  };

  age.secrets.apple-health-sync-ping-url = {
    owner = "root";
    mode = "0400";
  };

  # Gatus reads local ingest credentials in root ExecStartPre; receivers use
  # systemd LoadCredential. No login user needs decrypted token access.
  age.secrets.gatus-email-ingest = {
    owner = "root";
    group = "root";
    mode = "0400";
  };
  age.secrets.gatus-email-worker = {
    owner = "root";
    group = "root";
    mode = "0400";
  };
  age.secrets.gatus-notion-api = {
    owner = "root";
    group = "root";
    mode = "0400";
  };
  age.secrets.gatus-notion-ingest = {
    owner = "root";
    group = "root";
    mode = "0400";
  };

  age.secrets.buzz-mill-docs-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };

  systemd.services.obsidian-sync-mill-docs = {
    description = "Obsidian Headless Sync (mill-docs)";
    after = [
      "network-online.target"
      "obsidian-sync-op-env.service"
      "obsidian-sync.service"
    ];
    requires = [ "obsidian-sync-op-env.service" ];
    wants = [
      "network-online.target"
      "obsidian-sync.service"
    ];
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      Type = "simple";
      User = "emiller";
      Group = "users";
      ExecStartPre = [
        "${millDocsObsidianLoginScript}"
        "${millDocsObsidianSetupScript}"
        "${millDocsObsidianConfigScript}"
      ];
      ExecStart = "${millDocsObsidianSyncScript}";
      Restart = "on-failure";
      RestartSec = "30s";
      EnvironmentFile = "/run/obsidian-sync-op.env";
      ProtectHome = "read-only";
      ReadWritePaths = [
        millDocsVaultPath
        "/home/emiller/.config/op"
        "/home/emiller/.config/obsidian-headless"
      ];
      NoNewPrivileges = true;
      PrivateTmp = true;
    };
  };

  systemd.services.mill-docs-git-pull = {
    description = "Auto-pull Git changes into mill-docs vault";
    after = [
      "network-online.target"
      "obsidian-sync-mill-docs.service"
    ];
    wants = [
      "network-online.target"
      "obsidian-sync-mill-docs.service"
    ];
    serviceConfig = {
      Type = "oneshot";
      User = "emiller";
      Group = "users";
      WorkingDirectory = millDocsVaultPath;
      ExecStart = "${millDocsGitPullScript}";
      TimeoutStartSec = "2min";
      ProtectHome = "read-only";
      ReadWritePaths = [ millDocsVaultPath ];
      NoNewPrivileges = true;
      PrivateTmp = true;
    };
  };

  systemd.services.mill-docs-coding-agent = {
    description = "Shape MillDocs feedback and hand off verified GitHub PRs";
    after = [
      "network-online.target"
      "opnix-secrets.service"
    ];
    requires = [ "opnix-secrets.service" ];
    wants = [ "network-online.target" ];
    environment = {
      HOME = "/home/emiller";
      XDG_CACHE_HOME = "${millDocsCodingAgentStateDir}/cache";
      NPM_CONFIG_CACHE = "${millDocsCodingAgentStateDir}/cache/npm";
      XDG_DATA_HOME = "${millDocsCodingAgentStateDir}/data";
      XDG_STATE_HOME = "${millDocsCodingAgentStateDir}/state";
      BUZZ_FEEDBACK_STATUS_URL = "https://mill-docs-buzz.edmund-a-miller.workers.dev/channels/buzz/feedback";
      BUZZ_RELAY_URL = "https://millers.communities.buzz.xyz";
    };
    serviceConfig = {
      Type = "oneshot";
      User = "emiller";
      Group = "users";
      StateDirectory = "mill-docs-coding-agent";
      StateDirectoryMode = "0700";
      WorkingDirectory = millDocsCodingAgentStateDir;
      ExecStart = "${millDocsCodingAgent}/bin/mill-docs-coding-agent";
      EnvironmentFile = config.age.secrets.buzz-mill-docs-agent-env.path;
      LoadCredential = [
        "linear-api-key:/var/lib/opnix/secrets/millDocsCodingAgentLinearToken"
        "github-token:/var/lib/opnix/secrets/millDocsCodingAgentGithubToken"
        "openai-api-key:${config.age.secrets.openai-api-key.path}"
      ];
      TimeoutStartSec = "45min";
      UMask = "0077";
      ProtectSystem = "strict";
      ProtectHome = "read-only";
      BindPaths = [ "${millDocsCodingAgentAcpxDir}:/home/emiller/.acpx" ];
      ReadWritePaths = [ millDocsCodingAgentStateDir ];
      NoNewPrivileges = true;
      PrivateTmp = true;
    };
  };

  systemd.timers.mill-docs-coding-agent = {
    description = "Poll the typed MillDocs feedback queue";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "3min";
      OnUnitActiveSec = "5min";
      RandomizedDelaySec = "30s";
      Unit = "mill-docs-coding-agent.service";
    };
  };

  systemd.timers.mill-docs-git-pull = {
    description = "Auto-pull Git changes into mill-docs vault on a short interval";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "1min";
      OnUnitActiveSec = "5min";
      RandomizedDelaySec = "30s";
      Unit = "mill-docs-git-pull.service";
    };
  };

  # Replay Echo on iOS can fail SSH negotiation with newer OpenSSH defaults.
  # Keep modern algorithms while allowing conservative legacy fallbacks.
  services.openssh.settings =
    let
      host_key_algorithms = lib.concatStringsSep "," [
        "ssh-ed25519"
        "ecdsa-sha2-nistp256"
        "ecdsa-sha2-nistp384"
        "ecdsa-sha2-nistp521"
        "rsa-sha2-512"
        "rsa-sha2-256"
        "ssh-rsa"
      ];
      pubkey_accepted_algorithms = lib.concatStringsSep "," [
        "ssh-ed25519"
        "sk-ssh-ed25519@openssh.com"
        "ecdsa-sha2-nistp256"
        "ecdsa-sha2-nistp384"
        "ecdsa-sha2-nistp521"
        "sk-ecdsa-sha2-nistp256@openssh.com"
        "rsa-sha2-512"
        "rsa-sha2-256"
        "ssh-rsa"
      ];
    in
    {
      # Replay Echo / NIOSSH compatibility: avoid bleeding-edge-only defaults
      # that some mobile SSH stacks currently choke on.
      KexAlgorithms = [
        "mlkem768x25519-sha256"
        "sntrup761x25519-sha512"
        "curve25519-sha256"
        "curve25519-sha256@libssh.org"
        "ecdh-sha2-nistp256"
        "ecdh-sha2-nistp384"
        "ecdh-sha2-nistp521"
        "diffie-hellman-group14-sha256"
        "diffie-hellman-group14-sha1"
      ];
      Ciphers = [
        "chacha20-poly1305@openssh.com"
        "aes256-ctr"
        "aes192-ctr"
        "aes128-ctr"
        "aes256-gcm@openssh.com"
        "aes128-gcm@openssh.com"
      ];
      Macs = [
        "hmac-sha2-512"
        "hmac-sha2-256"
        "hmac-sha1"
      ];
      HostKeyAlgorithms = host_key_algorithms;
      PubkeyAcceptedAlgorithms = pubkey_accepted_algorithms;
      PerSourcePenalties = "no";
    };

  # FIXME https://discourse.nixos.org/t/logrotate-config-fails-due-to-missing-group-30000/28501/7
  services.logrotate.checkConfig = false;

  users.users.emiller.hashedPasswordFile = config.age.secrets.emiller_password.path;

  # opnix: 1Password service account token bootstrapped at /etc/opnix-token
  # Bootstrap (one-time): op read "op://Private/xkq3yij62kltcldkmk7qgkq66a/credential" \
  #   | ssh nuc "sudo tee /etc/opnix-token && sudo chmod 640 /etc/opnix-token"
  # The token file is read by OpNix + services that consume 1Password-backed secrets.

  services.onepassword-secrets = {
    enable = true;
    secrets = {
      githubNixToken = {
        reference = "op://Agents/dl3jytukonjoafedy7rqxisiue/token";
      };
      millDocsCodingAgentLinearToken = {
        reference = "op://Agents/Linear Cloudflare Agents API key/credential";
      };
      millDocsCodingAgentGithubToken = {
        reference = "op://Agents/Mill-docs GitHub Personal Access Token/token";
      };
    };
  };

  # Deploy only through the manual, CI-gated workflow or an authorized hey nuc.
  # Inherited periodic upgrades would activate main without that approval gate.
  system.autoUpgrade.enable = lib.mkForce false;

  age = {
    secrets = {
      lubelogger-env.owner = "lubelogger";
      speedtest-tracker-env.owner = "root";
      sparkyfitness-env.owner = "root";
    };
  };

  # systemd.services.znapzend.serviceConfig.User = lib.mkForce "emiller";

  services.znapzend = {
    # FIXME
    enable = false;
    autoCreation = true;
    zetup = {
      "tank/user/home" = {
        plan = "1d=>1h,1m=>1d,1y=>1m";
        recursive = true;
        destinations.local = {
          dataset = "datatank/backup/unas";
          presend = "${pkgs.curl}/bin/curl -m 10 --retry 5 https://hc-ping.com/ccb26fbc-95af-45bb-b4e6-38da23db6893/start";
          postsend = "${pkgs.curl}/bin/curl -m 10 --retry 5 https://hc-ping.com/ccb26fbc-95af-45bb-b4e6-38da23db6893";
        };
      };
    };
  };
}
