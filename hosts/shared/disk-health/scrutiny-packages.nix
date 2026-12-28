{ pkgs }:
let
  version = "0.11.0";
  release = "https://github.com/AnalogJ/scrutiny/releases/download/v${version}";
  platforms = [ "x86_64-linux" ];
  web = pkgs.fetchurl {
    url = "${release}/scrutiny-web-linux-amd64";
    hash = "sha256-+DjH9qMaUulTh3+wlTCR5AIf78DY1N17H00V5juKVfA=";
  };
  frontend = pkgs.fetchurl {
    url = "${release}/scrutiny-web-frontend.tar.gz";
    hash = "sha256-ZfjPnETjyFogkqcD/UzeKpTsIIPuwQaDhmvnbMHHn88=";
  };
  collector = pkgs.fetchurl {
    url = "${release}/scrutiny-collector-metrics-linux-amd64";
    hash = "sha256-MUWMuqEwre7/myBhH3lu0/hGs5LBz+5VMfaBQPVUSoE=";
  };
in
{
  web =
    pkgs.runCommand "scrutiny-${version}"
      {
        meta = {
          inherit platforms;
          mainProgram = "scrutiny";
        };
      }
      ''
        install -Dm755 ${web} "$out/bin/scrutiny"
        mkdir -p "$out/share/scrutiny"
        tar -xzf ${frontend} --strip-components=1 -C "$out/share/scrutiny"
        test -s "$out/share/scrutiny/index.html"
      '';

  collector =
    pkgs.runCommand "scrutiny-collector-${version}"
      {
        nativeBuildInputs = [ pkgs.makeWrapper ];
        meta = {
          inherit platforms;
          mainProgram = "scrutiny-collector-metrics";
        };
      }
      ''
        install -Dm755 ${collector} "$out/bin/scrutiny-collector-metrics"
        wrapProgram "$out/bin/scrutiny-collector-metrics" \
          --prefix PATH : ${pkgs.lib.makeBinPath [ pkgs.smartmontools ]}
      '';
}
