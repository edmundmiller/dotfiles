{
  config,
  lib,
  pkgs,
  isDarwin,
  hostName,
  inputs,
  ...
}:
let
  cfg = config.modules.desktop.apps.hex;
  blood = import ./_hex-blood.nix;
  profile = { inherit (cfg) settings modes; };
  # Everything activation applies; secrets stay ciphertext until then.
  manifest = pkgs.writeText "hex-manifest.json" (
    builtins.toJSON {
      settings = blood.rows profile;
      vocabulary = lib.mapAttrsToList (term: soundsLike: { inherit term soundsLike; }) cfg.vocabulary;
      secrets = secretFiles;
    }
  );
  modeType = lib.types.submodule {
    options = lib.mapAttrs (
      name: default:
      lib.mkOption (
        {
          type =
            if name == "style" then
              lib.types.enum blood.styles
            else if default == null then
              lib.types.nonEmptyStr
            else if builtins.isBool default then
              lib.types.bool
            else if builtins.isList default then
              lib.types.listOf lib.types.str
            else
              lib.types.str;
        }
        // lib.optionalAttrs (default != null) { inherit default; }
      )
    ) blood.modeDefaults;
  };
  signedApp = "${config.user.home}/Applications/Hex.app";
  shortcutsApp = "${config.user.home}/Applications/Hex Shortcuts.app";
  shortcutsExe = lib.getExe pkgs.my.pedal-meet;
  shortcutsId = "dev.edmundmiller.hex-shortcuts";
  shortcutsInfo = pkgs.writeText "hex-shortcuts.plist" (
    lib.generators.toPlist { } {
      CFBundleExecutable = "pedal-meet";
      CFBundleIdentifier = shortcutsId;
      CFBundleName = "Hex Shortcuts";
      CFBundlePackageType = "APPL";
      CFBundleVersion = "1";
      LSBackgroundOnly = true;
    }
  );
  shortcutsSource = pkgs.writeText "hex-shortcuts-source" "${shortcutsExe}\n${shortcutsInfo}\n${cfg.signingIdentity}\n";
  package = pkgs.my.blood-hex;
  hexExecutable = "${signedApp}/Contents/MacOS/blood-hex";
  secretFiles = lib.concatMap (
    name:
    let
      words = ../../../hosts/shared/secrets + "/hex-words-${name}.age";
    in
    [ "${../../../hosts/shared/secrets + "/hex-vocabulary-${name}.age"}" ]
    ++ lib.optional (builtins.pathExists words) "${words}"
  ) cfg.vocabularySecrets;
  syncWords = "${pkgs.python3}/bin/python3 ${../../../config/hex/sync-words.py} --blood ${package}/bin/hex";
  sourceApp = "${package}/Applications/Hex.app";
  requirement = ''identifier "anomaly.hex" and anchor apple generic and certificate leaf[subject.OU] = "5NZ4Q7NXJ4"'';
