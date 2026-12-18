{
  config,
  inputs,
  pkgs,
  ...
}:
let
  serial = "/dev/amp-note4c-port/serial";
  python = pkgs.python3.withPackages (ps: [
    ps.pillow
    ps.pyserial
    (ps.toPythonModule pkgs.esptool)
  ]);
  # Immutable application source and integrity-locked dependencies. Like the
  # other network-dependent NUC packages, build only in the relaxed sandbox;
  # installation/network bootstrap never happens inside the running service.
  application = pkgs.stdenvNoCC.mkDerivation {
    pname = "note4c-household-voice";
    version = inputs.family-ops.shortRev;
    src = inputs.family-ops + /infra/tailnet/devices/note4c;
    nativeBuildInputs = [
      pkgs.nodejs_24
      pkgs.cacert
    ];
    __noChroot = true;
    dontFixup = true;
    buildPhase = ''
      export HOME="$TMPDIR/home"
      mkdir -p "$HOME"
      cd voice
      npm exec --yes --package=pnpm@12.6.0 -- pnpm install --frozen-lockfile --config.manage-package-manager-versions=false
      npm exec --yes --package=pnpm@12.6.0 -- pnpm check
      cd ..
    '';
    installPhase = ''
      mkdir -p "$out"
      cp note4c.py "$out/"
      cp -R voice "$out/voice"
    '';
  };
in
{
  systemd.paths.note4c-voice = {
    wantedBy = [ "multi-user.target" ];
    pathConfig.PathExists = serial;
  };

  systemd.services.note4c-voice = {
    description = "Note 4C production household push-to-talk (OpenRouter / ElevenLabs)";
    wants = [ "network-online.target" ];
    after = [
      "network-online.target"
      "systemd-udev-settle.service"
    ];
    path = [
      pkgs.nodejs_24
      pkgs.ffmpeg
      pkgs.fontconfig
      pkgs.dejavu_fonts
    ];
    environment = {
      NOTE4C_PYTHON = "${python}/bin/python3";
      FONTCONFIG_FILE = pkgs.makeFontsConf { fontDirectories = [ pkgs.dejavu_fonts ]; };
      PYTHONDONTWRITEBYTECODE = "1";
    };
    serviceConfig = {
      # The export can disappear between a failed invocation and its retry.
      ExecCondition = "${pkgs.coreutils}/bin/test -e ${serial}";
      ExecStart = "${pkgs.nodejs_24}/bin/node ${application}/voice/production-cli.ts --allow-device --allow-live-providers --production-host";
      LoadCredential = [
        "openrouter:${config.age.secrets.note4c-openrouter-api-key.path}"
        "home-assistant:${config.age.secrets.ha-service-token.path}"
        "notion:/home/emiller/.config/note4c/notion-token"
      ];
      SupplementaryGroups = [ "amp-orbs" ];
      Restart = "on-failure";
      RestartSec = 30;
      TimeoutStopSec = 45;
      KillMode = "control-group";
      UMask = "0077";
      LimitCORE = 0;
      CoredumpFilter = "0x0";
      MemorySwapMax = 0;
      MemoryMax = "512M";
      PrivateTmp = true;
      ProtectSystem = "strict";
      ProtectHome = "read-only";
      NoNewPrivileges = true;
      ProtectKernelTunables = true;
      ProtectKernelModules = true;
      ProtectControlGroups = true;
      RestrictSUIDSGID = true;
      RestrictAddressFamilies = [
        "AF_UNIX"
        "AF_INET"
        "AF_INET6"
      ];
      DevicePolicy = "closed";
      DeviceAllow = [ "${serial} rw" ];
    };
  };
}
