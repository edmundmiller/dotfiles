{
  config,
  lib,
  pkgs,
  isDarwin,
  ...
}:
let
  cfg = config.modules.desktop.apps.tinytype;
  app = "${config.user.home}/Applications/TinyType.app";
  sourceApp = "${pkgs.my.tinytype}/Applications/TinyType.app";
  signingSource = pkgs.writeText "tinytype-signing-source" "${pkgs.my.tinytype}\n${cfg.signingIdentity}\n";
  requirement = id: ''identifier "${id}" and certificate leaf = H"${cfg.signingIdentity}"'';
  install = pkgs.writeShellScript "tinytype-install" ''
    set -euo pipefail
    app=${lib.escapeShellArg app}
    marker="$app/Contents/Resources/nix-signing-source"
    appRequirement=${lib.escapeShellArg (requirement "dev.edmundmiller.tinytype")}
    helperRequirement=${lib.escapeShellArg (requirement "dev.edmundmiller.tinytype.focused-text")}
    if /usr/bin/cmp -s ${signingSource} "$marker" &&
        /usr/bin/codesign --verify --deep --strict -R="$appRequirement" "$app"; then
      exit 0
    fi
    if [ -L "$app" ] || { [ -e "$app" ] && [ ! -f "$marker" ]; }; then
      echo "TinyType: refusing to replace unmanaged $app; move it aside and re-run activation" >&2
      exit 0
    fi

    /bin/mkdir -p "$HOME/Applications"
    stage=$(/usr/bin/mktemp -d "$HOME/Applications/.tinytype-signing.XXXXXX")
    trap '
      if [ -d "$stage/previous.app" ] && [ ! -e "$app" ]; then
        /bin/mv "$stage/previous.app" "$app" || exit 1
      fi
      /bin/rm -rf "$stage"
    ' EXIT
    /usr/bin/ditto ${lib.escapeShellArg sourceApp} "$stage/TinyType.app"
    /bin/chmod -R u+w "$stage/TinyType.app"
    /bin/cp ${signingSource} "$stage/TinyType.app/Contents/Resources/nix-signing-source"
    # Same identifiers as scripts/bundle-app.sh; TCC may attribute to either.
    for name in node focused-text; do
      /usr/bin/codesign --force --timestamp=none --sign ${cfg.signingIdentity} \
        --identifier "dev.edmundmiller.tinytype.$name" \
        "$stage/TinyType.app/Contents/Resources/$name"
    done
    /usr/bin/codesign --force --timestamp=none --sign ${cfg.signingIdentity} \
      --identifier dev.edmundmiller.tinytype "$stage/TinyType.app"
    /usr/bin/codesign --verify --deep --strict -R="$appRequirement" "$stage/TinyType.app"
    /usr/bin/codesign --verify --strict -R="$helperRequirement" \
      "$stage/TinyType.app/Contents/Resources/focused-text"

    # Sign before touching the installed app. Quit a running copy so its
    # bundle is not replaced underneath it, then reopen it.
    reopen=
    [ -e "$app" ] || reopen=1
    if /usr/bin/pgrep -f -- "$app/Contents/MacOS/tinytype" >/dev/null; then
      reopen=1
      /usr/bin/osascript -e 'tell application id "dev.edmundmiller.tinytype" to quit' || true
      for _ in $(/usr/bin/seq 1 50); do
        /usr/bin/pgrep -f -- "$app/Contents/MacOS/tinytype" >/dev/null || break
        sleep 0.2
      done
      if /usr/bin/pgrep -f -- "$app/Contents/MacOS/tinytype" >/dev/null; then
        echo "TinyType: still running after 10 s; left the installed app unchanged" >&2
        exit 0
      fi
    fi
    if [ -e "$app" ]; then
      /bin/mv "$app" "$stage/previous.app"
    fi
    /bin/mv "$stage/TinyType.app" "$app"
    /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$app"
    echo "TinyType: installed $app"
    if [ -n "$reopen" ]; then
      /usr/bin/open -g "$app"
    fi
  '';
in
{
  options.modules.desktop.apps.tinytype = {
    enable = lib.my.mkBoolOpt false;
    signingIdentity = lib.mkOption {
      type = lib.types.strMatching "[0-9A-Fa-f]{40}";
      description = ''
        SHA-1 fingerprint of a code-signing identity in the user's login
        Keychain (`security find-identity -v -p codesigning`). Activation
        re-signs a copy of the ad-hoc Nix build at ~/Applications/TinyType.app.
        A certificate gives the app and its focused-text helper stable
        designated requirements, so the Accessibility grant survives rebuilds.
      '';
    };
  };

  config = lib.optionalAttrs isDarwin (
    lib.mkIf cfg.enable {
      # Not in home.packages: copyApps would register a second, ad-hoc-signed
      # TinyType that macOS treats as a different app for Accessibility.
      home-manager.users.${config.user.name} =
        { lib, ... }:
        {
          home.activation.tinytypeSigning = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
            if [[ -v DRY_RUN ]]; then
              echo "TinyType: would sign and install ${app}"
            else
              # A Keychain or signing failure must not abort the whole switch.
              ${install} || echo "TinyType: install skipped; check the signing identity, then re-run activation" >&2
            fi
          '';
        };

      # Our own app, so a launchd agent like Spaceman's rather than a Login
      # Items toggle. TinyType has no launch-at-login setting; it starts paused.
      launchd.user.agents.tinytype.serviceConfig = {
        ProgramArguments = [
          "/usr/bin/open"
          "-g"
          app
        ];
        RunAtLoad = true;
      };
    }
  );
}
