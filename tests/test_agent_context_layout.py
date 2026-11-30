import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "bin/check-agent-context-layout"
CONTEXT = ROOT / "bin/hey.d/agent/context"


class AgentContextLayoutTests(unittest.TestCase):
    def test_rejects_legacy_instruction_and_skill_paths(self):
        for path in (
            "CLAUDE.md",
            "modules/desktop/term/CLAUDE.md",
            ".pi/skills/example/SKILL.md",
            ".claude/skills/example/SKILL.md",
            "nested/.pi/skills/example/scripts/run.sh",
            "nested/.claude/skills/example",
        ):
            with self.subTest(path=path):
                result = subprocess.run(
                    ["bash", str(CHECK), path], capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn(path, result.stderr)

    def test_accepts_canonical_paths_and_unrelated_runtime_config(self):
        result = subprocess.run(
            [
                "bash",
                str(CHECK),
                "AGENTS.md",
                "modules/desktop/term/AGENTS.md",
                ".agents/skills/example/SKILL.md",
                "nested/.agents/skills/example/scripts/run.sh",
                ".pi/prompts/example.md",
                ".claude/settings.json",
                "docs/CLAUDE.md.example",
                "config/agents/core.md",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class AgentExecutorContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="agent context ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = self.root / "tools"
        self.tools.mkdir()
        # Only the OS observation commands exist. Nix, mise, credential tools,
        # and network clients are absent from the fallback's PATH.
        bash = shutil.which("bash")
        for name in ("bash", "tr"):
            (self.tools / name).symlink_to(shutil.which(name))
        for name, body in {
            "uname": 'case "$1" in -n) echo "$TEST_HOSTNAME";; -s) echo "$TEST_KERNEL";; -m) echo "$TEST_ARCH";; *) exit 91;; esac',
            "sw_vers": 'case "$1" in -productName) echo macOS;; -productVersion) echo 26.1;; *) exit 92;; esac',
        }.items():
            path = self.tools / name
            path.write_text(f"#!{bash}\nset -eu\n{body}\n")
            path.chmod(0o755)
        self.os_release = self.root / "os-release"
        self.command = self.root / "bin/hey.d/agent/context"
        self.command.parent.mkdir(parents=True)
        # Redirect only the system file boundary, not the detection logic.
        self.command.write_text(
            CONTEXT.read_text()
            .replace("/etc/os-release", shlex.quote(str(self.os_release)))
            .replace("#!/usr/bin/env bash", f"#!{bash}", 1)
        )
        self.command.chmod(CONTEXT.stat().st_mode)
        self.env = {
            "PATH": str(self.tools),
            "HOME": str(self.root),
            "TEST_HOSTNAME": "meshify",
            "TEST_KERNEL": "Linux",
            "TEST_ARCH": "x86_64",
            "HOSTNAME": "nuc",
            "FLAKE_HOST": "nuc",
        }

    def run_context(self, hostname="meshify", kernel="Linux", os_id="omarchy", **env):
        self.os_release.write_text(f'ID={os_id}\nPRETTY_NAME="Fixture {os_id}"\n')
        result = subprocess.run(
            [str(self.command)],
            cwd=self.root,
            env=self.env | {"TEST_HOSTNAME": hostname, "TEST_KERNEL": kernel} | env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return dict(line.split(": ", 1) for line in result.stdout.splitlines())

    def test_managed_hosts_use_observed_os_and_hostname_not_target(self):
        for hostname, kernel, os_id, host, guide, method in (
            (
                "meshify",
                "Linux",
                "omarchy",
                "meshify",
                "hosts/meshify/omarchy/README.md",
                "Arch/Omarchy",
            ),
            (
                "Meshify.lan",
                "Linux",
                "arch",
                "meshify",
                "hosts/meshify/omarchy/README.md",
                "Arch/Omarchy",
            ),
            (
                "Mac",
                "Darwin",
                "",
                "mactraitorpro",
                "hosts/mactraitorpro/AGENTS.md",
                "nix-darwin",
            ),
            (
                "MacTraitor-Pro.local",
                "Darwin",
                "",
                "mactraitorpro",
                "hosts/mactraitorpro/AGENTS.md",
                "nix-darwin",
            ),
            (
                "mactraitorpro",
                "Darwin",
                "",
                "mactraitorpro",
                "hosts/mactraitorpro/AGENTS.md",
                "nix-darwin",
            ),
            (
                "Seqeratop",
                "Darwin",
                "",
                "seqeratop",
                "hosts/seqeratop/AGENTS.md",
                "nix-darwin",
            ),
            (
                "L19W56QXR4",
                "Darwin",
                "",
                "seqeratop",
                "hosts/seqeratop/AGENTS.md",
                "nix-darwin",
            ),
            ("NUC.lan", "Linux", "nixos", "nuc", "hosts/nuc/AGENTS.md", "NixOS"),
            ("unas", "Linux", "nixos", "unas", "hosts/unas/AGENTS.md", "NixOS"),
        ):
            with self.subTest(hostname=hostname):
                fields = self.run_context(hostname, kernel, os_id, TEST_ARCH="aarch64")
                self.assertEqual(fields["Hostname"], hostname)
                self.assertEqual(fields["Architecture"], "aarch64")
                self.assertEqual(
                    fields["OS"],
                    "macOS 26.1 (Darwin)"
                    if kernel == "Darwin"
                    else f"Fixture {os_id} (Linux)",
                )
                self.assertEqual(fields["Executor"], "managed host")
                self.assertEqual(fields["Managed host"], host)
                self.assertEqual(fields["Guide"], guide)
                self.assertTrue((ROOT / guide).is_file())
                self.assertIn(method, fields["Management"])
                self.assertEqual(
                    fields["Deployment target override"],
                    "FLAKE_HOST=nuc (target only, not executor identity)",
                )

    def test_orb_precedes_managed_host_and_unknown_stays_unknown(self):
        for hostname, kernel, os_id in (
            ("meshify", "Linux", "omarchy"),
            ("nuc", "Linux", "nixos"),
            ("Mac", "Darwin", ""),
            ("container-123", "Linux", "ubuntu"),
        ):
            with self.subTest(hostname=hostname):
                fields = self.run_context(hostname, kernel, os_id, AMP_ORB="1")
                self.assertEqual(fields["Executor"], "Amp Orb")
                self.assertEqual(fields["Managed host"], "unknown")
                self.assertEqual(fields["Hostname"], hostname)
                self.assertEqual(
                    fields["Guide"], "docs/validation.md#orb-lifecycle-checks"
                )
        for hostname, kernel, os_id in (
            ("new-host", "Linux", "nixos"),
            ("new-mac", "Darwin", ""),
            ("nuc", "Linux", "arch"),
            ("meshify", "Linux", "nixos"),
            ("Mac", "Linux", "ubuntu"),
            ("meshify", "FreeBSD", ""),
        ):
            with self.subTest(unknown=hostname, kernel=kernel, os_id=os_id):
                fields = self.run_context(hostname, kernel, os_id, AMP_ORB="0")
                self.assertEqual(fields["Executor"], "unknown")
                self.assertEqual(fields["Managed host"], "unknown")
                self.assertEqual(fields["Guide"], "AGENTS.md")
                self.assertIn("Do not assume NixOS", fields["Management"])
        self.os_release.unlink()
        result = subprocess.run(
            [str(self.command)], env=self.env, capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OS: Linux (Linux)\n", result.stdout)
        self.assertIn("Executor: unknown\n", result.stdout)

    def test_direct_fallback_needs_neither_mise_nor_nix(self):
        fields = self.run_context(FLAKE_HOST="")
        self.assertEqual(fields["Executor"], "managed host")
        self.assertEqual(
            fields["Deployment target override"],
            "FLAKE_HOST=(unset) (target only, not executor identity)",
        )
        self.assertIsNone(shutil.which("nix", path=str(self.tools)))
        self.assertIsNone(shutil.which("mise", path=str(self.tools)))


if __name__ == "__main__":
    unittest.main()
