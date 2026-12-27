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
  package = pkgs.my.blood-hex;
  hexExecutable = "${signedApp}/Contents/MacOS/blood-hex";
  vocabularyFiles = lib.concatMap (
    name:
    let
      words = ../../../hosts/shared/secrets + "/hex-words-${name}.age";
    in
    [ "${../../../hosts/shared/secrets + "/hex-vocabulary-${name}.age"}" ]
    ++ lib.optional (builtins.pathExists words) "${words}"
  ) cfg.vocabularySecrets;
  sourceApp = "${package}/Applications/Hex.app";
  requirement = ''identifier "anomaly.hex" and anchor apple generic and certificate leaf[subject.OU] = "5NZ4Q7NXJ4"'';
in
{
  options.modules.desktop.apps.hex = {
    enable = lib.my.mkBoolOpt false;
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
      environment.systemPackages = [
        (pkgs.writeShellScriptBin "hex" ''
          exec ${lib.escapeShellArg hexExecutable} "$@"
        '')
      ];
      home.configFile."hex/managed-settings.json".source = settingsFile;

      launchd.user.agents.hex-shortcuts = {
        serviceConfig = {
          ProgramArguments = [
            (lib.getExe pkgs.my.pedal-meet)
            "--aliases"
          ]
          ++ lib.optional (cfg.settings.second_dictation_hotkey == "f13") "--f13"
          ++ lib.optional (cfg.settings.extra_dictation_hotkeys != [ ]) "--hyper-m";
          KeepAlive = true;
          RunAtLoad = true;
          StandardErrorPath = "${config.user.home}/Library/Logs/hex-shortcuts.log";
        };
      };

      # BetterDisplay's volume-key control remaps Volume Down to F13, then eats
      # F13 (the pedal) as volume down. Keep it off; brightness keys still work.
      # BetterDisplay reads this at launch.
      system.defaults.CustomUserPreferences."pro.betterdisplay.BetterDisplay".audioMediaKeyDisabled =
        true;

      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation = {
            hexSettings = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
              run ${pkgs.python3}/bin/python3 ${../../../config/hex/sync-words.py} \
                --blood ${package}/bin/hex --settings ${settingsFile} \
                --age ${pkgs.age}/bin/age ${lib.escapeShellArgs vocabularyFiles} || exit 1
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
          };
        };
    }
  );
}
