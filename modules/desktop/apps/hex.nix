{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  cfg = config.modules.desktop.apps.hex;
  settingsFile = pkgs.writeText "hex-managed-settings.json" (builtins.toJSON cfg.settings);
  signedApp = "${config.user.home}/Applications/Hex.app";
  hexExecutable =
    if cfg.signingIdentity == null then "${pkgs.my.hex}/bin/hex" else "${signedApp}/Contents/MacOS/hex";
  vocabularyFiles = lib.concatMap (
    name:
    let
      words = ../../../hosts/shared/secrets + "/hex-words-${name}.age";
    in
    [ "${../../../hosts/shared/secrets + "/hex-vocabulary-${name}.age"}" ]
    ++ lib.optional (builtins.pathExists words) "${words}"
  ) cfg.vocabularySecrets;
  signingSource = pkgs.writeText "hex-signing-source" "${pkgs.my.hex}\n${cfg.signingIdentity}\n";
in
{
  options.modules.desktop.apps.hex = {
    enable = lib.my.mkBoolOpt false;
    signingIdentity = lib.mkOption {
      type = lib.types.nullOr (lib.types.strMatching "[0-9A-Fa-f]{40}");
      default = null;
      description = ''
        SHA-1 fingerprint of an existing code-signing identity in the user's
        Keychain. Activation signs a copy in ~/Applications/Hex.app outside
        the Nix store. Null installs the package's ad-hoc-signed app instead.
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
    settings = lib.mkOption {
      type = lib.types.attrsOf lib.types.anything;
      default = { };
      description = ''
        Preferences applied on activation using Hex's dotted settings keys.
        Unlisted preferences remain local. Do not put credentials here:
        these values are readable in the Nix store.
      '';
    };
  };

  config = lib.optionalAttrs isDarwin (
    lib.mkIf cfg.enable {
      # Do not register the ad-hoc app alongside the locally signed app.
      environment.systemPackages = [
        (
          if cfg.signingIdentity == null then
            pkgs.my.hex
          else
            pkgs.writeShellScriptBin "hex" ''
              exec ${lib.escapeShellArg hexExecutable} "$@"
            ''
        )
      ];
      home.configFile."hex/managed-settings.json".source = settingsFile;

      # BetterDisplay's volume-key control remaps Volume Down to F13, then eats
      # F13 (the pedal) as volume down. Keep it off; brightness keys still work.
      # BetterDisplay reads this at launch.
      system.defaults.CustomUserPreferences."pro.betterdisplay.BetterDisplay".audioMediaKeyDisabled =
        true;

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation = {
            hexSettings =
              lib.hm.dag.entryAfter
                ([ "linkGeneration" ] ++ lib.optional (cfg.signingIdentity != null) "hexSigning")
                ''
                  # Use the running app's settings API; leave unlisted keys local.
                  # After an upgrade the old app may still be running with an older
                  # control protocol; warn instead of failing the whole switch.
                  run ${lib.escapeShellArg hexExecutable} settings apply ${settingsFile} \
                    || echo "Hex settings: skipped; restart Hex, then re-run activation" >&2
                '';
          }
          // lib.optionalAttrs (cfg.vocabularySecrets != [ ]) {
            # Decrypt here, not via the agenix launchd agent, which is not ordered
            # with activation. Plaintext stays in memory; skip, never fail activation.
            hexVocabulary = lib.hm.dag.entryAfter [ "hexSettings" ] ''
              if [[ -v DRY_RUN ]]; then
                echo "Hex words: would merge ${lib.concatStringsSep ", " cfg.vocabularySecrets}"
              else
                ${pkgs.python3}/bin/python3 ${../../../config/hex/sync-words.py} \
                  --age ${pkgs.age}/bin/age ${lib.escapeShellArgs vocabularyFiles} \
                  || echo "Hex words: skipped; re-run activation with Hex open and its identity available" >&2
              fi
            '';
          }
          // lib.optionalAttrs (cfg.signingIdentity != null) {
            hexSigning = lib.hm.dag.entryAfter [ "copyApps" ] ''
              (
                set -e
                app=${lib.escapeShellArg signedApp}
                if [[ -v DRY_RUN ]]; then
                  echo "Hex signing: would sign and install $app"
                  exit 0
                fi
                marker="$app/Contents/Resources/nix-signing-source"
                requirement=${lib.escapeShellArg ''identifier "anomaly.hex" and certificate leaf = H"${cfg.signingIdentity}"''}
                if /usr/bin/cmp -s ${signingSource} "$marker" &&
                    /usr/bin/codesign --verify --deep --strict -R="$requirement" "$app"; then
                  echo "Hex signing: installed app already matches the package and identity"
                  exit 0
                fi
                if [ -e "$app" ] && [ ! -f "$marker" ]; then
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
                source_app=${pkgs.my.hex}/Applications/Hex.app
                /usr/bin/ditto "$source_app" "$stage/Hex.app"
                /bin/chmod -R u+w "$stage/Hex.app"
                /bin/cp ${signingSource} "$stage/Hex.app/Contents/Resources/nix-signing-source"
                /usr/bin/codesign --display --entitlements :- "$source_app" > "$stage/entitlements.plist" 2>/dev/null
                /usr/bin/codesign --force --sign ${cfg.signingIdentity} \
                  --entitlements "$stage/entitlements.plist" "$stage/Hex.app"
                /usr/bin/codesign --verify --deep --strict -R="$requirement" "$stage/Hex.app"

                # Finish signing before touching the installed app. Keep the old
                # copy until the replacement is in place; never edit store files.
                if [ -e "$app" ]; then
                  /bin/mv "$app" "$stage/previous.app"
                fi
                /bin/mv "$stage/Hex.app" "$app"
                echo "Hex signing: installed $app; restart Hex to use this build"
              )
            '';
          };
        };
    }
  );
}
