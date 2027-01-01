import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANAGE = ROOT / "hosts/steamdeck/manage"


class SteamDeckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tools = Path(temp.name)
        self.stub("sudo", 'if [[ $1 == tee ]]; then cat > arp; else echo "$@"; fi')

    def stub(self, name, body):
        tool = self.tools / name
        tool.write_text("#!/usr/bin/env bash\nset -eu\n" + body + "\n")
        tool.chmod(0o755)

    def invoke(self, *args, **env):
        return subprocess.run(
            [MANAGE, *args],
            cwd=self.tools,
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": f"{self.tools}:{os.environ['PATH']}", **env},
        )

    def test_guide_returns_to_the_same_stream_and_ignores_other_apps(self):
        self.stub(
            "xprop",
            r"""
case $1:$2 in
  -root:-spy) exit 0 ;;
  -root:-f) echo "${!#}" >>changes ;;
  -root:GAMESCOPECTRL_BASELAYER_APPID)
    read -r base <states
    sed -i '1d' states
    echo "GAMESCOPECTRL_BASELAYER_APPID(CARDINAL) = $base"
    echo 'GAMESCOPE_FOCUSABLE_WINDOWS(CARDINAL) = 58720303, 4204752901, 7625, 33554485, 769, 2137' ;;
  -id:58720303)
    echo 'WM_CLASS(STRING) = "streaming_client", "streaming_client"'
    echo 'STEAM_GAME(CARDINAL) = 4204752901' ;;
  *) exit 1 ;;
esac
""",
        )
        self.stub(
            "tail", "echo 'SteamUI: INFO: onGlobalMenuButtonDown SP BPM_uid0'\n" * 3
        )
        (self.tools / "states").write_text(
            "4204752901, 413091, 769\n769, 4204752901, 413091\n999, 769\n"
        )
        subprocess.run(
            [MANAGE.with_name("fortnite-focus")],
            cwd=self.tools,
            env={**os.environ, "PATH": f"{self.tools}:{os.environ['PATH']}"},
            check=True,
            timeout=5,
        )
        self.assertEqual(
            (self.tools / "changes").read_text().splitlines(),
            ["769, 4204752901, 413091", "4204752901, 413091, 769"],
        )

    def test_firewall_only_allows_deck_sources_including_video_port(self):
        self.stub("hostname", "echo meshify")
        result = self.invoke("firewall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(
            result.stdout.splitlines(),
            [
                f"ufw allow from 192.168.1.{ip} to any port 27031:27036 proto {proto} comment Deck streaming"
                for ip in (60, 241)
                for proto in ("udp", "tcp")
            ]
            + ["ufw status numbered"],
        )

    def test_restore_over_wifi_preserves_the_management_connection(self):
        self.stub("nmcli", "[[ $1 == con && $2 == show ]]")
        self.stub(
            "ssh",
            r"""
[[ $* == *-oStrictHostKeyChecking=yes* && ${*: -3:1} == deck@192.168.1.241 ]]
command=${*: -2}
command=${command//\/etc\/hostname/host}
command=${command//\/sys\/class\/net/dock}
bash -c "$command"
""",
        )
        (self.tools / "host").write_text("steamdeck")
        adapter = self.tools / "dock/enp4s0f3u1u4/address"
        adapter.parent.mkdir(parents=True)
        adapter.write_text("00:e0:4c:68:01:36")
        result = self.invoke("apply", "wifi")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            (self.tools / "arp").read_text().splitlines(),
            [
                "net.ipv4.conf.all.arp_ignore=1",
                "net.ipv4.conf.default.arp_ignore=1",
            ],
        )
        wired, wifi = [
            s for s in result.stdout.splitlines() if s.startswith("nmcli con")
        ]
        self.assertIn("mod Steam Wired Connection", wired)
        self.assertIn("ipv4.addresses 192.168.1.60/24", wired)
        self.assertIn("ipv4.route-metric 50 ", wired)
        self.assertIn("mod Aviato", wifi)
        self.assertIn("ipv4.method auto ipv4.route-metric 600 ", wifi)
        self.assertIn("ipv6.method disabled", wifi)
        adapter.write_text("00:11:22:33:44:55")
        self.assertNotEqual(self.invoke("apply", "wifi").returncode, 0)

    def test_monitor_needs_awake_advertised_and_active_240(self):
        self.stub(
            "hyprctl",
            """
case $* in
  '-j monitors') echo "$MODES" ;;
  '-j getoption misc:vrr') echo '{"int":2}' ;;
  configerrors) exit 0 ;;
esac""",
        )
        panel = {
            "name": "DP-3",
            "width": 3840,
            "height": 2160,
            "scale": 2,
            "refreshRate": 240.016,
            "dpmsStatus": True,
            "availableModes": ["3840x2160@240.02Hz"],
        }
        for drift in (
            {},
            {"dpmsStatus": False},
            {"refreshRate": 120},
            {"availableModes": []},
        ):
            with self.subTest(drift=drift):
                result = self.invoke("monitor", MODES=json.dumps([panel | drift]))
                self.assertEqual(result.returncode == 0, not drift, result.stderr)


if __name__ == "__main__":
    unittest.main()