in
{
  options.modules.desktop.apps.hex = {
    enable = lib.my.mkBoolOpt false;
    signingIdentity = lib.mkOption {
      type = lib.types.nullOr (lib.types.strMatching "[0-9A-Fa-f]{40}");
      default = null;
      description = ''
        SHA-1 fingerprint of the Keychain identity used to sign Hex Shortcuts
        in ~/Applications. Null runs the ad-hoc signed helper from the Nix store.
        Blood Hex itself keeps its vendor signature.
      '';
    };
    vocabularySecrets = lib.mkOption {
      type = lib.types.listOf (
        lib.types.enum [
          "personal"
          "work"
        ]
      );
      default = [ ];
      example = [
        "personal"
        "work"
      ];
      description = ''
        Encrypted lists from hosts/shared/secrets/hex-vocabulary-<name>.age
        and optional hex-words-<name>.age exports to merge on activation.
        Legacy lines are `Term | sounds, like`; exports are Hex words v1 JSON.
        Merging adds vocabulary and sets declared Global replacements, preserving
        other local entries. Removing an entry does not remove it from Hex.
        The host's ~/.ssh/id_ed25519 must be a recipient in secrets.nix.
      '';
    };
    vocabulary = lib.mkOption {
      type = lib.types.attrsOf (lib.types.listOf lib.types.str);
      default = { };
      example = {
        "Pi Roam" = [ "pyroam" ];
      };
      description = ''
        Public terms and their "sounds like" spellings, merged on activation
        after the encrypted lists, which win for the same term. Modules add the
        names of the tools they enable here. Values reach the Nix store, so
        never private or work words.
      '';
    };
    settings = lib.mkOption {
      type = lib.types.attrsOf (
        lib.types.oneOf [
          lib.types.bool
          lib.types.int
          lib.types.str
        ]
      );
      default = { };
      description = ''
        Blood settings rows (`~/.blood-hex/history.sqlite`), rendered at
        evaluation time (booleans become "1"/"0") and written on activation.
        Must include history_retention.
        Activation names undeclared local rows; `sync-words.py --export`
        prints the live profile in this shape. Do not put credentials here:
        these values are readable in the Nix store.
      '';
    };
    modes = lib.mkOption {
      type = lib.types.listOf modeType;
      default = [
        {
          id = "global";
          name = "Global";
          global = true;
        }
      ];
      description = ''
        Dictation modes, replacing Blood's list on activation. Exactly one is
        `global`; others match `apps` (names or bundle IDs) or `hosts`. Fields
        and defaults are in config/hex/dictation-modes.json.
      '';
    };
    shortcuts = {
      f13 = lib.my.mkBoolOpt true;
      hyperM = lib.my.mkBoolOpt true;
    };
  };

  config = lib.optionalAttrs isDarwin (
    lib.mkIf cfg.enable {
      assertions = map (message: {
        assertion = false;
        inherit message;
      }) (blood.errors profile);

      environment.systemPackages = [
        (pkgs.writeShellScriptBin "hex" ''
          exec ${lib.escapeShellArg hexExecutable} "$@"
        '')
      ];

      launchd.user.agents.hex-shortcuts = {
        serviceConfig = {
          ProgramArguments = [
            (if cfg.signingIdentity == null then shortcutsExe else "${shortcutsApp}/Contents/MacOS/pedal-meet")
            "--aliases"
          ]
          ++ lib.optional cfg.shortcuts.f13 "--f13"
          ++ lib.optional cfg.shortcuts.hyperM "--hyper-m";
          KeepAlive = true;
          RunAtLoad = true;
          StandardErrorPath = "${config.user.home}/Library/Logs/hex-shortcuts.log";
        };
      };

      # BetterDisplay's volume-key control remaps Volume Down to F13, then eats
      # F13 (the pedal) as volume down. Keep it off; brightness keys still work.
      # BetterDisplay reads this at launch.
      system.defaults.CustomUserPreferences = {
        "pro.betterdisplay.BetterDisplay".audioMediaKeyDisabled = true;
        # Hex owns the mic (F5) key; macOS Dictation grabs it too.
        "com.apple.assistant.support"."Dictation Enabled" = false;
        "com.apple.HIToolbox".AppleDictationAutoEnable = 0;
      };

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation = {
            hexShortcuts = lib.mkIf (cfg.signingIdentity != null) (
              lib.hm.dag.entryAfter [ "copyApps" ] ''
                (
                  set -e
                  app=${lib.escapeShellArg shortcutsApp}
                  if [[ -v DRY_RUN ]]; then
                    echo "Hex Shortcuts: would sign and install $app"
                    exit 0
                  fi
                  marker="$app/Contents/Resources/nix-signing-source"
                  requirement=${lib.escapeShellArg ''identifier "${shortcutsId}" and certificate leaf = H"${cfg.signingIdentity}"''}
                  if [ -L "$app" ] || { [ -e "$app" ] && [ ! -f "$marker" ]; }; then
                    echo "Hex Shortcuts: refusing to replace unmanaged $app" >&2
                    exit 1
                  fi
                  if /usr/bin/cmp -s ${shortcutsSource} "$marker" &&
                      /usr/bin/codesign --verify --strict -R="$requirement" "$app"; then
                    exit 0
                  fi

                  /bin/mkdir -p "$HOME/Applications"
                  stage=$(/usr/bin/mktemp -d "$HOME/Applications/.hex-shortcuts.XXXXXX")
                  trap '
                    if [ -d "$stage/previous.app" ] && [ ! -e "$app" ]; then
                      /bin/mv "$stage/previous.app" "$app" || exit 1
                    fi
                    /bin/rm -rf "$stage"
                  ' EXIT
                  bundle="$stage/Hex Shortcuts.app"
                  /bin/mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
                  /bin/cp ${shortcutsInfo} "$bundle/Contents/Info.plist"
                  /bin/cp ${shortcutsSource} "$bundle/Contents/Resources/nix-signing-source"
                  /usr/bin/install -m 755 ${lib.escapeShellArg shortcutsExe} "$bundle/Contents/MacOS/pedal-meet"
                  /usr/bin/codesign --force --timestamp=none --sign ${lib.escapeShellArg cfg.signingIdentity} "$bundle"
                  /usr/bin/codesign --verify --strict -R="$requirement" "$bundle"
                  "$bundle/Contents/MacOS/pedal-meet" --self-test
                  if [ -e "$app" ]; then
                    /bin/mv "$app" "$stage/previous.app"
                  fi
                  /bin/mv "$bundle" "$app"
                  # A new build doesn't change the launchd plist anymore.
                  if /bin/launchctl print "gui/$UID/org.nixos.hex-shortcuts" >/dev/null 2>&1; then
                    /bin/launchctl kickstart -k "gui/$UID/org.nixos.hex-shortcuts"
                  fi
                )
              ''
            );
            hexSettings = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
              run ${syncWords} --manifest ${manifest} --age ${pkgs.age}/bin/age \
                ${
                  lib.optionalString (
                    hostName != "seqeratop"
                  ) "--hosts-dir ${lib.escapeShellArg "${inputs.self}/hosts"}"
                } || exit 1
            '';
            # One-time copy of classic Hex meetings; a marker stops repeats.
            hexMeetings = lib.hm.dag.entryAfter [ "hexSettings" ] ''
              run ${syncWords} --import-meetings || exit 1
            '';
            hexSigning = lib.hm.dag.entryAfter [ "copyApps" "hexSettings" ] ''
              (
                set -e
                app=${lib.escapeShellArg signedApp}
                if [[ -v DRY_RUN ]]; then
                  echo "Hex: would install $app"
                  exit 0
                fi
                marker="$app/Contents/Resources/nix-signing-source"
                source_app=${lib.escapeShellArg sourceApp}
                requirement=${lib.escapeShellArg requirement}
                # Keep the ownership marker outside the vendor's sealed resources.
                current=$(/usr/bin/xattr -p org.nixos.blood-hex "$app" 2>/dev/null || true)
                if [ "$current" = "$source_app" ] &&
                    /usr/bin/codesign --verify --deep --strict -R="$requirement" "$app"; then
                  exit 0
                fi
                if [ -e "$app" ] && [ ! -f "$marker" ] && [ -z "$current" ]; then
                  echo "Hex signing: refusing to replace an unmanaged $app" >&2
                  exit 1
                fi

                /bin/mkdir -p "$HOME/Applications"
                stage=$(/usr/bin/mktemp -d "$HOME/Applications/.hex-signing.XXXXXX")
                trap '
                  if [ -d "$stage/previous.app" ] && [ ! -e "$app" ]; then
                    /bin/mv "$stage/previous.app" "$app" || exit 1
                  fi
                  /bin/rm -rf "$stage"
                ' EXIT
                /usr/bin/ditto "$source_app" "$stage/Hex.app"
                /bin/chmod -R u+w "$stage/Hex.app"
                  /usr/bin/xattr -w org.nixos.blood-hex "$source_app" "$stage/Hex.app"
                /usr/bin/codesign --verify --deep --strict -R="$requirement" "$stage/Hex.app"

                # Verify the signature before touching the installed app. Keep the old
                # copy until the replacement is in place; never edit store files.
                if [ -e "$app" ]; then
                  /bin/mv "$app" "$stage/previous.app"
                fi
                /bin/mv "$stage/Hex.app" "$app"
                echo "Hex signing: installed $app; restart Hex to use this build"
              )
            '';
            # macOS keeps Hex's grants against the old signature's requirement, so
            # a new signer leaves stale entries the new app cannot use or replace.
            # Reset them only when the designated requirement changes.
            hexPermissions = lib.hm.dag.entryBetween [ "hexSigning" ] [ "copyApps" "hexSettings" ] ''
              (
                set -e
                app=${lib.escapeShellArg signedApp}
                state="$HOME/.local/state/hex/designated-requirement"
                requirement() {
                  /usr/bin/codesign -d -r- "$1" 2>/dev/null | /usr/bin/sed -n 's/^designated => //p'
                }
                current=$(requirement ${lib.escapeShellArg sourceApp})
                [ -n "$current" ] || exit 0
                previous=$(/bin/cat "$state" 2>/dev/null || true)
                [ -n "$previous" ] || [ ! -e "$app" ] || previous=$(requirement "$app" || true)
                if [ -n "$previous" ] && [ "$previous" != "$current" ]; then
                  if [[ -v DRY_RUN ]]; then
                    echo "Hex: would reset Microphone, Accessibility and Input Monitoring for anomaly.hex"
                    exit 0
                  fi
                  for service in Microphone Accessibility ListenEvent PostEvent; do
                    /usr/bin/tccutil reset "$service" anomaly.hex >/dev/null
                  done
                  echo "Hex: new signature, permissions reset; open Hex and click each Open Settings button"
                fi
                [[ -v DRY_RUN ]] && exit 0
                /bin/mkdir -p "$(/usr/bin/dirname "$state")"
                printf '%s\n' "$current" >"$state"
              )
            '';
          };
        };
    }
  );
}
