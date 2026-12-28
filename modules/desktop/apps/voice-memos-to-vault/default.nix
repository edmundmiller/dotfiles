{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  cfg = config.modules.desktop.apps.voiceMemosToVault;
  home = config.user.home;
  cli = "${pkgs.my.voice-memos-to-vault}/bin/voice-memos-to-vault";
  identifier = "dev.edmundmiller.voice-memos-to-vault";
  # A fixed path and signature keep the one-time Full Disk Access grant valid
  # across rebuilds; macOS matches the signature, not the file contents.
  launcherPath = "${home}/.local/libexec/voice-memos-to-vault";
  launcher = pkgs.runCommandCC "voice-memos-to-vault-launcher" { } ''
    mkdir -p "$out/bin"
    $CC -O2 -Wall -Werror -DPROGRAM='"${cli}"' ${./launcher.c} -o "$out/bin/voice-memos-to-vault-launcher"
  '';
  gitEmail = "20095261+edmundmiller@users.noreply.github.com";
in
{
  options.modules.desktop.apps.voiceMemosToVault = {
    enable = lib.my.mkBoolOpt false;
    since = lib.mkOption {
      type = lib.types.strMatching "[0-9]{4}-[0-9]{2}-[0-9]{2}";
      description = "Only transcribe memos recorded on or after this local date.";
    };
    signingIdentity = lib.mkOption {
      type = lib.types.strMatching "[0-9A-Fa-f]{40}";
      description = ''
        SHA-1 fingerprint of the Keychain identity that signs the launcher.
        Grant that launcher Full Disk Access once so it can read Voice Memos.
      '';
    };
  };

  config = lib.optionalAttrs isDarwin (
    lib.mkIf cfg.enable {
      environment.systemPackages = [ pkgs.my.voice-memos-to-vault ];

      # Each run imports new memos into Hex meetings and writes transcript
      # notes through its own sparse vault clone, per the vault's
      # scheduled-writer rule. Runs after the usual morning dog walk.
      launchd.user.agents.voice-memos-to-vault.serviceConfig = {
        Program = launcherPath;
        ProgramArguments = [
          launcherPath
          "run"
          "--vault"
          "${home}/.local/state/voice-memos/vault"
          "--clone"
          "git@github.com:edmundmiller/claude-vault.git"
          "--since"
          cfg.since
          "--hex"
          "${home}/Applications/Hex.app/Contents/MacOS/blood-hex"
          "--sync-wait"
          "60"
          "--publish"
          # Private copy of every recording, kept after memos leave the phone.
          # Outside the NUC's quota-limited BorgBase paths.
          "--backup"
          "nuc:backups/voice-memos"
        ];
        StartCalendarInterval = [
          {
            Hour = 9;
            Minute = 0;
          }
          {
            Hour = 12;
            Minute = 0;
          }
        ];
        StandardOutPath = "${home}/Library/Logs/voice-memos-to-vault.log";
        StandardErrorPath = "${home}/Library/Logs/voice-memos-to-vault.err.log";
        EnvironmentVariables = {
          HOME = home;
          USER = config.user.name;
          GIT_AUTHOR_EMAIL = gitEmail;
          GIT_COMMITTER_EMAIL = gitEmail;
          # Hex transcribes the mic track with a per-command Cohere model.
          # Set to "bash" to roll back new memos to MLX and audio import.
          VOICE_MEMOS_ENGINE = "blood";
        };
      };

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation.voiceMemosLauncher = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            (
              set -e
              dst=${lib.escapeShellArg launcherPath}
              src=${launcher}/bin/voice-memos-to-vault-launcher
              requirement=${lib.escapeShellArg ''identifier "${identifier}" and certificate leaf = H"${cfg.signingIdentity}"''}
              if [ "$(cat "$dst.source" 2>/dev/null)" = "$src" ] &&
                  /usr/bin/codesign --verify --strict -R="$requirement" "$dst" 2>/dev/null; then
                exit 0
              fi
              if [[ -v DRY_RUN ]]; then
                echo "Voice memos: would sign and install $dst"
                exit 0
              fi
              /bin/mkdir -p "$(dirname "$dst")"
              stage=$(/usr/bin/mktemp "$dst.XXXXXX")
              trap '/bin/rm -f "$stage"' EXIT
              /usr/bin/install -m 755 "$src" "$stage"
              /usr/bin/codesign --force --timestamp=none --identifier ${identifier} \
                --sign ${lib.escapeShellArg cfg.signingIdentity} "$stage"
              /usr/bin/codesign --verify --strict -R="$requirement" "$stage"
              /bin/mv "$stage" "$dst"
              printf '%s\n' "$src" >"$dst.source"
            )
          '';
        };
    }
  );
}
