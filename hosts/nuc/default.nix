# Go nuc yourself (2026-02-26)
{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:
let
  hostSystem = pkgs.stdenv.hostPlatform.system;
  # Retire the NUC deployment without deleting profile state or credentials.
  # All host-side entry points follow the canonical module's enable switch.
  hermesEnabled = config.modules.services.hermes.enable;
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
  # The overlay exposes one patched Hermes v0.21.0 derivation. Every gateway,
  # cron/oneshot executor, and ACP companion must consume this exact path.
  hermesAgentBase = pkgs.llm-agents."hermes-agent";
  mkCronExecutorHeartbeat =
    profile:
    let
      hermesProfileHome = "/var/lib/hermes-${profile}";
      hermesHome = "/var/lib/hermes-${profile}/.hermes";
      markerTemplate = builtins.toJSON {
        kind = "systemd";
        unit = "hermes-${profile}-cron-tick.timer";
        heartbeat_at = "__HERMES_HEARTBEAT_AT__";
        max_age_seconds = 180;
      };
    in
    pkgs.writeShellScript "hermes-${profile}-cron-executor-heartbeat" ''
      set -eu

      hermes_home="${hermesHome}"
      hermes_profile_home="${hermesProfileHome}"
      marker_dir="$hermes_home/cron"
      marker="$marker_dir/executor.json"
      marker_template='${markerTemplate}'
      heartbeat_at="$(${pkgs.coreutils}/bin/date --iso-8601=seconds)"
      marker_json="''${marker_template/__HERMES_HEARTBEAT_AT__/$heartbeat_at}"

      if [ -L "$hermes_profile_home" ]; then
        echo "refusing symlinked Hermes profile home: $hermes_profile_home" >&2
        exit 1
      fi
      if [ -L "$hermes_home" ]; then
        echo "refusing symlinked Hermes home: $hermes_home" >&2
        exit 1
      fi
      if [ -L "$marker_dir" ]; then
        echo "refusing symlinked cron directory: $marker_dir" >&2
        exit 1
      fi
      ${pkgs.coreutils}/bin/mkdir -p "$marker_dir"
      if [ -d "$marker" ]; then
        echo "refusing to replace executor marker directory: $marker" >&2
        exit 1
      fi
      tmp="$(${pkgs.coreutils}/bin/mktemp "$marker_dir/.executor.json.XXXXXX")"
      trap '${pkgs.coreutils}/bin/rm -f "$tmp"' EXIT
      ${pkgs.coreutils}/bin/printf '%s\n' "$marker_json" > "$tmp"
      ${pkgs.coreutils}/bin/chmod 0600 "$tmp"
      ${pkgs.coreutils}/bin/mv --no-target-directory "$tmp" "$marker"
      trap - EXIT
    '';
  amosburtonCronExecutorHeartbeat = mkCronExecutorHeartbeat "amosburton";
  bettyCronExecutorHeartbeat = mkCronExecutorHeartbeat "betty";
  scintillateCronExecutorHeartbeat = mkCronExecutorHeartbeat "scintillate";
  amosburtonAgentSpec = import (inputs.agents-workspace + /agents/amosburton) { inherit lib; };
  bettyHermesCronExecutor = pkgs.writeShellScript "hermes-betty-cron-executor" ''
    set -eu
    export OP_SERVICE_ACCOUNT_TOKEN="$(${pkgs.coreutils}/bin/cat /etc/opnix-token)"
    exec ${hermesAgentBase}/bin/hermes cron tick
  '';
  bettyDjPython = pkgs.python3.withPackages (ps: [ ps.websockets ]);
  bettyGoodMorningDjHelperText = builtins.readFile bettyAgentSpec.automations.goodMorningDj.helper;
  bettyGoodMorningDjPrompt = builtins.readFile bettyAgentSpec.automations.goodMorningDj.prompt;
  bettyGoodMorningDjHelper = pkgs.writeText "betty-good-morning-dj.py" bettyGoodMorningDjHelperText;
  bettyGoodMorningDjExecutor = pkgs.writeShellScript "betty-hermes-good-morning-dj" ''
    set -eu

    receipt_path="$(${pkgs.coreutils}/bin/mktemp)"
    cleanup() { ${pkgs.coreutils}/bin/rm -f "$receipt_path"; }
    trap cleanup EXIT

    ${bettyDjPython}/bin/python ${bettyGoodMorningDjHelper} prepare

    set +e
    ${hermesAgentBase}/bin/hermes --oneshot ${lib.escapeShellArg bettyGoodMorningDjPrompt} >"$receipt_path" 2>/dev/null
    hermes_status=$?
    set -e

    # hermes --oneshot often SIGABRTs (134) during Py_Finalize after a completed
    # answer. Accept only 0/134 as candidates; receipt + MA queue decide success.
    case "$hermes_status" in
      0|134) ;;
      *)
        echo "betty good-morning-dj: hermes exited $hermes_status" >&2
        exit "$hermes_status"
        ;;
    esac

    ${bettyDjPython}/bin/python ${bettyGoodMorningDjHelper} verify "$receipt_path"
  '';
  bettyAgentSpec = import (inputs.agents-workspace + /agents/betty) { inherit lib; };
  bettyBookPlayer = pkgs.writeShellApplication {
    name = "betty-book-player";
    text = ''
      exec ${bettyDjPython}/bin/python ${bettyAgentSpec.automations.bookPlayer.helper} "$@"
    '';
  };
  wakeMeshify = pkgs.writeShellApplication {
    name = "wake-meshify";
    runtimeInputs = [ pkgs.wakeonlan ];
    text = ''
      exec wakeonlan -i 192.168.1.255 a8:5e:45:51:a2:e0
    '';
  };

  buzzBindings = import (inputs.agents-workspace + /deployments/nuc/buzz-bindings.nix) {
    inherit lib;
  };
  buzzProfiles = builtins.attrNames buzzBindings.profiles;
  buzzBindingNativeProfiles = lib.filter (
    profile: (buzzBindings.profiles.${profile}.transport or null) == "native"
  ) buzzProfiles;
  # Staged rollout selector. The option default is the authoritative final
  # state; a rollout may temporarily reduce it so unselected profiles retain
  # exactly one locked-down ACP response lane.
  buzzNativeRolloutProfiles = config.nuc.hermesBuzzNativeRolloutProfiles;
  buzzNativeProfiles = lib.filter (
    profile: builtins.elem profile buzzNativeRolloutProfiles
  ) buzzBindingNativeProfiles;
  buzzAcpProfiles = lib.filter (profile: !(builtins.elem profile buzzNativeProfiles)) buzzProfiles;
  hermesScintillateApiServerPort = 8642;
  hermesScintillateWebuiPort = 8787;
  hermesScintillateDesktopDashboardPort = 9121;
  hermesScintillateTailscaleServiceName = "hermes";
  hermesSharedStateDir = "/var/lib/hermes";
  hermesSharedHome = "${hermesSharedStateDir}/.hermes";
  hermesTailscaleCli = import ./hermes-tailscale-cli.nix { inherit pkgs; };
  hermesDisplayctlEnvironment = toString (
    pkgs.writeText "hermes-displayctl.env" ''
      DISPLAYCTL_CONFIG=${pkgs.my.displayctl}/share/displayctl/config.json
    ''
  );
  withHermesDisplayctl =
    profile:
    profile
    // {
      extraPackages = [
        pkgs.my.buzz
        pkgs.my.displayctl
        pkgs.himalaya
      ]
      ++ (profile.extraPackages or [ ]);
      environmentFiles = [ hermesDisplayctlEnvironment ] ++ (profile.environmentFiles or [ ]);
    };
  scintillateTerminalInit = pkgs.writeText "scintillate-terminal-init.sh" ''
    export HOME=/var/lib/hermes-scintillate
    export HERMES_HOME=/var/lib/hermes-scintillate/.hermes
    export HERMES_REAL_HOME=/var/lib/hermes-scintillate
  '';
  amosburtonTerminalInit = pkgs.writeText "amosburton-terminal-init.sh" ''
    export HOME=/var/lib/hermes-amosburton
    export HERMES_HOME=/var/lib/hermes-amosburton/.hermes
    export HERMES_REAL_HOME=/var/lib/hermes-amosburton
  '';
  amosburtonHermesConfigOverlay =
    (pkgs.formats.yaml { }).generate "amosburton-hermes-host-overlay.yaml"
      {
        terminal.shell_init_files = [ "${amosburtonTerminalInit}" ];
      };
  hermesSharedProfileNames = [
    "amosburton"
    "anne"
    "betty"
    "finn"
    "orchestrator"
    "scintillate"
  ];
  scintillateWhisperModel = pkgs.fetchurl {
    url = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin";
    hash = "sha256-oDd5yG3zMjB19eeWyyzlAp8A7Ihp7uP9+4l6/jbG0AI=";
  };
  hermesWebuiSourceUnpatched = pkgs.fetchFromGitHub {
    owner = "nesquena";
    repo = "hermes-webui";
    rev = "396d0d0abd5c25ac7d1de8a73f240abb68c7f200";
    hash = "sha256-4EK0aF1zE45iDAJJooqkAy68kGlGitEhCy6q8/XC8RQ=";
  };
  hermesWebuiSource = pkgs.runCommand "hermes-webui-source-patched" { } ''
    cp -R ${hermesWebuiSourceUnpatched} $out
    chmod -R u+w $out
    OUT=$out ${pkgs.python3}/bin/python - <<'PY'
    import os
    from pathlib import Path

    path = Path(os.environ['OUT']) / 'api/profiles.py'
    text = path.read_text(encoding='utf-8')
    import re

    new = '\n'.join([
        '    # The NUC deployment aggregates independently managed Hermes roots into',
        '    # this WebUI via symlinks under $HERMES_BASE_HOME/profiles. The profile',
        '    # name is already strictly validated above, so avoid resolving the final',
        '    # symlink target before the containment check; otherwise legitimate',
        '    # symlinked profiles are rejected for living outside the base directory.',
        '    return profiles_root / name',
    ])
    text, count = re.subn(
        r"(?m)^    candidate = \(profiles_root / name\)\.resolve\(\)\n^    candidate\.relative_to\(profiles_root\)\n^    return candidate",
        new,
        text,
        count=1,
    )
    if count != 1:
        raise SystemExit('expected profile symlink containment block not found')
    path.write_text(text, encoding='utf-8')
    PY
  '';

  hermesWebuiPython = pkgs.python313.withPackages (ps: [
    ps.cryptography
    ps.httpx
    ps.python-dotenv
    ps.pyyaml
    ps.requests
    ps.websockets
  ]);
  hermesPythonSitePackages = "${hermesAgentBase}/${pkgs.python3.sitePackages}";
  tailnet = "cinnamon-rooster.ts.net";
  millDocsGitPullHealthcheckPingUrl = "https://hc-ping.com/1a661f7e-cf0c-4a67-9343-64635347c50d";
  # Telegram routing topology for this host:
  # - "hermes" => current/live mode; Hermes owns all Telegram on the current bot token
  # - "split"  => prepared future split; the shared bot keeps family/group traffic,
  #                while Hermes owns Scintillate DM on a dedicated Telegram bot token

  # Binding runtime controls whether the shared Telegram bindings keep the
  # Scintillate DM binding. Leave this at "hermes" for both current mode and
  # split mode so family/group routing stays separate while Hermes owns
  # Scintillate DM.
  telegramBindingRuntime = "hermes";
  telegramBindingsModule =
    let
      telegramBindingsPath = inputs.agents-workspace + /deployments/nuc/telegram-bindings.nix;
    in
    import telegramBindingsPath;
  telegramBindings = telegramBindingsModule (
    {
      inherit lib;
    }
    //
      lib.optionalAttrs
        (builtins.hasAttr "agentGatewayRuntime" (builtins.functionArgs telegramBindingsModule))
        {
          agentGatewayRuntime = telegramBindingRuntime;
        }
    //
      lib.optionalAttrs
        (
          !(builtins.hasAttr "agentGatewayRuntime" (builtins.functionArgs telegramBindingsModule))
          && builtins.hasAttr "telegramRuntime" (builtins.functionArgs telegramBindingsModule)
        )
        {
          telegramRuntime = telegramBindingRuntime;
        }
  );
  linearTokenFile = "/home/emiller/.local/state/hermes-linear/token";
  mkAgentSecret = envVar: secretName: {
    inherit envVar;
    inherit (config.age.secrets.${secretName}) path;
  };
  hermesProviderSecrets = [
    (mkAgentSecret "AGENTMAIL_API_KEY" "agentmail-api-key")
    (mkAgentSecret "ANTHROPIC_API_KEY" "anthropic-api-key")
    (mkAgentSecret "ELEVENLABS_API_KEY" "elevenlabs-api-key")
    (mkAgentSecret "GEMINI_API_KEY" "gemini-api-key")
    (mkAgentSecret "FIREWORKS_API_KEY" "fireworks-api-key")
    (mkAgentSecret "HA_TOKEN" "ha-hermes-token")
    (mkAgentSecret "HASS_TOKEN" "ha-hermes-token")
    (mkAgentSecret "KILOCODE_API_KEY" "kilocode-api-key")
    (mkAgentSecret "OPENAI_API_KEY" "openai-api-key")
    (mkAgentSecret "OPENROUTER_API_KEY" "openrouter-api-key")
    (mkAgentSecret "PERPLEXITY_API_KEY" "perplexity-api-key")
  ];
  hermesAmosburtonSecrets = hermesProviderSecrets ++ [
    {
      envVar = "LINEAR_API_KEY";
      path = "/var/lib/opnix/secrets/amosburtonLinearApiKey";
    }
    {
      envVar = "HERMES_MCP_BEARER_TOKEN_LINEAR";
      path = "/var/lib/opnix/secrets/amosburtonLinearApiKey";
    }
  ];
  hermesAmosburtonSecretsMaterializeText = ''
    ENV_DIR="/run/hermes-amosburton-env"
    ENV_FILE="$ENV_DIR/secrets.env"

    mkdir -p "$ENV_DIR"
    : > "$ENV_FILE"
    chmod 600 "$ENV_FILE"
    chown emiller:users "$ENV_FILE"

    printf 'HERMES_HONCHO_HOST=%s\n' "amosburton" >> "$ENV_FILE"

    ${lib.concatMapStringsSep "\n" (secret: ''
      if [ -f ${lib.escapeShellArg (toString secret.path)} ]; then
        secret_value="$(< ${lib.escapeShellArg (toString secret.path)})"
        printf '%s=%s\n' ${lib.escapeShellArg secret.envVar} "$secret_value" >> "$ENV_FILE"
      fi
    '') hermesAmosburtonSecrets}
  '';
  hermesAmosburtonSecretsMaterialize = pkgs.writeShellScript "hermes-amosburton-secrets-materialize" hermesAmosburtonSecretsMaterializeText;
  hermesScintillateSecrets = hermesProviderSecrets ++ [
    (mkAgentSecret "HONCHO_API_KEY" "hermes-scintillate-honcho-api-key")
    (mkAgentSecret "HERMES_DASHBOARD_BASIC_AUTH_PASSWORD" "hermes-scintillate-dashboard-password")
    (mkAgentSecret "HERMES_DASHBOARD_BASIC_AUTH_SECRET" "hermes-scintillate-dashboard-session-secret")
    (mkAgentSecret "EMAIL_PASSWORD" "agentmail-api-key")
    {
      envVar = "LINEAR_API_KEY";
      path = linearTokenFile;
    }
    {
      envVar = "FIRECRAWL_API_KEY";
      inherit (config.age.secrets.scintillate-firecrawl-api) path;
    }
  ];
  # Betty does not currently own a Telegram surface. Do not inject
  # Scintillate's bot token here: two Hermes gateways polling the same
  # Telegram bot produce getUpdates conflicts and make Scintillate flaky.
  hermesBettySecrets = hermesProviderSecrets ++ [
    (mkAgentSecret "HONCHO_API_KEY" "hermes-betty-honcho-api-key")
    (mkAgentSecret "HERMES_MCP_BEARER_TOKEN_PANTRY_PERSONA" "hermes-betty-pantry-persona-api-key")
  ];
  hermesBetty1PasswordReferences = {
    inherit (bettyAgentSpec.hermes.dotenvReferences)
      HERMES_SPOTIFY_CLIENT_ID
      ;
    HERMES_MCP_BEARER_TOKEN_LINEAR = bettyAgentSpec.hermes.mcpBearerTokenReferences.linear;
  };
  hermesAnneSecrets = hermesProviderSecrets ++ [
    (mkAgentSecret "HONCHO_API_KEY" "hermes-anne-honcho-api-key")
    {
      envVar = "FIRECRAWL_API_KEY";
      inherit (config.age.secrets.anne-firecrawl-api) path;
    }
  ];
  hermesOrchestratorSecrets = hermesProviderSecrets ++ [
    (mkAgentSecret "HONCHO_API_KEY" "hermes-scintillate-honcho-api-key")
  ];
  hermesSecretSets = {
    amosburton = hermesAmosburtonSecrets;
    anne = hermesAnneSecrets;
    betty = hermesBettySecrets;
    orchestrator = hermesOrchestratorSecrets;
    scintillate = hermesScintillateSecrets;
  };
  hermesSecretEnvOwners =
    envVar:
    builtins.attrNames (
      lib.filterAttrs (
        _profile: secrets: builtins.any (secret: secret.envVar == envVar) secrets
      ) hermesSecretSets
    );
  hermesTelegramBotTokenOwners = hermesSecretEnvOwners "TELEGRAM_BOT_TOKEN";
  hermesEmailPasswordOwners = hermesSecretEnvOwners "EMAIL_PASSWORD";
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
  buzzMillDocsOwnerPubkey = buzzBindings.identities.edmund.pubkey;
  buzzChannelId = channel: buzzBindings.channels.${channel}.id;
  buzzChannelIds = channels: lib.concatStringsSep "," (map buzzChannelId channels);
  mkBuzzNativeSettings =
    profile:
    let
      binding = buzzBindings.profiles.${profile};
      modeFor = channel: binding.channelSubscriptions.${channel} or "mentions";
      allowedUsers = [
        buzzBindings.identities.edmund.pubkey
      ]
      ++ lib.optional (binding.respondTo == "allowlist") buzzBindings.moniPubkey;
    in
    {
      gateway.platforms = {
        buzz = {
          enabled = true;
          typing_indicator = true;
          extra = {
            relay_url = "https://millers.communities.buzz.xyz";
            cli_path = "${pkgs.my.buzz}/bin/buzz";
            channels = map buzzChannelId binding.channels;
            home_channel = buzzChannelId binding.home;
            allowed_users = allowedUsers;
            require_mention = true;
            allow_all_users = false;
            transport = "auto";
            reply_in_thread = true;
            working_reaction = "⚙️";
            channel_subscriptions = builtins.listToAttrs (
              map (channel: {
                name = buzzChannelId channel;
                value = modeFor channel;
              }) binding.channels
            );
          };
        };
      };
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
  mkBuzzCronEnvironment =
    profile:
    let
      binding = buzzBindings.profiles.${profile};
    in
    {
      BUZZ_RELAY_URL = "https://millers.communities.buzz.xyz";
      BUZZ_CHANNELS = buzzChannelIds binding.channels;
      BUZZ_HOME_CHANNEL = buzzChannelId binding.home;
      BUZZ_CLI_PATH = "${pkgs.my.buzz}/bin/buzz";
    };
  mkBuzzAcpService =
    profile:
    let
      stateDir = "/var/lib/hermes-${profile}";
      workspaceDir = "${stateDir}/workspace";
      profileConfig = config.services.hermes-agent.profiles.${profile};
      buzzProfile = buzzBindings.profiles.${profile};
      buzzSubscriptionConfig = pkgs.writeText "buzz-acp-${profile}.toml" (
        lib.concatMapStringsSep "\n" (
          channel:
          let
            mode = buzzProfile.channelSubscriptions.${channel} or "mentions";
            kinds =
              if buzzBindings.channels.${channel}.type == "forum" then
                "9, 46010, 40007, 45001, 45003"
              else
                "9, 46010, 40007";
          in
          ''
            [[rules]]
            name = "${profile}-${channel}"
            channels = ["${buzzChannelId channel}"]
            kinds = [${kinds}]
            require_mention = ${if mode == "mentions" then "true" else "false"}
          ''
        ) buzzProfile.channels
      );
      allowMoni = buzzProfile.respondTo == "allowlist";
      mountSources = builtins.attrNames profileConfig.hostPathMounts;
      translateContainerPath =
        value:
        let
          mountCandidate =
            if lib.hasPrefix "/home/hermes/" value then lib.removePrefix "/home/hermes" value else value;
          mountValue = lib.foldl' (
            resolved: source:
            let
              target = profileConfig.hostPathMounts.${source};
            in
            if resolved == target || lib.hasPrefix "${target}/" resolved then
              source + lib.removePrefix target resolved
            else
              resolved
          ) mountCandidate mountSources;
        in
        if mountValue != mountCandidate then
          mountValue
        else if value == "/data" || lib.hasPrefix "/data/" value then
          stateDir + lib.removePrefix "/data" value
        else if value == "/home/hermes" || lib.hasPrefix "/home/hermes/" value then
          "${stateDir}/home" + lib.removePrefix "/home/hermes" value
        else
          value;
      hostPathEnvironment = lib.mapAttrs (_name: translateContainerPath) profileConfig.environment;
    in
    {
      description = "Buzz Hermes community runtime for ${profile}";
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
      wantedBy = [ "multi-user.target" ];
      path = [
        config.services.hermes-agent.package
        pkgs.bashInteractive
        pkgs.coreutils
        pkgs.git
        pkgs.my.buzz
        pkgs.openssh
      ]
      ++ profileConfig.extraPackages;
      environment =
        hostPathEnvironment
        // {
          HOME = stateDir;
          HERMES_HOME = "${stateDir}/.hermes";
          HERMES_REAL_HOME = stateDir;
          HERMES_PROFILE = profile;
          MESSAGING_CWD = workspaceDir;
          TERMINAL_HOME_MODE = "real";
          NO_BROWSER = "1";
          BUZZ_RELAY_URL = "wss://millers.communities.buzz.xyz";
          BUZZ_ACP_AGENT_OWNER = buzzMillDocsOwnerPubkey;
          BUZZ_ACP_AGENT_COMMAND = "${config.services.hermes-agent.package}/bin/hermes";
          BUZZ_ACP_AGENT_ARGS = "acp";
          BUZZ_ACP_AGENTS = "1";
          BUZZ_ACP_LAZY_POOL = "true";
          # buzz-acp auto-selects allow_once for permission requests. During
          # the short staged fallback, force the agent into a non-prompting
          # deny mode so it cannot bypass the fleet's native smart approvals.
          BUZZ_ACP_PERMISSION_MODE = "dont-ask";
          BUZZ_ACP_SUBSCRIBE = "config";
          BUZZ_ACP_CONFIG = buzzSubscriptionConfig;
          BUZZ_HOME_CHANNEL = buzzChannelId buzzProfile.home;
          BUZZ_ACP_RESPOND_TO = buzzProfile.respondTo;
          BUZZ_ACP_ALLOWED_RESPOND_TO = if allowMoni then "owner-only,allowlist" else "owner-only";
          BUZZ_ACP_HEARTBEAT_INTERVAL = "0";
          BUZZ_ACP_MEMORY = "false";
        }
        // lib.optionalAttrs allowMoni {
          BUZZ_ACP_RESPOND_TO_ALLOWLIST = buzzBindings.moniPubkey;
        };
      serviceConfig = {
        Type = "simple";
        User = "emiller";
        Group = "users";
        WorkingDirectory = workspaceDir;
        EnvironmentFile = profileConfig.environmentFiles;
        ExecStart = "${pkgs.my.buzz}/bin/buzz-acp";
        Restart = "always";
        RestartSec = "10s";
        UMask = "0077";
        ProtectSystem = "strict";
        ProtectHome = "tmpfs";
        BindPaths = lib.unique ([ stateDir ] ++ mountSources);
        InaccessiblePaths = [
          "-/run/docker.sock"
          "-/run/podman/podman.sock"
        ];
        NoNewPrivileges = true;
        PrivateTmp = true;
        PrivateDevices = true;
        CapabilityBoundingSet = "";
        LockPersonality = true;
        ProtectClock = true;
        ProtectControlGroups = true;
        ProtectHostname = true;
        ProtectKernelLogs = true;
        ProtectKernelModules = true;
        ProtectKernelTunables = true;
        RestrictAddressFamilies = [
          "AF_UNIX"
          "AF_INET"
          "AF_INET6"
        ];
        RestrictRealtime = true;
        RestrictSUIDSGID = true;
        SystemCallArchitectures = "native";
      };
    };
  mkBuzzPresenceService =
    profile:
    let
      binding = buzzBindings.profiles.${profile};
      gatewayUnit = "hermes-gateway-${profile}.service";
    in
    {
      description = "Buzz presence publisher for ${profile}";
      wantedBy = [ "multi-user.target" ];
      after = [
        gatewayUnit
        "network-online.target"
      ];
      wants = [ "network-online.target" ];
      requires = [ gatewayUnit ];
      bindsTo = [ gatewayUnit ];
      partOf = [ gatewayUnit ];
      environment = {
        HOME = "/var/empty";
        NO_BROWSER = "1";
        BUZZ_RELAY_URL = "wss://millers.communities.buzz.xyz";
        BUZZ_ACP_AGENT_OWNER = buzzMillDocsOwnerPubkey;
        BUZZ_ACP_AGENT_COMMAND = "${pkgs.coreutils}/bin/false";
        BUZZ_ACP_AGENTS = "1";
        BUZZ_ACP_CHANNELS = buzzChannelIds binding.channels;
        BUZZ_ACP_HEARTBEAT_INTERVAL = "0";
        BUZZ_ACP_LAZY_POOL = "true";
        BUZZ_ACP_NO_BASE_PROMPT = "true";
        BUZZ_ACP_NO_MEMORY = "true";
        BUZZ_ACP_NO_TYPING = "true";
        BUZZ_ACP_RESPOND_TO = "nobody";
        BUZZ_ACP_TURN_LIVENESS_SECS = "0";
      };
      serviceConfig = {
        Type = "simple";
        User = "emiller";
        Group = "users";
        EnvironmentFile = [ config.age.secrets."buzz-hermes-${profile}-agent-env".path ];
        ExecStart = "${pkgs.my.buzz}/bin/buzz-acp";
        Restart = "always";
        RestartSec = "10s";
        UMask = "0077";
        ProtectSystem = "strict";
        ProtectHome = true;
        NoNewPrivileges = true;
        PrivateTmp = true;
        PrivateDevices = true;
        CapabilityBoundingSet = "";
        LockPersonality = true;
        ProtectClock = true;
        ProtectControlGroups = true;
        ProtectHostname = true;
        ProtectKernelLogs = true;
        ProtectKernelModules = true;
        ProtectKernelTunables = true;
        RestrictAddressFamilies = [
          "AF_UNIX"
          "AF_INET"
          "AF_INET6"
        ];
        RestrictRealtime = true;
        RestrictSUIDSGID = true;
        SystemCallArchitectures = "native";
      };
    };
  mkNativeGatewayStateCleanup =
    profile:
    pkgs.writeShellScript "hermes-${profile}-native-state-cleanup" ''
      set -eu
      gateway_state=/var/lib/hermes-${profile}/.hermes/gateway_state.json
      if [ ! -f "$gateway_state" ]; then
        exit 0
      fi

      ${pkgs.python3}/bin/python3 - "$gateway_state" <<'PY'
      import json
      import pathlib
      import sys

      path = pathlib.Path(sys.argv[1])
      state = json.loads(path.read_text(encoding="utf-8"))
      platforms = state.get("platforms")
      if isinstance(platforms, dict) and platforms.pop("telegram", None) is not None:
          path.write_text(json.dumps(state, separators=(",", ":")) + "\n", encoding="utf-8")
      PY
    '';
  legacyMillDocsPath = "/home/emiller/sync/mill-docs";
  millDocsDeviceName = "nuc-mill-docs";
  obsidianExcludedFolders = ".git,.beads,.claude,.github,.scripts,.opencode,.pi,.qmd,.tn,.config,.agents,.goose,.hooks,.pytest_cache,node_modules,TaskNotes,OLD_VAULT,.mdbase,.amp,scripts,.trash,.obsidian/plugins-disabled-20260505-160148,.obsidian/plugins-disabled-20260505-162506,.obsidian/plugins-disabled-all-20260505-164607,.obsidian/quarantine-resynced-corrupt-title-files-20260506-082607,.obsidian/quarantine-resynced-corrupt-title-files-20260506-082626,06_Attachments/YouTube,src";
  ob = "${pkgs.my.obsidian-headless}/bin/ob";
  op = "${pkgs._1password-cli}/bin/op";
  tnoteBaseRepo = "/home/emiller/src/personal/tnote";
  qmd = pkgs.writeShellScriptBin "qmd" ''
    export NODE_LLAMA_CPP_GPU=off
    exec ${pkgs.llm-agents.qmd}/bin/qmd "$@"
  '';
  nixPrivateGithub = pkgs.writeShellApplication {
    name = "nix-private-github";
    runtimeInputs = [
      pkgs.coreutils
      pkgs.flock
      pkgs.git
    ];
    text = builtins.readFile ../../bin/nix-private-github;
  };
  himalayaFastmailSetupScript = pkgs.writeShellScript "hermes-scintillate-himalaya-fastmail-setup" ''
    set -euo pipefail

    op_token_file=/etc/opnix-token
    fastmail_item_ref=op://modfd4uzewmj55sff7jl6ihlzi/bvzeosvsl3jw2pinm3pq4ykpym
    config_dir=/var/lib/hermes-scintillate/home/.config/himalaya
    config_file="$config_dir/config.toml"
    password_dest="$config_dir/fastmail-app-password"

    test -s "$op_token_file"

    install -d -o emiller -g users -m 0700 "$config_dir"

    export HOME=/var/lib/hermes-scintillate/home
    export XDG_CONFIG_HOME=/var/lib/hermes-scintillate/home/.config
    export OP_SERVICE_ACCOUNT_TOKEN="$(cat "$op_token_file")"
    if ! email="$(${op} read "$fastmail_item_ref/username" | ${pkgs.coreutils}/bin/tr -d '\r\n')" \
      || ! password="$(${op} read "$fastmail_item_ref/password")"; then
      unset OP_SERVICE_ACCOUNT_TOKEN
      if test -s "$config_file" && test -s "$password_dest"; then
        echo "warning: unable to refresh Fastmail credentials; reusing materialized Himalaya config" >&2
        exit 0
      fi
      echo "Fastmail credentials are unavailable and no materialized Himalaya config exists" >&2
      exit 1
    fi

    printf '%s' "$password" | install -o emiller -g users -m 0600 /dev/stdin "$password_dest"
    unset password OP_SERVICE_ACCOUNT_TOKEN
    tmp_file="$config_file.tmp.$$"
    cat > "$tmp_file" <<EOF
    [accounts.fastmail]
    default = true
    email = "$email"

    folder.aliases.inbox = "INBOX"
    folder.aliases.sent = "Sent"
    folder.aliases.drafts = "Drafts"
    folder.aliases.trash = "Trash"
    folder.aliases.archive = "Archive"

    backend.type = "imap"
    backend.host = "imap.fastmail.com"
    backend.port = 993
    backend.login = "$email"
    backend.auth.type = "password"
    backend.auth.cmd = "cat /home/hermes/.config/himalaya/fastmail-app-password"

    message.send.backend.type = "smtp"
    message.send.backend.host = "smtp.fastmail.com"
    message.send.backend.port = 465
    message.send.backend.login = "$email"
    message.send.backend.auth.type = "password"
    message.send.backend.auth.cmd = "cat /home/hermes/.config/himalaya/fastmail-app-password"
    EOF

    install -o emiller -g users -m 0600 "$tmp_file" "$config_file"
    rm -f "$tmp_file"
  '';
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
  assertions = telegramBindings.assertions ++ [
    {
      assertion = hermesTelegramBotTokenOwners == [ ];
      message = ''
        No NUC Hermes profile may receive TELEGRAM_BOT_TOKEN.
        Current owners: ${lib.concatStringsSep ", " hermesTelegramBotTokenOwners}
        Do not share one Telegram bot token across Hermes profiles; duplicate getUpdates polling breaks Telegram delivery.
      '';
    }
    {
      assertion = hermesEmailPasswordOwners == [ "scintillate" ];
      message = "Scintillate must retain its encrypted AgentMail credential after Telegram removal.";
    }
    {
      assertion =
        let
          sorted = values: lib.sort builtins.lessThan values;
          selectorUnique = lib.unique buzzNativeRolloutProfiles;
          expectedPublic = sorted buzzProfiles;
          selectedNative = sorted buzzNativeProfiles;
          selectedAcp = sorted buzzAcpProfiles;
        in
        builtins.length selectorUnique == builtins.length buzzNativeRolloutProfiles
        && lib.all (profile: builtins.elem profile buzzProfiles) buzzNativeRolloutProfiles
        && !(builtins.elem "orchestrator" buzzNativeRolloutProfiles)
        && sorted buzzBindingNativeProfiles == expectedPublic
        && builtins.length (lib.intersectLists selectedNative selectedAcp) == 0
        && sorted (selectedNative ++ selectedAcp) == expectedPublic;
      message = ''
        Buzz rollout selector must be a unique subset of native public bindings.
        Native and staged ACP lanes must be disjoint and cover every public
        binding exactly once; Orchestrator cannot be selected.
      '';
    }
  ];

  nixpkgs.overlays = [
    (_final: prev: {
      pythonPackagesExtensions = prev.pythonPackagesExtensions ++ [
        (_pythonFinal: pythonPrev: {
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

    # The upstream hermes-agent module declares a dep on setupSecrets
    # (sops-nix convention) but we use agenix. Provide a no-op stub.
    setupSecrets = {
      text = ""; # no-op: agenix handles secrets via agenixInstall
      deps = [ ];
    };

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

    bootstrapLinearToken = lib.mkIf hermesEnabled {
      text = ''
        TOKEN_FILE="/home/emiller/.local/state/hermes-linear/token"
        if [ ! -s "$TOKEN_FILE" ]; then
          mkdir -p "$(dirname "$TOKEN_FILE")"
          cp /run/agenix/linear-api-token "$TOKEN_FILE"
          chmod 600 "$TOKEN_FILE"
          chown -R emiller:users "$(dirname "$TOKEN_FILE")"
        fi
      '';
      deps = [
        "agenixInstall"
        "agenixChown"
      ];
    };

    hermesSharedProfilesAggregate = lib.mkIf hermesEnabled {
      deps = [ "canonical-hermes-profiles-materialize" ];
      text = ''
        SHARED_HOME=${lib.escapeShellArg hermesSharedHome}
        install -d -o emiller -g users -m 0750 "$SHARED_HOME" "$SHARED_HOME/profiles"
        ${pkgs.findutils}/bin/find "$SHARED_HOME/profiles" -mindepth 1 -maxdepth 1 -type l -delete

        if [ ! -f "$SHARED_HOME/profile.yaml" ]; then
          printf '%s\n' \
            'name: default' \
            'visible: false' \
            'role: shared-base' \
            > "$SHARED_HOME/profile.yaml"
          chown emiller:users "$SHARED_HOME/profile.yaml"
          chmod 0640 "$SHARED_HOME/profile.yaml"
        fi

        ${lib.concatMapStringsSep "\n" (profile: ''
          profile_home=${lib.escapeShellArg "/var/lib/hermes-${profile}/.hermes"}
          aggregate_link="$SHARED_HOME/profiles/${profile}"
          if [ -d "$profile_home" ] && [ ! -e "$aggregate_link" ]; then
            ln -s "$profile_home" "$aggregate_link"
            chown -h emiller:users "$aggregate_link"
          fi
        '') hermesSharedProfileNames}

        if ls "$SHARED_HOME"/kanban.db* >/dev/null 2>&1; then
          chown emiller:users "$SHARED_HOME"/kanban.db* || true
        fi
      '';
    };

    hermesAmosburtonSecretsMaterialize = lib.mkIf hermesEnabled {
      deps = [
        "agenixInstall"
        "agenixChown"
      ];
      text = hermesAmosburtonSecretsMaterializeText;
    };

    hermesScintillateSecretsMaterialize = lib.mkIf hermesEnabled {
      deps = [
        "agenixInstall"
        "agenixChown"
      ];
      text = ''
        ENV_DIR="/run/hermes-scintillate-env"
        ENV_FILE="$ENV_DIR/secrets.env"
        HERMES_ENV_HOME="/var/lib/hermes-scintillate/.hermes"
        HERMES_VOICE_MODE_FILE="$HERMES_ENV_HOME/gateway_voice_mode.json"

        mkdir -p "$ENV_DIR"
        : > "$ENV_FILE"
        chmod 600 "$ENV_FILE"

        printf 'HERMES_HONCHO_HOST=%s\n' "scintillate" >> "$ENV_FILE"
        printf 'API_SERVER_ENABLED=%s\n' "true" >> "$ENV_FILE"
        printf 'API_SERVER_HOST=%s\n' "0.0.0.0" >> "$ENV_FILE"
        printf 'API_SERVER_PORT=%s\n' "${toString hermesScintillateApiServerPort}" >> "$ENV_FILE"
        printf 'API_SERVER_CORS_ORIGINS=%s\n' "app://hermes-desktop,http://localhost:3000,http://127.0.0.1:3000,https://${hermesScintillateTailscaleServiceName}.${tailnet}" >> "$ENV_FILE"
        if [ -f ${lib.escapeShellArg (toString config.age.secrets.hermes-scintillate-api-server-key.path)} ]; then
          api_server_key="$(< ${lib.escapeShellArg (toString config.age.secrets.hermes-scintillate-api-server-key.path)})"
          printf 'API_SERVER_KEY=%s\n' "$api_server_key" >> "$ENV_FILE"
          unset api_server_key
        fi

        ${lib.concatMapStringsSep "\n" (secret: ''
          if [ -f ${lib.escapeShellArg (toString secret.path)} ]; then
            secret_value="$(< ${lib.escapeShellArg (toString secret.path)})"
            printf '%s=%s\n' ${lib.escapeShellArg secret.envVar} "$secret_value" >> "$ENV_FILE"
          fi
        '') hermesScintillateSecrets}
        ${pkgs.python3}/bin/python - "$HERMES_VOICE_MODE_FILE" <<'PY'
        import json
        import pathlib
        import sys

        path = pathlib.Path(sys.argv[1])
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8")) or {}
            except Exception:
                data = {}
        data.pop("8357890648", None)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        PY
        chown emiller:users "$HERMES_VOICE_MODE_FILE"
        chmod 600 "$HERMES_VOICE_MODE_FILE"
      '';
    };

    hermesAnneSecretsMaterialize = lib.mkIf hermesEnabled {
      deps = [
        "agenixInstall"
        "agenixChown"
      ];
      text = ''
        ANNE_STATE_DIR="/var/lib/hermes-anne"
        ENV_DIR="/run/hermes-anne-env"
        ENV_FILE="$ENV_DIR/secrets.env"
        HERMES_ENV_HOME="$ANNE_STATE_DIR/.hermes"

        install -d -o emiller -g users -m 0750 \
          "$ANNE_STATE_DIR" \
          "$ANNE_STATE_DIR/.codex" \
          "$ANNE_STATE_DIR/.local" \
          "$ANNE_STATE_DIR/.local/state" \
          "$ANNE_STATE_DIR/.local/state/hermes" \
          "$ANNE_STATE_DIR/.local/state/hermes/gateway-locks" \
          "$HERMES_ENV_HOME" \
          "$HERMES_ENV_HOME/.codex" \
          "$HERMES_ENV_HOME/workspace" \
          "$HERMES_ENV_HOME/workspace/repos"

        ln -sfn /home/emiller/.codex/auth.json "$ANNE_STATE_DIR/.codex/auth.json"
        chown -h emiller:users "$ANNE_STATE_DIR/.codex/auth.json"
        ln -sfn /home/emiller/.codex/auth.json "$HERMES_ENV_HOME/.codex/auth.json"
        chown -h emiller:users "$HERMES_ENV_HOME/.codex/auth.json"
        ln -sfn ${millDocsVaultPath} "$ANNE_STATE_DIR/mill-docs"
        chown -h emiller:users "$ANNE_STATE_DIR/mill-docs"
        ln -sfn /home/emiller/obsidian-vault "$ANNE_STATE_DIR/obsidian-vault"
        chown -h emiller:users "$ANNE_STATE_DIR/obsidian-vault"

        ln -sfn ${millDocsVaultPath} "$HERMES_ENV_HOME/workspace/repos/mill-docs"
        chown -h emiller:users "$HERMES_ENV_HOME/workspace/repos/mill-docs"
        ln -sfn /home/emiller/obsidian-vault "$HERMES_ENV_HOME/workspace/repos/obsidian-vault"
        chown -h emiller:users "$HERMES_ENV_HOME/workspace/repos/obsidian-vault"

        mkdir -p "$ENV_DIR"
        : > "$ENV_FILE"
        chmod 600 "$ENV_FILE"
        chown emiller:users "$ENV_FILE"

        printf 'HERMES_HONCHO_HOST=%s\n' "anne" >> "$ENV_FILE"

        ${lib.concatMapStringsSep "\n" (secret: ''
          if [ -f ${lib.escapeShellArg (toString secret.path)} ]; then
            secret_value="$(cat ${lib.escapeShellArg (toString secret.path)})"
            printf '%s=%s\n' ${lib.escapeShellArg secret.envVar} "$secret_value" >> "$ENV_FILE"
          fi
        '') hermesAnneSecrets}

        if [ -f /etc/opnix-token ]; then
          OP_SERVICE_ACCOUNT_TOKEN="$(cat /etc/opnix-token)"
          export OP_SERVICE_ACCOUNT_TOKEN
          if linear_token="$(${pkgs._1password-cli}/bin/op read 'op://Agents/Anne Hermes Bot Linear Token/credential' 2>/dev/null)" && [ -n "$linear_token" ]; then
            printf 'HERMES_MCP_BEARER_TOKEN_LINEAR=%s\n' "$linear_token" >> "$ENV_FILE"
          fi
          unset linear_token OP_SERVICE_ACCOUNT_TOKEN
        fi
        rm -f "$HERMES_ENV_HOME/gateway_voice_mode.json"
      '';
    };

    hermesBettySecretsMaterialize = lib.mkIf hermesEnabled {
      deps = [
        "agenixInstall"
        "agenixChown"
      ];
      text = ''
                BETTY_HOME="/var/lib/hermes-betty"
                ENV_DIR="/run/hermes-betty-env"
                ENV_FILE="$ENV_DIR/secrets.env"
                ENV_TMP="$ENV_FILE.tmp.$$"
                HERMES_ENV_HOME="$BETTY_HOME/.hermes"

                cleanup() {
                  rm -f "$ENV_TMP"
                }
                trap cleanup EXIT

                install -d -o emiller -g users -m 0750 "$BETTY_HOME"
                install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME"
                install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME/workspace"
                install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME/workspace/repos"
                install -d -o emiller -g users -m 0750 "$BETTY_HOME/.codex"
                install -d -o emiller -g users -m 0750 "$BETTY_HOME/.local"
                install -d -o emiller -g users -m 0750 "$BETTY_HOME/.local/state"
                install -d -o emiller -g users -m 0750 "$BETTY_HOME/.local/state/hermes"
                install -d -o emiller -g users -m 0750 "$BETTY_HOME/.local/state/hermes/gateway-locks"

                if [ -L "$BETTY_HOME/.codex/auth.json" ] && [ "$(readlink "$BETTY_HOME/.codex/auth.json")" = /home/emiller/.codex/auth.json ]; then
                  rm -f "$BETTY_HOME/.codex/auth.json"
                fi
                if [ -f "$BETTY_HOME/.codex/auth.json" ] && [ -f /home/emiller/.codex/auth.json ] && ${pkgs.diffutils}/bin/cmp -s "$BETTY_HOME/.codex/auth.json" /home/emiller/.codex/auth.json; then
                  mv "$BETTY_HOME/.codex/auth.json" "$BETTY_HOME/.codex/auth.json.shared-seed-disabled"
                fi
                if [ -f "$HERMES_ENV_HOME/auth.json" ] && [ -f /home/emiller/.codex/auth.json ] && ${pkgs.diffutils}/bin/cmp -s "$HERMES_ENV_HOME/auth.json" /home/emiller/.codex/auth.json; then
                  mv "$HERMES_ENV_HOME/auth.json" "$HERMES_ENV_HOME/auth.json.shared-seed-disabled"
                fi
                if [ -e "$HERMES_ENV_HOME/.codex" ] || [ -L "$HERMES_ENV_HOME/.codex" ]; then
                  rm -rf "$HERMES_ENV_HOME/.codex"
                fi
                ln -s "$BETTY_HOME/.codex" "$HERMES_ENV_HOME/.codex"
                chown -h emiller:users "$HERMES_ENV_HOME/.codex"
                ln -sfn /home/emiller/obsidian-vault "$HERMES_ENV_HOME/workspace/repos/obsidian-vault"
                chown -h emiller:users "$HERMES_ENV_HOME/workspace/repos/obsidian-vault"
                ln -sfn /home/emiller/obsidian-vault "$BETTY_HOME/obsidian-vault"
                chown -h emiller:users "$BETTY_HOME/obsidian-vault"

                mkdir -p "$ENV_DIR"
                : > "$ENV_TMP"
                chmod 600 "$ENV_TMP"

                printf 'HERMES_HONCHO_HOST=%s\n' "betty" >> "$ENV_TMP"

                ${lib.concatMapStringsSep "\n" (secret: ''
                  if [ -f ${lib.escapeShellArg (toString secret.path)} ]; then
                    secret_value="$(cat ${lib.escapeShellArg (toString secret.path)})"
                    printf '%s=%s\n' ${lib.escapeShellArg secret.envVar} "$secret_value" >> "$ENV_TMP"
                  fi
                '') hermesBettySecrets}

                export OP_SERVICE_ACCOUNT_TOKEN="$(cat /etc/opnix-token)"
                ${lib.concatStringsSep "\n" (
                  lib.mapAttrsToList (envVar: reference: ''
                    if secret_value="$(${op} read ${lib.escapeShellArg reference} 2>/dev/null)" && [ -n "$secret_value" ]; then
                      printf '%s=%s\n' ${lib.escapeShellArg envVar} "$secret_value" >> "$ENV_TMP"
                    elif [ -f "$ENV_FILE" ]; then
                      existing_line="$(${pkgs.gnugrep}/bin/grep -m 1 '^${envVar}=' "$ENV_FILE" || true)"
                      if [ -n "$existing_line" ]; then
                        printf '%s\n' "$existing_line" >> "$ENV_TMP"
                      fi
                    fi
                  '') hermesBetty1PasswordReferences
                )}
                unset existing_line secret_value OP_SERVICE_ACCOUNT_TOKEN

                # Music Assistant WS token lives in HA config entry data (not agenix).
                # Betty DJ verifier needs it to list queue items and match receipt URIs.
                ${pkgs.python3}/bin/python3 - "$ENV_TMP" <<'PY'
        import json
        import sys
        from pathlib import Path

        env_tmp = Path(sys.argv[1])
        entries_path = Path("/var/lib/hass/.storage/core.config_entries")
        if not entries_path.is_file():
            raise SystemExit(0)
        data = json.loads(entries_path.read_text())
        entries = data.get("data", {}).get("entries", data.get("data", []))
        if isinstance(entries, dict):
            entries = list(entries.values())
        token = None
        url = None
        for entry in entries:
            if entry.get("domain") != "music_assistant":
                continue
            payload = entry.get("data") or {}
            token = (payload.get("token") or "").strip() or None
            url = (payload.get("url") or "").strip() or None
            if token:
                break
        if not token:
            raise SystemExit(0)
        with env_tmp.open("a", encoding="utf-8") as fh:
            fh.write(f"MUSIC_ASSISTANT_TOKEN={token}\n")
            if url:
                fh.write(f"MUSIC_ASSISTANT_URL={url}\n")
        PY

                chown emiller:users "$ENV_TMP"
                mv -f "$ENV_TMP" "$ENV_FILE"
                trap - EXIT
      '';
    };

    hermesOrchestratorSecretsMaterialize = lib.mkIf hermesEnabled {
      deps = [
        "agenixInstall"
        "agenixChown"
      ];
      text = ''
        ORCHESTRATOR_HOME="/var/lib/hermes-orchestrator"
        ENV_DIR="/run/hermes-orchestrator-env"
        ENV_FILE="$ENV_DIR/secrets.env"
        HERMES_ENV_HOME="$ORCHESTRATOR_HOME/.hermes"

        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME"
        install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME"
        install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME/.codex"
        install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME/workspace"
        install -d -o emiller -g users -m 0750 "$HERMES_ENV_HOME/workspace/repos"
        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME/.codex"
        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME/.local"
        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME/.local/bin"
        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME/.local/state"
        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME/.local/state/hermes"
        install -d -o emiller -g users -m 0750 "$ORCHESTRATOR_HOME/.local/state/hermes/gateway-locks"

        ln -sfn /home/emiller/.codex/auth.json "$ORCHESTRATOR_HOME/.codex/auth.json"
        chown -h emiller:users "$ORCHESTRATOR_HOME/.codex/auth.json"
        ln -sfn /home/emiller/.codex/auth.json "$HERMES_ENV_HOME/.codex/auth.json"
        chown -h emiller:users "$HERMES_ENV_HOME/.codex/auth.json"
        ln -sfn /home/emiller/obsidian-vault "$HERMES_ENV_HOME/workspace/repos/obsidian-vault"
        chown -h emiller:users "$HERMES_ENV_HOME/workspace/repos/obsidian-vault"
        ln -sfn ${tnoteBaseRepo} "$HERMES_ENV_HOME/workspace/repos/tnote"
        chown -h emiller:users "$HERMES_ENV_HOME/workspace/repos/tnote"
        ln -sfn ${pkgs.my.tnote}/bin/tnote "$ORCHESTRATOR_HOME/.local/bin/tnote"
        chown -h emiller:users "$ORCHESTRATOR_HOME/.local/bin/tnote"

        mkdir -p "$ENV_DIR"
        : > "$ENV_FILE"
        chmod 600 "$ENV_FILE"
        chown emiller:users "$ENV_FILE"

        printf 'HERMES_HONCHO_HOST=%s\n' "orchestrator" >> "$ENV_FILE"

        ${lib.concatMapStringsSep "\n" (secret: ''
          if [ -f ${lib.escapeShellArg (toString secret.path)} ]; then
            secret_value="$(cat ${lib.escapeShellArg (toString secret.path)})"
            printf '%s=%s\n' ${lib.escapeShellArg secret.envVar} "$secret_value" >> "$ENV_FILE"
          fi
        '') hermesOrchestratorSecrets}
      '';
    };

    hermesBettyWorkspaceCompat = lib.mkIf hermesEnabled {
      deps = [ ];
      text = ''
        BETTY_HOME="/var/lib/hermes-betty"

        install -d -o emiller -g users -m 0750 "$BETTY_HOME/.local/bin"
        install -d -o emiller -g users -m 0750 "$BETTY_HOME/home/emiller"

        ln -sfn ${pkgs.my.tnote}/bin/tnote "$BETTY_HOME/.local/bin/tnote"
        ln -sfn /home/emiller/obsidian-vault "$BETTY_HOME/obsidian-vault"
        ln -sfn ${millDocsVaultPath} "$BETTY_HOME/home/emiller/mill-docs"

        chown -h emiller:users "$BETTY_HOME/.local/bin/tnote"
        chown -h emiller:users "$BETTY_HOME/obsidian-vault"
        chown -h emiller:users "$BETTY_HOME/home/emiller/mill-docs"
      '';
    };

    disableLegacyHermesScintillateGateway = {
      text = ''
        LEGACY_UNIT="/home/emiller/.config/systemd/user/hermes-gateway-scintillate.service"

        if [ -e "$LEGACY_UNIT" ]; then
          rm -f "$LEGACY_UNIT"
        fi

        USER_UID="$(${pkgs.coreutils}/bin/id -u emiller)"
        export XDG_RUNTIME_DIR="/run/user/$USER_UID"
        if [ -S "$XDG_RUNTIME_DIR/bus" ]; then
          if ${pkgs.util-linux}/bin/runuser -u emiller -- \
            ${pkgs.systemd}/bin/systemctl --user list-unit-files hermes-gateway-scintillate.service --no-legend 2>/dev/null \
            | ${pkgs.gnugrep}/bin/grep -q '^hermes-gateway-scintillate\.service'; then
            ${pkgs.util-linux}/bin/runuser -u emiller -- \
              ${pkgs.systemd}/bin/systemctl --user disable --now hermes-gateway-scintillate.service || true
            ${pkgs.util-linux}/bin/runuser -u emiller -- \
              ${pkgs.systemd}/bin/systemctl --user reset-failed hermes-gateway-scintillate.service || true
            ${pkgs.util-linux}/bin/runuser -u emiller -- \
              ${pkgs.systemd}/bin/systemctl --user daemon-reload || true
          fi
        else
          ${pkgs.procps}/bin/pkill -u emiller -f 'hermes_cli.main gateway run --replace' || true
        fi
      '';
      deps = [ "users" ];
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
  };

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
    )) # For node-gyp (pi-interactive-shell/node-pty) and Scintillate Google Workspace skill deps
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
    rtk # Hermes terminal command rewriting after login-shell snapshot
    qmd # thin wrapper around llm-agents.nix qmd forcing CPU mode on this NUC
    my.buzz
    my.codex-acp
    my.zele # packaged upstream+patches zele CLI
    factoryProductPassDroid # isolated Factory device-login environment for Edmund
    factoryProductPassCanary # no-tools ACP authentication check for that environment
    my.tnote # packaged TaskNotes CLI; no boot-time mutable checkout/bun install
  ];
  imports = [
    {
      options.nuc.hermesBuzzNativeRolloutProfiles = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [
          "amosburton"
          "anne"
          "betty"
          "finn"
          "scintillate"
        ];
        description = ''
          Public Hermes profiles migrated to native Buzz. Temporarily reduce
          this list only for the ordered rollout; unselected profiles receive
          one permission-denying ACP fallback and never a duplicate native
          gateway.
        '';
      };
    }
    ../_server.nix
    ../_home.nix
    inputs.rex.nixosModules.default
    ./hardware-configuration.nix
    ./disko.nix
    ./backups.nix
    ./audiobookshelf.nix
    ./radarr.nix
    ./sonarr.nix
    ./ups.nix
    ./hermes-cadu.nix
    ./amp-orbs.nix
    {
      systemd.services = lib.mkMerge [
        # Keep the native gateway's provider and Buzz credentials explicit at
        # the unit boundary.  The profile option alone is not sufficient for
        # the upstream service definition to load EnvironmentFile entries.
        (builtins.listToAttrs (
          map (profile: {
            name = "hermes-gateway-${profile}";
            value = {
              enable = hermesEnabled && builtins.elem profile buzzNativeProfiles;
              serviceConfig = {
                EnvironmentFile = config.services.hermes-agent.profiles.${profile}.environmentFiles;
                ExecStartPre = lib.mkBefore [ (mkNativeGatewayStateCleanup profile) ];
              };
            };
          }) buzzProfiles
        ))
        (builtins.listToAttrs (
          map (profile: {
            name = "buzz-presence-${profile}";
            value = mkBuzzPresenceService profile;
          }) buzzNativeProfiles
        ))
        # Staged fallback only. With the checked-in rollout selector this
        # attrset is empty; a temporary rollout-option override creates exactly
        # one locked-down ACP unit for each not-yet-migrated identity and no
        # native gateway duplicate.
        (builtins.listToAttrs (
          map (profile: {
            name = "buzz-hermes-${profile}";
            value = mkBuzzAcpService profile;
          }) buzzAcpProfiles
        ))
      ];
    }
  ];

  services.hermes-agent = {
    enable = hermesEnabled;
    package = hermesAgentBase;
    user = "emiller";
    group = "users";
    createUser = false;
    # Run Hermes OCI profiles through the host's Podman runtime. The upstream
    # module otherwise defaults to Docker and enables Docker Engine implicitly.
    container.backend = "podman";
    profiles = {
      anne = withHermesDisplayctl {
        authFile = "/home/emiller/.codex/auth.json";
        environment = {
          CODEX_HOME = lib.mkForce "/home/emiller/.codex";
          HERMES_KANBAN_DISPATCH_IN_GATEWAY = "false";
          HERMES_KANBAN_HOME = hermesSharedHome;
        };
        hostPathMounts = lib.mkForce {
          "${hermesSharedHome}" = hermesSharedHome;
          "/home/emiller/.codex" = "/home/emiller/.codex";
          "/home/emiller/mill-docs" = "/repos/mill-docs";
          "/home/emiller/obsidian-vault" = "/repos/obsidian-vault";
        };
        environmentFiles = [
          "/run/hermes-anne-env/secrets.env"
          config.age.secrets.buzz-hermes-anne-agent-env.path
        ];
      };
      betty = withHermesDisplayctl {
        # Betty is Codex-backed, but must own her mutable OAuth state. Do not
        # seed or mount /home/emiller/.codex/auth.json; bootstrap Betty's
        # profile-owned login under /var/lib/hermes-betty instead.
        workingDirectory = "/repos/mill-docs";
        extraPackages = [ bettyBookPlayer ];
        environment = {
          CODEX_HOME = lib.mkForce "/data/.codex";
          HERMES_KANBAN_DISPATCH_IN_GATEWAY = "false";
          HERMES_KANBAN_HOME = hermesSharedHome;
          # Keep Slack peer traffic auditable and reciprocal: Edmund plus
          # Scintillate only. Channel and strict-mention gates still apply.
          SLACK_ALLOWED_USERS = "U0BTZ41HQ2W,U0BUTKZ6C7J";
        };
        hostPathMounts = lib.mkForce {
          "${hermesSharedHome}" = hermesSharedHome;
          "/home/emiller/mill-docs" = "/repos/mill-docs";
          "/home/emiller/obsidian-vault" = "/repos/obsidian-vault";
          "${tnoteBaseRepo}" = "/repos/tnote";
        };
        environmentFiles = [
          "/run/hermes-betty-env/secrets.env"
          config.age.secrets.buzz-hermes-betty-agent-env.path
          config.age.secrets.slack-hermes-betty-agent-env.path
        ];
      };
      finn = withHermesDisplayctl {
        authFile = "/home/emiller/.codex/auth.json";
        environment = {
          CODEX_HOME = lib.mkForce "/home/emiller/.codex";
          HERMES_KANBAN_DISPATCH_IN_GATEWAY = "false";
          HERMES_KANBAN_HOME = hermesSharedHome;
        };
        hostPathMounts = lib.mkForce {
          "${hermesSharedHome}" = hermesSharedHome;
          "/home/emiller/.codex" = "/home/emiller/.codex";
          "/home/emiller/src/personal/finances" = "/repos/finances";
        };
        environmentFiles = [ config.age.secrets.buzz-hermes-finn-agent-env.path ];
      };
      scintillate = withHermesDisplayctl {
        # Codex OAuth refresh tokens are single-use. Do not seed Hermes from
        # ~/.codex/auth.json or share Codex CLI credentials; Scintillate owns
        # its Codex login in /var/lib/hermes-scintillate/.hermes/auth.json.
        extraPackages = with pkgs; [
          bun
          nix
          nodejs
          openssh
          pnpm
          prek
          whisper-cpp
          rtk
        ];
        environment = {
          HERMES_KANBAN_DISPATCH_IN_GATEWAY = "false";
          HERMES_KANBAN_HOME = hermesSharedHome;
          HERMES_LOCAL_STT_COMMAND = "${pkgs.whisper-cpp}/bin/whisper-cli -m ${scintillateWhisperModel} -f {input_path} --language {language} --output-txt --output-file {output_dir}/transcript --no-timestamps --no-prints";
          # Keep Slack peer traffic auditable and reciprocal: Edmund plus
          # Betty only. Channel and strict-mention gates still apply.
          SLACK_ALLOWED_USERS = "U0BTZ41HQ2W,U0BTKLZTJGP";
        };
        hostPathMounts = {
          "${hermesSharedHome}" = hermesSharedHome;
          "/home/emiller/.ssh" = "/home/ubuntu/.ssh";
        };
        environmentFiles = [
          "/run/hermes-scintillate-env/secrets.env"
          config.age.secrets.buzz-hermes-scintillate-agent-env.path
          config.age.secrets.slack-hermes-scintillate-agent-env.path
        ];
      };
      amosburton = withHermesDisplayctl {
        authFile = "/home/emiller/.codex/auth.json";
        environment = {
          CODEX_HOME = lib.mkForce "/home/emiller/.codex";
          HERMES_KANBAN_DISPATCH_IN_GATEWAY = "false";
          HERMES_KANBAN_HOME = hermesSharedHome;
        };
        hostPathMounts = lib.mkForce {
          "${hermesSharedHome}" = hermesSharedHome;
          "/home/emiller/.codex" = "/home/emiller/.codex";
          "/home/emiller/.config/dotfiles" = "/repos/dotfiles";
          "/home/emiller/obsidian-vault" = "/repos/obsidian-vault";
          "/home/emiller/src/personal/agents-workspace" = "/repos/agents-workspace";
          "/home/emiller/src/personal/tailnet" = "/repos/tailnet";
        };
        environmentFiles = [
          "/run/hermes-amosburton-env/secrets.env"
          config.age.secrets.buzz-hermes-amosburton-agent-env.path
        ];
      };
      orchestrator = withHermesDisplayctl {
        stateDir = "/var/lib/hermes-orchestrator";
        workingDirectory = "/var/lib/hermes-orchestrator/workspace";
        authFile = "/home/emiller/.codex/auth.json";
        environment = {
          CODEX_HOME = lib.mkForce "/home/emiller/.codex";
          HERMES_KANBAN_DISPATCH_IN_GATEWAY = "true";
          HERMES_KANBAN_HOME = hermesSharedHome;
        };
        hostPathMounts = lib.mkForce {
          "${hermesSharedHome}" = hermesSharedHome;
          "/home/emiller/.codex" = "/home/emiller/.codex";
          "/home/emiller/obsidian-vault" = "/repos/obsidian-vault";
          "${tnoteBaseRepo}" = "/repos/tnote";
        };
        environmentFiles = [ "/run/hermes-orchestrator-env/secrets.env" ];
      };
    };
  };

  systemd.services.hermes-gateway-orchestrator.serviceConfig.ExecStartPre = lib.mkBefore [
    (pkgs.writeShellScript "hermes-orchestrator-profile-list-mirror" ''
      set -eu
      profiles_dir=/var/lib/hermes-orchestrator/.hermes/profiles
      rm -rf "$profiles_dir"
      install -d -o emiller -g users -m 0750 "$profiles_dir"

      for profile in ${lib.concatStringsSep " " hermesSharedProfileNames}; do
        src=/var/lib/hermes-$profile/.hermes
        dst=$profiles_dir/$profile
        if [ -d "$src" ]; then
          install -d -o emiller -g users -m 0750 \
            "$dst" "$dst/cron" "$dst/sessions" "$dst/logs" "$dst/memories"
          for file in config.yaml profile.yaml SOUL.md; do
            [ -f "$src/$file" ] && install -o emiller -g users -m 0640 "$src/$file" "$dst/$file"
          done
          for dir in skills shared-skills; do
            if [ -d "$src/$dir" ]; then
              cp -a "$src/$dir" "$dst/$dir"
              chown -R emiller:users "$dst/$dir"
            fi
          done
        fi
      done
    '')
  ];
  # Shared Hermes input churn must not interrupt Orchestrator mid-turn. Apply
  # package and unit changes on its next explicit restart instead.
  systemd.services.hermes-gateway-orchestrator.restartIfChanged = false;
  systemd.services.hermes-gateway-orchestrator.enable = hermesEnabled;

  systemd.services.hermes-gateway-anne.serviceConfig = {
    ExecStartPre = lib.mkBefore [
      (pkgs.writeShellScript "hermes-anne-repo-compat-links" ''
        set -eu
        install -d -o emiller -g users -m 0750 /var/lib/hermes-anne/home/repos
        ln -sfn /repos/mill-docs /var/lib/hermes-anne/home/repos/mill-docs
        ln -sfn /repos/obsidian-vault /var/lib/hermes-anne/home/repos/obsidian-vault
        chown -h emiller:users /var/lib/hermes-anne/home/repos/mill-docs /var/lib/hermes-anne/home/repos/obsidian-vault
      '')
      "${pkgs.coreutils}/bin/test -f /home/emiller/.codex/auth.json"
      "${pkgs.coreutils}/bin/test -f /var/lib/hermes-anne/.codex/auth.json"
    ];
  };
  systemd.services.hermes-gateway-betty.serviceConfig.ExecStartPre = lib.mkBefore [
    (pkgs.writeShellScript "hermes-betty-repo-compat-links" ''
      set -eu
      install -d -o emiller -g users -m 0750 /var/lib/hermes-betty/home/repos
      ln -sfn /repos/mill-docs /var/lib/hermes-betty/home/repos/mill-docs
      ln -sfn /repos/obsidian-vault /var/lib/hermes-betty/home/repos/obsidian-vault
      ln -sfn /repos/tnote /var/lib/hermes-betty/home/repos/tnote
      chown -h emiller:users /var/lib/hermes-betty/home/repos/mill-docs /var/lib/hermes-betty/home/repos/obsidian-vault /var/lib/hermes-betty/home/repos/tnote
    '')
  ];
  systemd.services.hermes-gateway-finn = {
    serviceConfig.ExecStartPre = lib.mkBefore [
      (pkgs.writeShellScript "hermes-finn-repo-compat-links" ''
        set -eu
        install -d -o emiller -g users -m 0750 /var/lib/hermes-finn/home/repos
        ln -sfn /repos/finances /var/lib/hermes-finn/home/repos/finances
        chown -h emiller:users /var/lib/hermes-finn/home/repos/finances
      '')
    ];
  };

  systemd.services.hermes-gateway-amosburton.serviceConfig.ExecStartPre = lib.mkBefore [
    (pkgs.writeShellScript "hermes-amosburton-repo-compat-links" ''
      set -eu
      install -d -o emiller -g users -m 0750 /var/lib/hermes-amosburton/home/repos
      ln -sfn /repos/agents-workspace /var/lib/hermes-amosburton/home/repos/agents-workspace
      ln -sfn /repos/dotfiles /var/lib/hermes-amosburton/home/repos/dotfiles
      ln -sfn /repos/obsidian-vault /var/lib/hermes-amosburton/home/repos/obsidian-vault
      ln -sfn /repos/tailnet /var/lib/hermes-amosburton/home/repos/tailnet
      chown -h emiller:users /var/lib/hermes-amosburton/home/repos/*
    '')
  ];
  systemd.services.hermes-gateway-scintillate = {
    # Scintillate is an interactive messaging gateway.  A routine NixOS
    # auto-upgrade/switch should not SIGTERM it mid-turn and send
    # "Gateway shutting down -- Your current task will be interrupted".
    # Apply unit/package changes on the next explicit service restart instead.
    restartIfChanged = false;
    after = [ "opnix-secrets.service" ];
    wants = [ "opnix-secrets.service" ];
    serviceConfig.ExecStartPre = lib.mkMerge [
      (lib.mkBefore [
        (pkgs.writeShellScript "hermes-scintillate-container-refresh" ''
          if ${pkgs.podman}/bin/podman inspect hermes-agent-scintillate >/dev/null 2>&1; then
            echo "Refreshing Scintillate gateway container to apply channel environment"
            ${pkgs.podman}/bin/podman rm -f hermes-agent-scintillate >/dev/null
          fi
        '')
      ])
      (lib.mkAfter [
        himalayaFastmailSetupScript
        (pkgs.writeShellScript "hermes-scintillate-gateway-dotenv" ''
          set -eu
          env_file=/var/lib/hermes-scintillate/.hermes/.env
          buzz_secrets_file=${lib.escapeShellArg config.age.secrets.buzz-hermes-scintillate-agent-env.path}
          tmp_file="$env_file.tmp.$$"

          install -d -o emiller -g users -m 0750 "$(dirname "$env_file")"
          touch "$env_file"
          chown emiller:users "$env_file"
          chmod 0600 "$env_file"

          if ! grep -q '^BUZZ_PRIVATE_KEY=' "$buzz_secrets_file"; then
            echo "Scintillate Buzz identity secret is missing BUZZ_PRIVATE_KEY" >&2
            exit 1
          fi

          grep -Ev '^(TELEGRAM_|BUZZ_)' "$env_file" > "$tmp_file"
          grep '^BUZZ_' "$buzz_secrets_file" >> "$tmp_file"
          install -o emiller -g users -m 0600 "$tmp_file" "$env_file"
          rm -f "$tmp_file"

        '')
      ])
    ];
  };

  # Music Assistant player protocols allocate dynamic ports and require an
  # unrestricted local interface; eno1 is the NUC's private home LAN.
  networking.firewall.trustedInterfaces = [ "eno1" ];

  networking.firewall.interfaces.tailscale0.allowedTCPPorts = lib.optionals hermesEnabled [
    hermesScintillateWebuiPort
    hermesScintillateDesktopDashboardPort
  ];

  systemd.services.hermes-scintillate-desktop-dashboard = {
    enable = hermesEnabled;
    # The service PATH is a plugin capability boundary. Apply wrapper changes
    # immediately rather than leaving an older, broader command set running.
    restartIfChanged = true;
    description = "Hermes Desktop-compatible dashboard for Scintillate";
    wantedBy = [ "multi-user.target" ];
    after = [
      "hermes-gateway-scintillate.service"
      "network-online.target"
    ];
    wants = [
      "hermes-gateway-scintillate.service"
      "network-online.target"
    ];
    path = [
      hermesAgentBase
      pkgs.bash
      pkgs.coreutils
      hermesTailscaleCli
    ];
    environment = {
      HOME = hermesSharedStateDir;
      HERMES_BASE_HOME = hermesSharedHome;
      HERMES_HOME = hermesSharedHome;
      # The shared Hermes home is container-aware for the host CLI. This service
      # intentionally runs the host dashboard process directly so Hermes Desktop
      # can use the dashboard JSON-RPC/WebSocket API from macOS.
      HERMES_DEV = "1";
      HERMES_DASHBOARD_BASIC_AUTH_USERNAME = "scintillate";
    };
    serviceConfig = {
      User = "emiller";
      Group = "users";
      WorkingDirectory = hermesSharedStateDir;
      Restart = "always";
      RestartSec = 5;
      EnvironmentFile = [ "/run/hermes-scintillate-env/secrets.env" ];
      ExecStart = pkgs.writeShellScript "hermes-scintillate-desktop-dashboard-start" ''
        set -eu
        export HERMES_DASHBOARD_SESSION_TOKEN="$API_SERVER_KEY"
        export HERMES_DASHBOARD_BASIC_AUTH_PASSWORD="$API_SERVER_KEY"
        export HERMES_DASHBOARD_BASIC_AUTH_SECRET="$API_SERVER_KEY"
        exec ${hermesAgentBase}/bin/hermes dashboard \
          --host 0.0.0.0 \
          --port ${toString hermesScintillateDesktopDashboardPort} \
          --no-open \
          --skip-build
      '';
      NoNewPrivileges = true;
      ProtectHome = false;
      ProtectSystem = "strict";
      PrivateTmp = true;
      ReadWritePaths = [
        hermesSharedStateDir
      ]
      ++ map (profile: "/var/lib/hermes-${profile}") hermesSharedProfileNames;
    };
  };

  systemd.services.hermes-tailscale-serve = {
    enable = hermesEnabled;
    description = "Expose the Hermes Desktop dashboard via Tailscale Service";
    wantedBy = [ "multi-user.target" ];
    after = [
      "hermes-scintillate-desktop-dashboard.service"
      "tailscaled.service"
    ];
    wants = [
      "hermes-scintillate-desktop-dashboard.service"
      "tailscaled.service"
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = "${pkgs.bash}/bin/bash -c '${pkgs.util-linux}/bin/flock /run/tailscale-serve.lock ${pkgs.bash}/bin/bash -c \"for i in {1..15}; do ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:${hermesScintillateTailscaleServiceName} --https=443 http://127.0.0.1:${toString hermesScintillateDesktopDashboardPort} && exit 0; sleep 1; done; exit 1\"'";
      ExecStop = "${pkgs.bash}/bin/bash -c '${pkgs.tailscale}/bin/tailscale serve clear svc:${hermesScintillateTailscaleServiceName} || true'";
    };
  };

  systemd.services.hermes-scintillate-webui = {
    enable = false;
    description = "Hermes WebUI for Scintillate";
    wantedBy = [ "multi-user.target" ];
    after = [
      "hermes-gateway-scintillate.service"
      "network-online.target"
    ];
    wants = [
      "hermes-gateway-scintillate.service"
      "network-online.target"
    ];
    path = [
      hermesAgentBase
      hermesWebuiPython
      pkgs.bash
      pkgs.coreutils
      pkgs.git
    ];
    environment = {
      HOME = hermesSharedStateDir;
      HERMES_BASE_HOME = hermesSharedHome;
      HERMES_HOME = hermesSharedHome;
      HERMES_KANBAN_HOME = hermesSharedHome;
      HERMES_WEBUI_AGENT_DIR = hermesPythonSitePackages;
      HERMES_WEBUI_CHAT_BACKEND = "gateway";
      HERMES_WEBUI_GATEWAY_BASE_URL = "http://127.0.0.1:${toString hermesScintillateApiServerPort}";
      HERMES_WEBUI_HOST = "127.0.0.1";
      HERMES_WEBUI_PORT = toString hermesScintillateWebuiPort;
      HERMES_WEBUI_STATE_DIR = "${hermesSharedHome}/webui";
      PYTHONPATH = "${hermesPythonSitePackages}:${hermesWebuiSource}";
    };
    serviceConfig = {
      User = "emiller";
      Group = "users";
      WorkingDirectory = hermesWebuiSource;
      Restart = "always";
      RestartSec = 5;
      EnvironmentFile = [ "/run/hermes-scintillate-env/secrets.env" ];
      ExecStart = pkgs.writeShellScript "hermes-scintillate-webui-start" ''
        set -eu
        export HERMES_WEBUI_GATEWAY_API_KEY="$API_SERVER_KEY"
        export HERMES_WEBUI_PASSWORD="$(printf %s "$API_SERVER_KEY" | ${pkgs.coreutils}/bin/sha256sum | ${pkgs.coreutils}/bin/cut -c1-32)"
        exec ${hermesWebuiPython}/bin/python ${hermesWebuiSource}/server.py
      '';
      NoNewPrivileges = true;
      ProtectHome = false;
      ProtectSystem = "strict";
      PrivateTmp = true;
      ReadWritePaths = [
        hermesSharedStateDir
        "/var/lib/hermes-amosburton"
        "/var/lib/hermes-anne"
        "/var/lib/hermes-betty"
        "/var/lib/hermes-scintillate"
      ];
    };
  };

  systemd.services.mill-docs-agents-tailscale-serve = {
    description = "Expose Mill docs agents via Tailscale Service";
    wantedBy = [ "multi-user.target" ];
    after = [
      "tailscaled.service"
    ];
    wants = [
      "tailscaled.service"
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = "${pkgs.bash}/bin/bash -c '${pkgs.util-linux}/bin/flock /run/tailscale-serve.lock ${pkgs.bash}/bin/bash -c \"for i in \\$(seq 1 15); do ${pkgs.tailscale}/bin/tailscale serve --bg --service=svc:mill-docs-agents --https=443 http://127.0.0.1:8788 && exit 0; sleep 1; done; exit 1\"'";
      ExecStop = "${pkgs.bash}/bin/bash -c '${pkgs.tailscale}/bin/tailscale serve clear svc:mill-docs-agents || true'";
    };
  };

  systemd.services.hermes-amosburton-secrets-materialize = {
    enable = hermesEnabled;
    description = "Materialize Amos Burton cron secrets after OpNix";
    wantedBy = [ "multi-user.target" ];
    after = [ "opnix-secrets.service" ];
    requires = [ "opnix-secrets.service" ];
    before = [ "hermes-amosburton-cron-tick.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      ExecStart = "${hermesAmosburtonSecretsMaterialize}";
    };
  };

  systemd.services.hermes-amosburton-cron-tick = {
    enable = hermesEnabled;
    description = "Run Amos Burton cron jobs without an interactive gateway";
    after = [
      "hermes-amosburton-secrets-materialize.service"
      "network-online.target"
    ];
    requires = [ "hermes-amosburton-secrets-materialize.service" ];
    wants = [
      "network-online.target"
    ];
    path = [
      hermesAgentBase
      pkgs.bashInteractive
      pkgs.coreutils
      pkgs.findutils
      pkgs.git
      pkgs.my.buzz
      pkgs.my.displayctl
      pkgs.python3
    ];
    environment = mkBuzzCronEnvironment "amosburton";
    serviceConfig = {
      Type = "oneshot";
      User = "emiller";
      Group = "users";
      WorkingDirectory = "/var/lib/hermes-amosburton/workspace";
      EnvironmentFile = [
        hermesDisplayctlEnvironment
        "/run/hermes-amosburton-env/secrets.env"
        config.age.secrets.buzz-hermes-amosburton-agent-env.path
      ];
      Environment = [
        "HOME=/var/lib/hermes-amosburton"
        "HERMES_HOME=/var/lib/hermes-amosburton/.hermes"
        "HERMES_REAL_HOME=/var/lib/hermes-amosburton"
        "HERMES_KANBAN_HOME=${hermesSharedHome}"
        "HERMES_PROFILE=amosburton"
        "HERMES_CONFIG_OVERLAY=${amosburtonHermesConfigOverlay}"
        "TERMINAL_HOME_MODE=real"
        "MESSAGING_CWD=/var/lib/hermes-amosburton/workspace"
        "CODEX_HOME=/home/emiller/.codex"
      ];
      ExecStart = "${hermesAgentBase}/bin/hermes cron tick";
      ExecStartPost = [ amosburtonCronExecutorHeartbeat ];
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectHome = false;
      ProtectSystem = "strict";
      ReadWritePaths = [
        hermesSharedStateDir
        "/var/lib/hermes-amosburton"
        "/home/emiller/.config/dotfiles"
        "/home/emiller/src/personal/agents-workspace"
        "/home/emiller/src/personal/tailnet"
      ];
    };
  };

  systemd.timers.hermes-amosburton-cron-tick = {
    enable = false;
    description = "Run Amos Burton background cron jobs on a timer";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "2min";
      OnUnitActiveSec = "60s";
      AccuracySec = "1s";
      RandomizedDelaySec = "0s";
      Unit = "hermes-amosburton-cron-tick.service";
    };
  };

  systemd.services.hermes-betty-cron-tick = {
    enable = hermesEnabled;
    description = "Run Betty cron jobs without an interactive gateway";
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
    path = [
      bettyBookPlayer
      hermesAgentBase
      inputs.agents-workspace.packages.${hostSystem}.gws
      pkgs._1password-cli
      pkgs.bashInteractive
      pkgs.coreutils
      pkgs.findutils
      pkgs.git
      pkgs.himalaya
      pkgs.my.buzz
      pkgs.my.displayctl
      pkgs.python3
      pkgs.uv
    ];
    environment = mkBuzzCronEnvironment "betty";
    serviceConfig = {
      Type = "oneshot";
      User = "emiller";
      Group = "users";
      SupplementaryGroups = [ "onepassword-secrets" ];
      WorkingDirectory = "/var/lib/hermes-betty";
      EnvironmentFile = [
        hermesDisplayctlEnvironment
        "/run/hermes-betty-env/secrets.env"
        config.age.secrets.buzz-hermes-betty-agent-env.path
      ];
      Environment = [
        "HOME=/var/lib/hermes-betty"
        "HERMES_HOME=/var/lib/hermes-betty/.hermes"
        "HERMES_KANBAN_HOME=${hermesSharedHome}"
        "HERMES_PROFILE=betty"
        "MESSAGING_CWD=/repos/mill-docs"
        "CODEX_HOME=/var/lib/hermes-betty/.codex"
      ];
      ExecStart = "${pkgs.util-linux}/bin/flock /var/lib/hermes-betty/.profile.lock ${bettyHermesCronExecutor}";
      ExecStartPost = [ bettyCronExecutorHeartbeat ];
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectHome = false;
      ProtectSystem = "strict";
      ReadWritePaths = [
        hermesSharedStateDir
        "/var/lib/hermes-betty"
        "/home/emiller/mill-docs"
      ];
    };
  };

  systemd.services.hermes-betty-good-morning-dj = {
    enable = hermesEnabled;
    description = "Have Betty start and curate the Good Morning playlist";
    after = [ "network-online.target" ];
    wants = [ "network-online.target" ];
    path = [
      hermesAgentBase
      pkgs.bashInteractive
      pkgs.coreutils
      pkgs.curl
      pkgs.home-assistant-cli
      pkgs.jq
      pkgs.python3
    ];
    serviceConfig = {
      Type = "oneshot";
      User = "emiller";
      Group = "users";
      SupplementaryGroups = [ "onepassword-secrets" ];
      WorkingDirectory = "/var/lib/hermes-betty";
      EnvironmentFile = [ "/run/hermes-betty-env/secrets.env" ];
      Environment = [
        "HOME=/var/lib/hermes-betty"
        "HERMES_HOME=/var/lib/hermes-betty/.hermes"
        "HERMES_KANBAN_HOME=${hermesSharedHome}"
        "HERMES_PROFILE=betty"
        "MESSAGING_CWD=/repos/mill-docs"
        "CODEX_HOME=/var/lib/hermes-betty/.codex"
        # Built-in ha_* tools read HASS_URL; default homeassistant.local fails on NUC.
        "HASS_URL=http://127.0.0.1:8123"
        "HA_URL=http://127.0.0.1:8123"
        # Verifier prefers loopback even when HA stores the LAN URL.
        "MUSIC_ASSISTANT_URL=http://127.0.0.1:8095"
      ];
      ExecStart = "${pkgs.util-linux}/bin/flock /var/lib/hermes-betty/.profile.lock ${bettyGoodMorningDjExecutor}";
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectHome = false;
      ProtectSystem = "strict";
      ReadWritePaths = [
        hermesSharedStateDir
        "/var/lib/hermes-betty"
      ];
    };
  };

  security.sudo.extraRules = lib.optionals hermesEnabled [
    {
      users = [ "hass" ];
      commands = [
        {
          command = "${pkgs.systemd}/bin/systemctl start --no-block hermes-betty-good-morning-dj.service";
          options = [ "NOPASSWD" ];
        }
      ];
    }
  ];

  systemd.timers.hermes-betty-cron-tick = {
    enable = false;
    description = "Run Betty background cron jobs on a timer";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "2min";
      OnUnitActiveSec = "60s";
      AccuracySec = "1s";
      RandomizedDelaySec = "0s";
      Unit = "hermes-betty-cron-tick.service";
    };
  };

  systemd.services.hermes-scintillate-cron-tick = {
    enable = hermesEnabled;
    description = "Run Scintillate cron jobs without an interactive gateway";
    after = [
      "network-online.target"
      "opnix-secrets.service"
    ];
    wants = [
      "network-online.target"
      "opnix-secrets.service"
    ];
    path = [
      hermesAgentBase
      pkgs.bashInteractive
      pkgs.coreutils
      pkgs.findutils
      pkgs.git-lfs
      pkgs.my.buzz
      pkgs.python3
    ]
    ++ config.services.hermes-agent.profiles.scintillate.extraPackages;
    environment =
      config.services.hermes-agent.profiles.scintillate.environment
      // {
        HOME = "/var/lib/hermes-scintillate";
        HERMES_HOME = "/var/lib/hermes-scintillate/.hermes";
        HERMES_REAL_HOME = "/var/lib/hermes-scintillate";
        HERMES_KANBAN_HOME = hermesSharedHome;
        HERMES_PROFILE = "scintillate";
        TERMINAL_HOME_MODE = "real";
        MESSAGING_CWD = "/home/emiller/obsidian-vault";
        TN_VAULT_PATH = "/home/emiller/obsidian-vault";
        WIKI_PATH = "/home/emiller/obsidian-vault/03_Areas/Personal";
        CODEX_HOME = "/home/emiller/.codex";
      }
      // mkBuzzCronEnvironment "scintillate";
    serviceConfig = {
      Type = "oneshot";
      User = "emiller";
      Group = "users";
      WorkingDirectory = "/home/emiller/obsidian-vault";
      EnvironmentFile = [
        hermesDisplayctlEnvironment
        "/run/hermes-scintillate-env/secrets.env"
        config.age.secrets.buzz-hermes-scintillate-agent-env.path
      ];
      ExecStart = "${hermesAgentBase}/bin/hermes cron tick";
      ExecStartPost = [ scintillateCronExecutorHeartbeat ];
      NoNewPrivileges = true;
      PrivateTmp = true;
      ProtectHome = false;
      ProtectSystem = "strict";
      ReadWritePaths = [
        hermesSharedStateDir
        "/var/lib/hermes-scintillate"
        "/home/hermes/repos/obsidian-vault"
        "/home/emiller/obsidian-vault"
        tnoteBaseRepo
      ];
    };
  };

  systemd.timers.hermes-scintillate-cron-tick = {
    enable = false;
    description = "Run Scintillate background cron jobs on a timer";
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "2min";
      OnUnitActiveSec = "60s";
      AccuracySec = "1s";
      RandomizedDelaySec = "0s";
      Unit = "hermes-scintillate-cron-tick.service";
    };
  };

  systemd.services.hermes-gateway-betty.serviceConfig.ReadWritePaths = [
    "/var/lib/hermes-betty"
    "/home/emiller/mill-docs"
  ];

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
      git = {
        enable = true;
        # Temporarily disabled on NUC: package build currently fails in npm deps
        # with `node: command not found`, blocking nixos-rebuild.
        stack.enable = false;
      };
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
          linear.enable = false;
          notion.enable = true;
          openaiDeveloperDocs.enable = true;
          plannotator-inbox = {
            enable = true;
            excludeAgents = [
              "pi"
              "claude"
              "codex"
              "opencode"
            ];
          };
        };
      };
      # Claude's CLI is a backend here; keep its existing permissions/settings.
      claude.pstack.enable = true;
      codex.enable = true;
      opencode.enable = true;
      pi.enable = true;
    };
    services = {
      plannotator = {
        enable = true;
        allowedLogins = [ "edmundmiller@github" ];
      };
      audiobookshelf = {
        enable = true;
        tailscaleService.enable = true;
      };
      agentsview = {
        enable = true;
        tailscaleService.enable = true;
      };
      hermes = {
        enable = false;
        agentSkillBundles = [
          config.home-manager.users.${config.user.name}.programs.dotfiles-agent-skills.bundles.hermes
        ];
        # Containers use host networking, so prefer the deployment-local HA
        # endpoint over mDNS names such as homeassistant.local from inside
        # Hermes gateway processes.
        homeAssistantUrl = "http://127.0.0.1:8123";
        agents = {
          scintillate = {
            settings = (mkBuzzNativeSettings "scintillate") // {
              stt.provider = "local_command";
              terminal.shell_init_files = [ "${scintillateTerminalInit}" ];
              slack.require_mention = true;
              platforms.slack.extra = {
                allow_bots = "mentions";
                reply_in_thread = true;
              };
            };
            providers = {
              obsidianVault.hostPath = "/home/emiller/obsidian-vault";
              tnote = {
                package = pkgs.my.tnote;
                repoPath = tnoteBaseRepo;
              };
            };
            mcpBearerTokenPaths.linear = config.age.secrets.scintillate-linear-mcp-token.path;
          };

          betty = {
            settings = mkBuzzNativeSettings "betty";
            workspaceLinks."repos/mill-docs" = "/home/emiller/mill-docs";
            workspaceLinks."repos/obsidian-vault" = "/home/emiller/obsidian-vault";
            workspaceLinks."repos/tnote" = tnoteBaseRepo;
          };
          anne = {
            settings = mkBuzzNativeSettings "anne";
          };
          orchestrator = {
            workspaceLinks."repos/obsidian-vault" = "/home/emiller/obsidian-vault";
            workspaceLinks."repos/tnote" = tnoteBaseRepo;
            providers = {
              obsidianVault.hostPath = "/home/emiller/obsidian-vault";
              tnote = {
                package = pkgs.my.tnote;
                repoPath = tnoteBaseRepo;
              };
            };
          };

          finn = {
            settings = mkBuzzNativeSettings "finn";
            workspaceLinks."repos/finances" = "/home/emiller/src/personal/finances";
          };
          amosburton = {
            settings = (mkBuzzNativeSettings "amosburton") // {
              terminal.shell_init_files = [ "${amosburtonTerminalInit}" ];
            };
            workspaceLinks."repos/agents-workspace" = "/home/emiller/src/personal/agents-workspace";
            workspaceLinks."repos/dotfiles" = "/home/emiller/.config/dotfiles";
            workspaceLinks."repos/obsidian-vault" = "/home/emiller/obsidian-vault";
            workspaceLinks."repos/tailnet" = "/home/emiller/src/personal/tailnet";
          };

        };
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
          tokenFile = config.age.secrets.ha-hermes-token.path;
          # Retain this existing notice, but alert on new or escalated Repairs.
          expectedWarnings = [ "backup/automatic_backup_failed@2026-04-17T04:28:36.370422+00:00" ];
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
          "qbittorrent"
          "radarr"
          "sonarr"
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
        # API only for now (historical Apple XML import + agent access)
        enableFrontend = false;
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

  age.secrets.buzz-hermes-amosburton-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };
  age.secrets.buzz-hermes-anne-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };
  age.secrets.buzz-hermes-betty-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };
  age.secrets.buzz-hermes-finn-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };
  age.secrets.buzz-hermes-scintillate-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };
  age.secrets.slack-hermes-scintillate-agent-env = {
    owner = "emiller";
    group = "users";
    mode = "0400";
  };
  age.secrets.slack-hermes-betty-agent-env = {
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
      amosburtonLinearApiKey = lib.mkIf hermesEnabled {
        reference = amosburtonAgentSpec.hermes.dotenvReferences.LINEAR_API_KEY;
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
      linear-refresh-token.owner = "emiller";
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
