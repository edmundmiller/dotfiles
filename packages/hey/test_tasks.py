"""Run Bend task implementations against disposable process boundaries."""

import base64
import json
import os
import pty
import select
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parent


class NativeTaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        existing = os.environ.get("HEY_TEST_TASK_BINARY")
        if existing:
            cls.binary = Path(existing)
            return
        cls.build = tempfile.TemporaryDirectory(prefix="hey task build ")
        cls.addClassCleanup(cls.build.cleanup)
        cls.binary = Path(cls.build.name) / "hey-task"
        subprocess.run(
            ["bash", str(SOURCE / "build"), str(cls.binary), "/unused/mise", "task-main.bend"],
            check=True,
        )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hey native project ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / "flake.nix").write_text("{}\n")
        (self.root / "skills").mkdir()
        self.nested = self.root / "nested"
        self.nested.mkdir()
        self.tools = self.root / "tools"
        self.tools.mkdir()
        self.log = self.root / "operations.jsonl"
        self.env = os.environ | {
            "PATH": f"{self.tools}{os.pathsep}{os.environ['PATH']}",
            "MISE_PROJECT_ROOT": str(self.root),
            "FLAKE_DIR": "/wrong-checkout",
            "FLAKE_HOST": "fixture-host",
            "HEY_TEST_LOG": str(self.log),
        }
        for name in ("nix", "mise", "agent-run", "ssh", "systemctl", "nix-store"):
            path = self.tools / name
            path.write_text(
                f"#!{sys.executable}\n"
                "import json, os, pathlib, sys\n"
                "with open(os.environ['HEY_TEST_LOG'], 'a') as log:\n"
                "    log.write(json.dumps([pathlib.Path(sys.argv[0]).name, sys.argv[1:], os.getcwd()]) + '\\n')\n"
                "if os.environ.get('HEY_TEST_FAIL_ARG') in sys.argv[1:]: sys.exit(23)\n"
                "sys.exit(int(os.environ.get('HEY_TEST_EXIT', '0')))\n"
            )
            path.chmod(0o755)

    def run_task(self, *args):
        return subprocess.run(
            [self.binary, *args], cwd=self.nested, env=self.env,
            capture_output=True, text=True, timeout=10,
        )

    def operations(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def run_with_terminal_stderr(self, argv, **kwargs):
        """Run with stderr on a pseudo-terminal; return the result and the terminal bytes."""
        controller, terminal = pty.openpty()
        try:
            result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=terminal, timeout=15, **kwargs)
            written = b""
            while select.select([controller], [], [], 0.2)[0]:
                written += os.read(controller, 4096)
            return result, written
        finally:
            os.close(controller)
            os.close(terminal)

    def test_terminal_stderr_receives_program_status_reports(self):
        env = {k: v for k, v in self.env.items() if k not in ("REX_BLOCK", "HC_TERMINAL_ID", "HEY_PROGRAM_STATUS")}
        result, written = self.run_with_terminal_stderr([self.binary, "show"], cwd=self.nested, env=env)
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"\x1b]7501;state=working:id=hey:app=hey:msg=" + base64.b64encode(b"hey show") + b"\x1b\\", written)
        self.assertTrue(written.endswith(b"\x1b]7501;state=done:id=hey:app=hey:msg=" + base64.b64encode(b"hey show finished") + b"\x1b\\"), written)

        env["HEY_TEST_EXIT"] = "37"
        result, written = self.run_with_terminal_stderr([self.binary, "search", "x"], cwd=self.nested, env=env)
        self.assertEqual(result.returncode, 37)
        self.assertTrue(written.endswith(b"\x1b]7501;state=error:id=hey:app=hey:msg=" + base64.b64encode(b"hey search failed with exit 37") + b"\x1b\\"), written)

        env["HEY_PROGRAM_STATUS"] = "0"
        result, written = self.run_with_terminal_stderr([self.binary, "show"], cwd=self.nested, env=env)
        self.assertNotIn(b"7501", written)
        result = subprocess.run([self.binary, "show"], cwd=self.nested, env=self.env | {"REX_BLOCK": ""}, capture_output=True, timeout=10)
        self.assertNotIn(b"7501", result.stderr)

    def test_search_forwards_one_literal_query_and_propagates_failure(self):
        self.env["HEY_TEST_EXIT"] = "37"
        query = "é a b; $(false)"
        result = self.run_task("search", query)
        self.assertEqual(result.returncode, 37, result.stderr)
        self.assertEqual(self.operations(), [["nix", ["search", "nixpkgs", query], str(self.nested)]])

    def test_invalid_arguments_fail_before_any_command(self):
        for args in (("search",), ("search", "one", "two"), ("show", "unexpected"), ("unas:recover", "/root")):
            with self.subTest(args=args):
                result = self.run_task(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("Usage: hey", result.stderr)
                self.assertEqual(self.operations(), [])

    def test_project_operations_use_selected_checkout_not_caller_or_stale_variable(self):
        result = self.run_task("show")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [["nix", ["flake", "show"], str(self.root)]])

    def test_context_finds_checkout_without_mise(self):
        self.env.pop("MISE_PROJECT_ROOT")
        result = self.run_task("show")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [["nix", ["flake", "show"], str(self.root)]])

    def test_update_inputs_stop_at_first_failure(self):
        self.env["HEY_TEST_FAIL_ARG"] = "second"
        result = self.run_task("update", "first", "second", "never")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(self.operations(), [
            ["nix", ["flake", "update", "first"], str(self.root)],
            ["nix", ["flake", "update", "second"], str(self.root)],
        ])

    def test_update_without_inputs_updates_once(self):
        result = self.run_task("update")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [["nix", ["flake", "update"], str(self.root)]])

    def test_pi_update_uses_selected_checkout_and_stops_before_rebuild_on_failure(self):
        self.env["HEY_TEST_FAIL_ARG"] = "1.5.0"
        result = self.run_task("pi:update", "1.5.0")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(self.operations(), [[
            "nix", ["run", f"{self.root}#pi.updater", "--", f"{self.root}/overlays/pi", "1.5.0"], str(self.nested)
        ]])
        self.log.unlink()
        self.env.pop("HEY_TEST_FAIL_ARG")
        result = self.run_task("pi:update", "1.5.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations()[-1], ["mise", ["--cd", str(self.root), "run", "rebuild"], str(self.nested)])

    def test_upgrade_does_not_rebuild_after_update_failure(self):
        self.env["HEY_TEST_FAIL_ARG"] = "update"
        result = self.run_task("upgrade")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(self.operations(), [["mise", ["run", "update"], str(self.nested)]])

    def test_skills_bump_updates_child_then_parent_then_rebuilds(self):
        result = self.run_task("skills:bump")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [
            ["nix", ["flake", "update"], str(self.root / "skills")],
            ["nix", ["flake", "update", "skills-catalog"], str(self.root)],
            ["mise", ["run", "rebuild"], str(self.root)],
        ])

    def test_agent_task_preserves_empty_and_literal_arguments(self):
        result = self.run_task("agent:start", "", "a b", "$(false)", "é", "�", "𝒜")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [["agent-run", ["start", "", "a b", "$(false)", "é", "�", "𝒜"], str(self.nested)]])

    def test_invalid_utf8_arguments_fail_before_task_execution(self):
        for invalid in (b"\xff", b"\xc0\xaf", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xe2\x82"):
            with self.subTest(invalid=invalid):
                result = subprocess.run(
                    [self.binary, "agent:start", invalid], cwd=self.nested, env=self.env,
                    capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(b"UTF-8", result.stderr)
                self.assertEqual(self.operations(), [])

    def test_invalid_home_cannot_redirect_cleanup_to_a_replacement_character_path(self):
        decoded_home = self.root / "home�"
        marker = decoded_home / ".cache/opencode/node_modules/keep"
        marker.parent.mkdir(parents=True)
        marker.write_text("must not be removed")
        self.env["HOME"] = os.fsdecode(os.fsencode(self.root) + b"/home\xff")
        result = self.run_task("opencode:update")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("HOME", result.stderr)
        self.assertIn("UTF-8", result.stderr)
        self.assertEqual(marker.read_text(), "must not be removed")

    def test_long_root_reference_reaches_the_command_boundary_without_crashing(self):
        root = str(self.root) + "/" + "d" * 6000
        self.env["MISE_PROJECT_ROOT"] = root
        self.env["HEY_TEST_FAIL_ARG"] = "1.5.0"
        result = self.run_task("pi:update", "1.5.0")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(self.operations(), [[
            "nix", ["run", root + "#pi.updater", "--", root + "/overlays/pi", "1.5.0"], str(self.nested)
        ]])

    def test_help_does_not_execute_tasks(self):
        for name in ("search", "show", "update", "skills:bump", "agent:start", "unas:recover", "nuc:rollback"):
            with self.subTest(name=name):
                result = self.run_task(name, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"hey {name}", result.stdout)
                self.assertIn("Usage:", result.stdout)
                self.assertEqual(self.operations(), [])

    def test_remote_service_name_survives_shell_parsing_without_injection(self):
        marker = self.root / "must-not-exist"
        service = f"service; touch {marker}; echo 'literal' $(false)"
        result = self.run_task("nuc:service", service)
        self.assertEqual(result.returncode, 0, result.stderr)
        command = self.operations()[0][1][-1]
        result = subprocess.run(
            ["bash", "-c", command], cwd=self.root, env=self.env, capture_output=True, timeout=10
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations()[-1], ["systemctl", ["status", service], str(self.root)])
        self.assertFalse(marker.exists())

    def test_log_count_is_validated_before_ssh(self):
        result = self.run_task("nuc:logs", "service", "not-a-count")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(self.operations(), [])
        result = self.run_task("nuc:logs", "service", "17")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations()[0][1], ["nuc", "sudo journalctl -u 'service' -n 17"])

    def test_orb_quota_raises_only_known_quotas_on_the_nuc(self):
        result = self.run_task("nuc:orb-quota")
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.operations()[0][1]
        self.assertEqual(argv[:5], ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "nuc"])
        remote = self.root / "remote-tools"
        remote.mkdir()
        state = self.root / "quota"
        bodies = {
            "hostname": "echo \"${REMOTE_HOST:-nuc}\"", "uname": "echo Linux", "df": "true", "sudo": 'test "$1" = -n || exit 2; shift; exec "$@"',
            "zfs": 'case "$*" in\n'
                   '  "get -H -o value mountpoint "*) echo /var/lib/amp-orbs ;;\n'
                   '  "get -H -o value mounted "*) echo yes ;;\n'
                   '  "get -Hp -o value quota "*) cat "$QUOTA_STATE" ;;\n'
                   '  "set quota=175G "*) echo 187904819200 > "$QUOTA_STATE" ;;\n'
                   '  *) echo fixture ;;\nesac',
        }
        for name, body in bodies.items():
            # The Nix build sandbox has no /bin/bash.
            (remote / name).write_text(f"#!{shutil.which('bash')}\n{body}\n")
            (remote / name).chmod(0o755)
        environment = os.environ | {"PATH": f"{remote}{os.pathsep}{os.environ['PATH']}", "QUOTA_STATE": str(state)}
        for host, before, success, after in (("nuc", "103079215104", True, "187904819200"),
                                             ("nuc", "1099511627776", False, "1099511627776"),
                                             ("other", "68719476736", False, "68719476736")):
            with self.subTest(host=host, quota=before):
                state.write_text(before + "\n")
                remote_result = subprocess.run(["bash", "-c", argv[5]], env=environment | {"REMOTE_HOST": host},
                                               capture_output=True, text=True, timeout=10)
                self.assertEqual(remote_result.returncode == 0, success, remote_result.stderr)
                self.assertEqual(state.read_text().strip(), after)

    def test_dry_deploy_routes_nuc_through_guarded_task(self):
        result = self.run_task("deploy:dry", "nuc")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [["mise", ["run", "nuc", "--", "dry-activate"], str(self.nested)]])

    def test_keep_generations_never_deletes_profiles(self):
        result = self.run_task("gc", "--keep-generations")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.operations(), [["nix-store", ["--gc"], str(self.nested)]])

    def test_opencode_cleanup_is_limited_to_its_plugin_cache(self):
        home = self.root / "home"
        cache = home / ".cache/opencode"
        (cache / "node_modules").mkdir(parents=True)
        (cache / "node_modules/plugin").write_text("disposable")
        (cache / "bun.lock").write_text("disposable")
        (cache / "keep").write_text("keep")
        self.env["HOME"] = str(home)
        result = self.run_task("opencode:update")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((cache / "node_modules").exists())
        self.assertFalse((cache / "bun.lock").exists())
        self.assertEqual((cache / "keep").read_text(), "keep")

    def test_baseline_reads_the_selected_host_file(self):
        directory = self.root / "benchmarks/zsh-bench"
        directory.mkdir(parents=True)
        data = '{"host":"fixture-host","latency":12}\n'
        (directory / "fixture-host.json").write_text(data)
        result = self.run_task("zbench:baseline")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, data)
        self.assertEqual(self.operations(), [])

    def write_lock_fixture(self):
        subprocess.run(["git", "-C", str(self.root), "init", "--quiet"], check=True)
        self.initial_flake = (
            '{\n'
            '  inputs = {\n'
            '    nixpkgs.url = "nixpkgs/nixos-unstable";\n'
            '    nixpkgs-jj.url = "github:NixOS/nixpkgs/1111111111111111111111111111111111111111";\n'
            '    nixpkgs-hass.url = "github:NixOS/nixpkgs/1111111111111111111111111111111111111111";\n'
            '    home-manager.url = "github:nix-community/home-manager/master";\n'
            '    ghostty.url = "github:ghostty-org/ghostty";\n'
            '    wezterm.url = "github:wez/wezterm?dir=nix";\n'
            '    hunk = {\n'
            '      url = "github:modem-dev/hunk/v0.25.0";\n'
            '    };\n'
            '  };\n'
            '}\n'
        )
        (self.root / "flake.nix").write_text(self.initial_flake)
        lock = {
            "root": "root",
            "nodes": {
                "root": {
                    "inputs": {
                        "agents-workspace": "agents-workspace",
                        "ghostty": "ghostty",
                        "home-manager": "home-manager",
                        "hunk": "hunk",
                        "nixpkgs": "nixpkgs",
                        "nixpkgs-anti-slop": "nixpkgs-anti-slop",
                        "nixpkgs-hass": "nixpkgs-hass",
                        "nixpkgs-jj": "nixpkgs-jj",
                        "nixpkgs-unstable": "nixpkgs-unstable",
                        "wezterm": "wezterm",
                    }
                },
                "agents-workspace": {
                    "original": {"type": "github", "owner": "edmundmiller", "repo": "agents-workspace"}
                },
                "ghostty": {
                    "original": {"type": "github", "owner": "ghostty-org", "repo": "ghostty"}
                },
                "home-manager": {
                    "original": {
                        "type": "github",
                        "owner": "nix-community",
                        "repo": "home-manager",
                        "ref": "master",
                    }
                },
                "hunk": {
                    "original": {
                        "type": "github",
                        "owner": "modem-dev",
                        "repo": "hunk",
                        "ref": "v0.25.0",
                    }
                },
                "nixpkgs": {
                    "original": {"type": "indirect", "id": "nixpkgs", "ref": "nixos-unstable"},
                    "locked": {"type": "tarball", "url": "https://releases.nixos.org/example"},
                },
                "nixpkgs-anti-slop": {
                    "original": {"type": "github", "owner": "NixOS", "repo": "nixpkgs"}
                },
                "nixpkgs-hass": {
                    "original": {
                        "type": "github",
                        "owner": "NixOS",
                        "repo": "nixpkgs",
                        "rev": "1111111111111111111111111111111111111111",
                    }
                },
                "nixpkgs-jj": {
                    "original": {
                        "type": "github",
                        "owner": "NixOS",
                        "repo": "nixpkgs",
                        "rev": "1111111111111111111111111111111111111111",
                    }
                },
                "nixpkgs-unstable": {
                    "original": {"type": "indirect", "id": "nixpkgs", "ref": "nixos-unstable"}
                },
                "wezterm": {
                    "original": {
                        "type": "github",
                        "owner": "wez",
                        "repo": "wezterm",
                        "dir": "nix",
                    }
                },
            },
        }
        (self.root / "flake.lock").write_text(json.dumps(lock, indent=2) + "\n")
        # Stub gh so authenticated_nix_config stays deterministic offline.
        gh = self.tools / "gh"
        gh.write_text(f"#!{sys.executable}\nraise SystemExit(1)\n")
        gh.chmod(0o755)
        self.env.pop("NIX_CONFIG", None)

    def test_update_glob_and_negation_select_matching_root_inputs(self):
        self.write_lock_fixture()
        result = self.run_task("update", "nixpkgs*", "!*anti*", "!*-hass", "!*-jj")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("  - nixpkgs\n  - nixpkgs-unstable\n", result.stdout)
        self.assertNotIn("nixpkgs-anti-slop", result.stdout)
        self.assertEqual(
            self.operations(),
            [["nix", ["flake", "update", "nixpkgs", "nixpkgs-unstable"], str(self.root)]],
        )

        self.log.unlink()
        result = self.run_task("update", "!agents-*", "!nixpkgs*", "!home-manager", "!wezterm")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.operations(),
            [["nix", ["flake", "update", "ghostty", "hunk"], str(self.root)]],
        )

        self.log.unlink()
        for bad_pattern in (("nonexistent*",), ("ghosty", "nixpkgs*")):
            with self.subTest(bad_pattern=bad_pattern):
                missing = self.run_task("update", *bad_pattern)
                self.assertEqual(missing.returncode, 1)
                self.assertIn("no matching flake inputs", missing.stderr)
                self.assertEqual(self.operations(), [])

    def test_update_override_repins_lock_and_inline_flake_pins(self):
        self.write_lock_fixture()
        new_jj = "2222222222222222222222222222222222222222"
        result = self.run_task(
            "update",
            "-o",
            "nixpkgs@abc1234",
            "wezterm@def5678",
            "home-manager@9876543",
            f"nixpkgs-jj@{new_jj}",
            "hunk@v0.26.0",
            "ghostty=github:fork/ghostty/custom",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        flake_after = (self.root / "flake.nix").read_text()
        self.assertIn(f'nixpkgs-jj.url = "github:NixOS/nixpkgs/{new_jj}";', flake_after)
        # Sibling input sharing the old SHA and branch/indirect inputs stay untouched in flake.nix.
        self.assertIn(
            'nixpkgs-hass.url = "github:NixOS/nixpkgs/1111111111111111111111111111111111111111";',
            flake_after,
        )
        self.assertIn('nixpkgs.url = "nixpkgs/nixos-unstable";', flake_after)
        self.assertIn('home-manager.url = "github:nix-community/home-manager/master";', flake_after)
        self.assertIn('url = "github:modem-dev/hunk/v0.26.0";', flake_after)
        self.assertEqual(
            self.operations(),
            [[
                "nix",
                [
                    "flake",
                    "update",
                    "--refresh",
                    "--override-input",
                    "nixpkgs",
                    "nixpkgs/abc1234",
                    "--override-input",
                    "wezterm",
                    "github:wez/wezterm/def5678?dir=nix",
                    "--override-input",
                    "home-manager",
                    "github:nix-community/home-manager/9876543",
                    "nixpkgs-jj",
                    "hunk",
                    "--override-input",
                    "ghostty",
                    "github:fork/ghostty/custom",
                ],
                str(self.root),
            ]],
        )

        # Failed nix flake update must roll flake.nix back to its pre-command contents.
        (self.root / "flake.nix").write_text(self.initial_flake)
        self.log.unlink()
        self.env["HEY_TEST_EXIT"] = "29"
        failed = self.run_task("update", "-o", "hunk@v0.27.0")
        self.assertEqual(failed.returncode, 29)
        self.assertEqual((self.root / "flake.nix").read_text(), self.initial_flake)
        self.env.pop("HEY_TEST_EXIT")

        self.log.unlink()
        for bad_args in (("-o",), ("!",), ("--", "!"), ("--unknown-flag",), ("-o", "missing-delimiter")):
            with self.subTest(bad_args=bad_args):
                bad = self.run_task("update", *bad_args)
                self.assertEqual(bad.returncode, 2)
                self.assertEqual(self.operations(), [])


if __name__ == "__main__":
    unittest.main()
