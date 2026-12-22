import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "hosts/meshify/omarchy/local/bin/pi-roam-desktop"


class PiRoamDesktopTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        tools = self.work / "bin"
        tools.mkdir()
        self.log = self.work / "calls"
        self.env = os.environ | {
            "PATH": f"{tools}:/usr/bin:/bin",
            "TEST_CALLS": str(self.log),
            "TEST_CURL_COUNT": str(self.work / "curl-count"),
            "TEST_SERVICE_EXIT": "0",
            "TEST_CURL_FAILURES": "0",
        }
        scripts = {
            "systemctl": 'printf "service %s\\n" "$*" >> "$TEST_CALLS"\nexit "$TEST_SERVICE_EXIT"\n',
            "curl": '''n=0
if [ -f "$TEST_CURL_COUNT" ]; then read -r n < "$TEST_CURL_COUNT"; fi
n=$((n + 1))
printf '%s\\n' "$n" > "$TEST_CURL_COUNT"
printf 'http %s\\n' "$*" >> "$TEST_CALLS"
# An unsigned-in page may return 401. --fail would incorrectly reject it.
for arg; do if [ "$arg" = --fail ] || [ "$arg" = -f ]; then exit 22; fi; done
if [ "$n" -le "$TEST_CURL_FAILURES" ]; then exit 7; fi
''',
            "omarchy-launch-webapp": 'printf "browser %s\\n" "$*" >> "$TEST_CALLS"\n',
        }
        for name, script in scripts.items():
            executable = tools / name
            executable.write_text("#!/bin/sh\nset -eu\n" + script)
            executable.chmod(0o755)

    def launch(self):
        return subprocess.run([str(LAUNCHER)], env=self.env, capture_output=True, text=True, timeout=5)

    def test_opens_local_sign_in_page_after_starting_managed_service(self):
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text().splitlines()
        self.assertEqual(calls[0], "service --user start pi-roam.service")
        self.assertEqual(calls[-1], "browser http://127.0.0.1:8799/")
        self.assertEqual(len(calls), 3)

    def test_service_failure_does_not_open_a_browser_or_probe_http(self):
        self.env["TEST_SERVICE_EXIT"] = "7"
        result = self.launch()
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), ["service --user start pi-roam.service"])

    def test_waits_for_server_to_answer_before_opening_browser(self):
        self.env["TEST_CURL_FAILURES"] = "1"
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.log.read_text().splitlines()
        self.assertEqual(sum(line.startswith("http ") for line in calls), 2)
        self.assertEqual(sum(line.startswith("browser ") for line in calls), 1)
        self.assertTrue(calls[-1].startswith("browser "))


class PiRoamIntegrationTests(unittest.TestCase):
    def test_manifest_sources_have_declared_modes(self):
        root = ROOT / "hosts/meshify/omarchy"
        manifest = json.loads((root / "manifest.json").read_text())
        entries = [
            entry for entry in manifest["files"]
            if "pi-roam" in entry["source"] or entry["source"].startswith("config/pi/")
        ]
        self.assertEqual(len(entries), 6)
        for entry in entries:
            with self.subTest(source=entry["source"]):
                self.assertEqual(
                    (root / entry["source"]).stat().st_mode & 0o777,
                    int(entry["sourceMode"], 8),
                )


class PiRoamNativeLauncherTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.app = self.home / ".config/dotfiles/packages/pi-roam-native"
        self.launcher = ROOT / "hosts/meshify/omarchy/local/bin/pi-roam-native"

    def launch(self):
        return subprocess.run(
            [str(self.launcher)], env=os.environ | {"HOME": str(self.home)},
            capture_output=True, text=True, timeout=5,
        )

    def test_missing_dependencies_give_recovery_command(self):
        result = self.launch()
        self.assertEqual(result.returncode, 1)
        self.assertIn("npm ci --ignore-scripts", result.stderr)
        self.assertIn(str(self.app), result.stderr)

    @unittest.skipUnless(Path("/usr/bin/node").exists(), "Meshify's system Node.js is required")
    def test_invokes_pinned_runner_with_absolute_entry_and_local_commands(self):
        cli = self.app / "node_modules/@just-be/effect-rune/cli/main.js"
        cli.parent.mkdir(parents=True)
        cli.write_text(
            "console.log(JSON.stringify({args: process.argv.slice(2), path: process.env.PATH}));\n"
        )
        # Desktop launches need not start in the source checkout.
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        call = json.loads(result.stdout)
        self.assertEqual(call["args"], ["run", str(self.app / "main.ts"), "--prod"])
        self.assertEqual(call["path"].split(":")[:3], [str(self.home / ".local/bin"), "/usr/bin", "/bin"])
