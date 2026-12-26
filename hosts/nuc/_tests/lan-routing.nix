{ pkgs, nuc }:
let
  lan = builtins.fromJSON (builtins.readFile ../../home-network.json);
  omarchy = ../../meshify/omarchy;
  # Exercise the real restore and check commands without installing a desktop.
  recovery = pkgs.runCommand "meshify-routing" { nativeBuildInputs = [ pkgs.jq ]; } ''
    mkdir -p "$out/bin"
    cp ${omarchy + "/manage"} "$out/manage"
    jq '{schemaVersion, host, omarchy, packages: [.packages[] | select(.name == "tailscale")],
      files: [], services: [], privateState: [], keyringSecrets: [], manualRecovery: [],
      inventory: {roots: [], omarchyDefaults: [], generated: [], manual: []}}' \
      ${omarchy + "/manifest.json"} > "$out/manifest.json"
    echo '{"schemaVersion":1,"plugins":[]}' > "$out/plugins.lock.json"
    for cmd in pacman systemctl hyprctl omarchy-shell; do
      ln -s ${pkgs.writeShellScript "desktop-stub" "exit 0"} "$out/bin/$cmd"
    done
    ln -s ${pkgs.writeShellScript "omarchy" ''
      if [[ $1 == version ]]; then
        jq -r .omarchy.version "$(dirname "$0")/../manifest.json"
      else
        echo '[]'
      fi
    ''} "$out/bin/omarchy"
  '';
in
pkgs.testers.runNixOSTest {
  name = "nuc-lan-routing";
  # VLAN 1 would give the test control plane addresses in the advertised /24.
  defaults.virtualisation.vlans = [ 2 ];
  nodes.nuc = {
    boot.kernel.sysctl."net.ipv4.ip_forward" = nuc.boot.kernel.sysctl."net.ipv4.ip_forward";
    services.tailscale = {
      inherit (nuc.services.tailscale) enable extraSetFlags;
    };
    users.users.emiller.isNormalUser = true;
    services.headscale = {
      enable = true;
      address = "0.0.0.0";
      port = 8080;
      settings = {
        server_url = "http://nuc:8080";
        dns.base_domain = "test.internal";
        dns.override_local_dns = false;
        derp = {
          urls = [ ];
          server = {
            enabled = true;
            region_id = 999;
            stun_listen_addr = "0.0.0.0:3478";
          };
        };
      };
    };
    networking.firewall.allowedTCPPorts = [ 8080 ];
    environment.systemPackages = [ pkgs.headscale ];
  };
  nodes.meshify = {
    services.tailscale.enable = true;
    networking.interfaces.eth1.ipv4.addresses = [
      {
        address = lan.meshify.lan;
        prefixLength = 24;
      }
    ];
    environment.systemPackages = [ pkgs.jq ];
  };
  testScript = ''
    start_all()
    nuc.wait_for_open_port(8080)
    nuc.succeed("test $(sysctl -n net.ipv4.ip_forward) = 1", "headscale users create test")
    nuc.succeed("headscale preauthkeys -u 1 create --reusable > /tmp/shared/authkey")
    up = "tailscale up --reset --login-server=http://nuc:8080 --auth-key=file:/tmp/shared/authkey --accept-dns=false --timeout=45s"
    nuc.succeed(up, "systemctl restart tailscaled-set.service")
    nuc.wait_until_succeeds("headscale nodes approve-routes -i 1 -r ${lan.subnet}", timeout=30)

    meshify.wait_for_unit("tailscaled.service")
    meshify.succeed(up + " --accept-routes")
    route = "ip route get ${lan.steamdeck.dock.lan}"
    meshify.wait_until_succeeds(route + " | grep 'dev tailscale0'", timeout=30)
    # This guest has no Blood planner; the routing effects are the same in both engines.
    manage = "MESHIFY_OMARCHY_ENGINE=bash PATH=${recovery}/bin:$PATH ${recovery}/manage"
    assert "--accept-routes=false" in meshify.fail(manage + " check --no-secrets 2>&1")
    for _ in range(2):
        meshify.succeed(manage + " restore --no-secrets")
        meshify.succeed("tailscale debug prefs | jq -e '.WantRunning and .RouteAll == false and .CorpDNS == false'")
        for dest in ("${lan.steamdeck.dock.lan}", "${lan.steamdeck.wifi.lan}"):
            meshify.wait_until_succeeds(
                f"ip -j route get {dest} | jq -e '.[0] | .dev == \"eth1\" and .prefsrc == \"${lan.meshify.lan}\" and .gateway == null'",
                timeout=10,
            )
  '';
}
