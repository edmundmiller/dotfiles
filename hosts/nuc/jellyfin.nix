{ lib, pkgs, ... }:
let
  libraries = [
    "/data/media/video/movies"
    "/data/media/video/shows"
  ];
  live = "/var/lib/jellyfin-12/live";
  setup = "${pkgs.python3.interpreter} -I ${./jellyfin-setup.py}";
in
{
  # The i5-10210U has Gen9.5 graphics. Newer OpenCL runtimes dropped it.
  hardware.graphics = {
    enable = true;
    extraPackages = [
      pkgs.intel-media-driver
      pkgs.intel-compute-runtime-legacy1
    ];
  };

  # Direct play is negotiated by the client. Only fallback streams use VAAPI.
  services.jellyfin = {
    package = pkgs.unstable.jellyfin;
    forceEncodingConfig = true;
    hardwareAcceleration = {
      enable = true;
      type = "vaapi";
      device = "/dev/dri/renderD128";
    };
    transcoding = {
      enableHardwareEncoding = true;
      hardwareEncodingCodecs.hevc = true;
      hardwareDecodingCodecs = {
        h264 = true;
        hevc = true;
        hevc10bit = true;
        mpeg2 = true;
        vp9 = true;
      };
      enableToneMapping = true;
      enableSubtitleExtraction = true;
      throttleTranscoding = true;
    };
  };

  # NixOS stops the old unit before starting its replacement. Leave the
  # original tree in place for 10.11 rollback, including config and plugins.
  systemd.services.jellyfin-prepare-12 = {
    unitConfig.ConditionPathExists = "!${live}";
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      User = "jellyfin";
      Group = "jellyfin";
      StateDirectory = "jellyfin-12";
      StateDirectoryMode = "0700";
      ReadOnlyPaths = [ "/var/lib/jellyfin" ];
      TimeoutStartSec = "10min";
    };
    script = ''
      set -eu
      test "$(${pkgs.systemd}/bin/systemctl show jellyfin.service -p MainPID --value)" = 0
      source=/var/lib/jellyfin
      test -s "$source/config/system.xml"
      test -s "$source/data/jellyfin.db"
      stage=$(mktemp -d "$STATE_DIRECTORY/copy.XXXXXXXX")
      cp -a --reflink=auto "$source/." "$stage/"
      ${pkgs.diffutils}/bin/diff -qr --no-dereference "$source" "$stage"
      test "$(${pkgs.sqlite}/bin/sqlite3 -readonly "$stage/data/jellyfin.db" 'PRAGMA quick_check')" = ok
      # Keep plugin configuration but don't load pre-12 plugin assemblies.
      for dll in "$stage"/plugins/*/*.dll; do
        if test -f "$dll"; then
          mkdir -p "$stage/plugins-pre12"
          mv "$(dirname "$dll")" "$stage/plugins-pre12/"
        fi
      done
      mv -T "$stage" ${live}
    '';
  };

  systemd.services.jellyfin = {
    requires = [ "jellyfin-prepare-12.service" ];
    after = [ "jellyfin-prepare-12.service" ];
    unitConfig.RequiresMountsFor = libraries;
    bindsTo = [
      "data-media-video-movies.mount"
      "data-media-video-shows.mount"
    ];
    serviceConfig = {
      # Preserve absolute paths in the migrated database without letting
      # the new server write into the previous generation's data.
      BindPaths = [ "${live}:/var/lib/jellyfin" ];
      SupplementaryGroups = [ "render" ];
      ReadOnlyPaths = libraries;
    };
    preStart = lib.mkBefore (
      lib.concatMapStringsSep "\n" (path: ''
        actual=$(${pkgs.util-linux}/bin/findmnt --noheadings --raw --mountpoint ${lib.escapeShellArg path} --output SOURCE,FSTYPE)
        if [ "$actual" != ${lib.escapeShellArg "unas.home:${path} nfs4"} ]; then
          echo ${lib.escapeShellArg "Refusing Jellyfin access without the NAS NFS mount at ${path}"} >&2
          exit 1
        fi
      '') libraries
    );
  };

  # Keep the vault token with root. systemd copies just the login into the
  # setup unit, then removes both runtime directories when the job exits.
  systemd.services.jellyfin-moni-vault = {
    after = [ "jellyfin-playback-check.service" ];
    requires = [ "jellyfin-playback-check.service" ];
    unitConfig.ConditionPathExists = "!${live}/.moni-verified";
    unitConfig.StopWhenUnneeded = true;
    path = [
      pkgs._1password-cli
      pkgs.jq
    ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      TimeoutStartSec = "3min";
      LoadCredential = "op:/etc/opnix-token";
      RuntimeDirectory = "jellyfin-moni";
      RuntimeDirectoryMode = "0700";
      LimitCORE = 0;
      UMask = "0077";
      StandardOutput = "null";
      StandardError = "journal";
    };
    script = ''
      set -euo pipefail
      exec 3>&2 2>/dev/null
      export HOME="$RUNTIME_DIRECTORY" OP_CACHE=false
      OP_SERVICE_ACCOUNT_TOKEN=$(cat "$CREDENTIALS_DIRECTORY/op")
      export OP_SERVICE_ACCOUNT_TOKEN
      title='Jellyfin moni'
      # Only fixed messages may reach the journal. Never print CLI errors,
      # item contents or the vault token, even on failed writes.
      # No command substitutions or pipes around op: a background child
      # holding a pipe open can block the shell even after op has exited.
      vault() {
        local step=$1 error status
        shift
        echo "Jellyfin login: $step" >&3
        timeout -k 3s 30s op "$@" 3>&- 2>"$RUNTIME_DIRECTORY/error" || {
          status=$?
          error=$(<"$RUNTIME_DIRECTORY/error")
          if [ "$status" = 124 ]; then echo '1Password request timed out' >&3; fi
          case "''${error,,}" in
            *permission*|*forbidden*|*denied*|*not\ authorized*|*403*) echo '1Password denied access' >&3 ;;
            *rate\ limit*|*429*) echo '1Password rate limit' >&3 ;;
            *unauthorized*|*401*|*invalid\ token*) echo '1Password authentication failed' >&3 ;;
          esac
          return 1
        }
      }
      vault list item list --vault Agents --format json > "$RUNTIME_DIRECTORY/items"
      count=$(jq -e --arg title "$title" '[.[] | select(.title == $title)] | length' "$RUNTIME_DIRECTORY/items")
      if [ "$count" = 0 ]; then
        vault create item create --vault Agents --category login --title "$title" \
          --url https://jellyfin.cinnamon-rooster.ts.net --generate-password=32,letters,digits username=monimiller >/dev/null || {
          echo 'Cannot create Jellyfin moni in Agents' >&3
          exit 1
        }
      elif [ "$count" != 1 ]; then
        echo 'Multiple Jellyfin moni items in Agents' >&3
        exit 1
      fi
      vault username read 'op://Agents/Jellyfin moni/username' > "$RUNTIME_DIRECTORY/username"
      if [ "$(<"$RUNTIME_DIRECTORY/username")" != monimiller ]; then
        echo 'Cannot verify Jellyfin moni username' >&3
        exit 1
      fi
      if ! vault password read --no-newline 'op://Agents/Jellyfin moni/password' > "$RUNTIME_DIRECTORY/password" ||
          [ "$(wc -c < "$RUNTIME_DIRECTORY/password")" -lt 24 ]; then
        echo 'Cannot read a Jellyfin moni password of at least 24 characters' >&3
        exit 1
      fi
    '';
  };

  systemd.services.jellyfin-moni = {
    wantedBy = [ "multi-user.target" ];
    after = [ "jellyfin-moni-vault.service" ];
    requires = [ "jellyfin-moni-vault.service" ];
    unitConfig.ConditionPathExists = "!${live}/.moni-verified";
    serviceConfig = {
      Type = "oneshot";
      User = "jellyfin";
      Group = "jellyfin";
      TimeoutStartSec = "3min";
      LoadCredential = "password:/run/jellyfin-moni/password";
      WorkingDirectory = live;
      ExecStopPost = "${setup} cleanup";
      LimitCORE = 0;
      UMask = "0077";
    };
    script = ''
      ${setup} < "$CREDENTIALS_DIRECTORY/password"
      touch .moni-verified
    '';
  };

  systemd.services.jellyfin-network-check = {
    wantedBy = [ "jellyfin.service" ];
    after = [ "jellyfin-playback-check.service" ];
    partOf = [ "jellyfin.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      DynamicUser = true;
      TimeoutStartSec = "2min";
    };
    script = ''
      set -eo pipefail
      lan=$(${pkgs.iproute2}/bin/ip -j -4 addr show dev eno1 | ${pkgs.jq}/bin/jq -er '.[0].addr_info[0].local')
      for url in "http://$lan:8096" https://jellyfin.cinnamon-rooster.ts.net; do
        ${pkgs.curl}/bin/curl -fsS --retry 10 --retry-all-errors --retry-delay 3 --max-time 5 "$url/health" | grep -qx Healthy
      done
    '';
  };

  # Rollout reports this unit independently: a failed GPU probe must not stop
  # direct play. Check the live index without minting an admin token.
  systemd.services.jellyfin-playback-check = {
    wantedBy = [ "jellyfin.service" ];
    after = [ "jellyfin.service" ];
    partOf = [ "jellyfin.service" ];
    serviceConfig = {
      Type = "oneshot";
      RemainAfterExit = true;
      TimeoutStartSec = "12min";
      User = "jellyfin";
      Group = "jellyfin";
      SupplementaryGroups = [ "render" ];
      ReadOnlyPaths = libraries;
    };
    script = ''
      set -eo pipefail
      for attempt in $(seq 1 200); do
        if ${pkgs.curl}/bin/curl -fs --max-time 3 http://127.0.0.1:8096/health | grep -qx Healthy; then
          break
        fi
        test "$attempt" -lt 200
        sleep 2
      done
      ${pkgs.curl}/bin/curl -fsS --max-time 5 http://127.0.0.1:8096/System/Info/Public |
        ${pkgs.jq}/bin/jq -e '.StartupWizardCompleted and (.Version | startswith("${pkgs.unstable.jellyfin.version}."))' >/dev/null
      for root in ${lib.escapeShellArgs libraries}; do
        count=$(${pkgs.sqlite}/bin/sqlite3 -readonly ${live}/data/jellyfin.db \
          "SELECT count(*) FROM BaseItems WHERE Path LIKE '$root/%' AND Type IN ('MediaBrowser.Controller.Entities.TV.Episode', 'MediaBrowser.Controller.Entities.Movies.Movie');")
        echo "$root: $count indexed videos"
        test "$count" -gt 0
      done
      ${pkgs.unstable.jellyfin-ffmpeg}/bin/ffmpeg -nostdin -v error -xerror \
        -init_hw_device vaapi=va:/dev/dri/renderD128 -init_hw_device opencl=ocl@va \
        -filter_hw_device va -f lavfi -i testsrc2=size=1280x720:rate=24 \
        -vf format=nv12,hwupload -frames:v 24 -c:v h264_vaapi -f null -
    '';
  };
}
