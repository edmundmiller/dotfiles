#!/usr/bin/env python3
"""Regression coverage for serialized, current-main NUC deployments."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


WRAPPER = Path(os.environ["NIX_PRIVATE_GITHUB"])


class NucDeployGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.token = self.root / "token"
        self.token.write_text("test-token\n", encoding="utf-8")
        self.approval = self.root / "approval.json"
        self.approval.write_text(json.dumps({
            "html_url": "https://github.com/edmundmiller/dotfiles/issues/123#issuecomment-456",
            "user": {"id": 20095261, "login": "edmundmiller", "type": "User"},
            "body": f"Edmund Miller explicitly approves Home Assistant restart for {'a' * 40}",
        }))
        self.marker = self.root / "ran"
        self.ready = self.root / "ready"
        self.command = self.root / "nixos-rebuild"
        bash = shutil.which("bash")
        self.assertIsNotNone(bash)
        self.git_bin = self.root / "git-bin"
        self.git_bin.mkdir()
        self.fake_git = self.git_bin / "git"
        self.fake_git.write_text(
            f"#!{bash}\n"
            "set -euo pipefail\n"
            'if [[ "${1:-}" == -C ]]; then shift 2; fi\n'
            'case "${1:-}" in\n'
            "  rev-parse) exit 1 ;;\n"
            "  init) exit 0 ;;\n"
            '  fetch) printf \'%s\\n\' "$*" >>"$FAKE_GIT_LOG"; exit "${FAKE_GIT_FETCH_STATUS:-0}" ;;\n'
            '  merge-base) printf \'%s\\n\' "$*" >>"$FAKE_GIT_LOG"; '
            'if [[ "${3:-}" == "${FAKE_ACTIVE_SHA:-}" ]]; then exit "${FAKE_ACTIVE_ANCESTOR_STATUS:-0}"; fi; '
            'exit "${FAKE_GIT_ANCESTOR_STATUS:-1}" ;;\n'
            "  ls-remote)\n"
            '    if [[ -n "${FAKE_GIT_REMOTE_MAIN:-}" ]]; then\n'
            "      printf '%s\\trefs/heads/main\\n' \"$FAKE_GIT_REMOTE_MAIN\"\n"
            "    fi\n"
            '    exit "${FAKE_GIT_LS_REMOTE_STATUS:-0}"\n'
            "    ;;\n"
            "  *) exit 2 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        self.fake_git.chmod(0o755)
        version = self.git_bin / "nixos-version"
        version.write_text(f"#!{bash}\nprintf '%s\\n' \"${{FAKE_ACTIVE_REVISION}}\"\n")
        version.chmod(0o755)
        self.command.write_text(
            f"#!{bash}\n"
            "set -euo pipefail\n"
            'touch "$COMMAND_READY"\n'
            'if [[ "${COMMAND_HOLD:-0}" == 1 ]]; then\n'
            "  trap 'exit 143' TERM\n"
            "  while :; do sleep 0.05; done\n"
            "fi\n"
            'sleep "${COMMAND_SLEEP:-0}"\n'
            'printf \'%s\\n\' "$*" >>"$COMMAND_MARKER"\n',
            encoding="utf-8",
        )
        self.command.chmod(0o755)
        self.env = os.environ | {
            "PATH": f"{self.git_bin}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_NIX_TOKEN_FILE": str(self.token),
            "APPROVAL_FIXTURE": str(self.approval),
            "BASH_FUNC_curl%%": '() { cat "$APPROVAL_FIXTURE"; }',
            "NIXOS_DEPLOY_LOCK_FILE": str(self.root / "deploy.lock"),
            "NIXOS_DEPLOY_OWNER_FILE": str(self.root / "deploy.owner"),
            "NIXOS_DEPLOY_GIT": str(self.fake_git),
            "NIXOS_DEPLOY_REMOTE_MAIN": "main-sha",
            "COMMAND_MARKER": str(self.marker),
            "COMMAND_READY": str(self.ready),
            "FAKE_GIT_LOG": str(self.root / "git.log"),
            "FAKE_ACTIVE_SHA": "d" * 40,
            "FAKE_ACTIVE_REVISION": f"dotfiles={'d' * 40};agents-workspace={'e' * 40}",
        }
        self.prepare_ha_system()

    def run_wrapper(
        self,
        *args: str,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(WRAPPER), *args],
            env=self.env | (env or {}),
            text=True,
            capture_output=True,
            check=False,
        )

    @staticmethod
    def cleanup_process(process: subprocess.Popen[str]) -> None:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        if process.stdout is not None:
            process.stdout.close()
        if process.stderr is not None:
            process.stderr.close()

    def approved_switch(self) -> list[str]:
        sha = "a" * 40
        return [
            f"--nuc-deploy-expected-main={sha}",
            f"--nuc-deploy-ha-restart-authority=Edmund Miller explicitly approves Home Assistant restart for {sha}; approval=https://github.com/edmundmiller/dotfiles/issues/123#issuecomment-456",
            "--nuc-deploy-source-owner=test-owner",
            str(self.command), "switch", "--flake",
            f"github:edmundmiller/dotfiles/{sha}#nuc",
        ]

    def prepare_ha_system(self) -> None:
        bash = shutil.which("bash")
        real_readlink = shutil.which("readlink")
        old = self.root / "active"
        target = self.root / "target"
        for root in (old, target):
            unit = root / "etc/systemd/system/home-assistant.service"
            unit.parent.mkdir(parents=True)
            unit.write_text("[Service]\nExecStart=/same/ha\n")
        (target / "bin").mkdir()
        plan = target / "bin/switch-to-configuration"
        plan.write_text(
            f"#!{bash}\nprintf '%s\\n' \"${{FAKE_ACTIVATION_PLAN:-unchanged}}\"\n"
        )
        plan.chmod(0o755)
        commands = {
            "readlink": f'if [[ "$*" == "-f /run/current-system" ]]; then echo "{old}"; else exec "{real_readlink}" "$@"; fi',
            "systemctl": 'if [[ "$*" == *mill-docs-coding-agent.service* ]]; then '
            '[[ "${FAKE_AGENT_STATE:-inactive}" != unavailable ]] || exit 1; '
            'echo "${FAKE_AGENT_STATE:-inactive}"; '
            'elif [[ "$1" == is-active ]]; then exit 0; '
            'elif [[ "$*" == *NeedDaemonReload* ]]; then echo no; '
            'else echo MainPID=123; echo ActiveEnterTimestampMonotonic=456; fi',
            "nix": f'if flock -n "$NIXOS_DEPLOY_LOCK_FILE" true; then exit 91; fi; echo "{target}"',
        }
        for name, body in commands.items():
            command = self.git_bin / name
            command.write_text(f"#!{bash}\nset -eu\n{body}\n")
            command.chmod(0o755)
        # Packaged applications prepend runtimeInputs. Stub only OS boundaries.
        self.env.update(
            {
                f"BASH_FUNC_{name}%%": f'() {{ "{self.git_bin / name}" "$@"; }}'
                for name in commands
            }
        )

    def test_ha_preserving_switch_rejects_changed_closure_and_dependency_restart(
        self,
    ) -> None:
        old, target = self.root / "active", self.root / "target"
        sha = "a" * 40
        # No preservation flag: the guard must run by default.
        args = [
            f"--nuc-deploy-expected-main={sha}",
            str(self.command),
            "switch",
            "--flake",
            f"github:edmundmiller/dotfiles/{sha}#nuc",
        ]
        env = {"FAKE_GIT_REMOTE_MAIN": sha, "NIXOS_DEPLOY_GIT": str(self.fake_git)}
        result = self.run_wrapper(*args, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.marker.exists())
        self.assertIn("ha_continuity=verified_same_pid_and_start", result.stdout)
        self.marker.unlink()
        target_unit = target / "etc/systemd/system/home-assistant.service"
        target_unit.write_text("[Service]\nExecStart=/different/ha\n")
        result = self.run_wrapper(*args, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "protected unit home-assistant.service would change", result.stderr
        )
        self.assertFalse(self.marker.exists())
        target_unit.write_text(
            (old / "etc/systemd/system/home-assistant.service").read_text()
        )
        alert_unit = target_unit.with_name("gatus-notion.service")
        alert_unit.write_text("[Service]\nExecStart=/unrelated/new/receiver\n")
        result = self.run_wrapper(*args, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("protected unit gatus-notion.service would change", result.stderr)
        self.assertFalse(self.marker.exists())
        alert_unit.unlink()
        for plan in (
            "would restart postgresql.service",
            "reloading the following units: home-assistant.service",
        ):
            result = self.run_wrapper(*args, env=env | {"FAKE_ACTIVATION_PLAN": plan})
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("may interrupt HA", result.stderr)
            self.assertFalse(self.marker.exists())
        # The same default also protects a green trailing rollout target.
        args[0] = f"--nuc-deploy-published={sha}"
        env["FAKE_GIT_ANCESTOR_STATUS"] = "0"
        self.assertEqual(self.run_wrapper(*args, env=env).returncode, 0)
        self.marker.unlink()
        result = self.run_wrapper(
            "--nuc-deploy-ha-restart-authority=approval", *args, env=env
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.marker.exists())

    def test_agent_restart_defers_busy_work_and_allows_unrelated_changes(self) -> None:
        service = "mill-docs-coding-agent.service"
        for plan, state, deferred in (
            (f"would restart the following units: sshd.service, {service}", "activating", True),
            (f"would stop the following units: {service}", "active", True),
            (f"restarting the following units: {service}, sshd.service", "deactivating", True),
            (f"stopping the following units: {service}", "unavailable", True),
            (f"would restart the following units: {service}", "inactive", False),
            (f"would restart the following units: {service}", "failed", False),
            ("would stop the following units: opnix-secrets.service", "activating", True),
            ("would restart the following units: opnix-secrets.service", "activating", True),
            ("would restart the following units: opnix-secrets.service", "unavailable", True),
            ("would restart the following units: opnix-secrets.service", "inactive", False),
            ("would restart the following units: opnix-secrets.service", "failed", False),
            ("would reload the following units: opnix-secrets.service", "activating", False),
            ("would stop the following units: network-online.target", "activating", False),
            ("would stop the following units: other-opnix-secrets.service", "activating", False),
            ("would restart the following units: sshd.service", "activating", False),
            (f"would reload the following units: {service}", "activating", False),
            (f"would start the following units: {service}", "activating", False),
            (f"would restart the following units: other-{service}", "activating", False),
            (f"would stop the following units: {service}.backup", "activating", False),
            ("unchanged", "unavailable", False),
        ):
            with self.subTest(plan=plan, state=state):
                self.marker.unlink(missing_ok=True)
                result = self.run_wrapper(
                    *self.approved_switch(),
                    env={"FAKE_GIT_REMOTE_MAIN": "a" * 40,
                         "FAKE_ACTIVATION_PLAN": plan, "FAKE_AGENT_STATE": state},
                )
                self.assertEqual(result.returncode, 75 if deferred else 0, result.stderr)
                self.assertEqual(self.marker.exists(), not deferred)
                if deferred:
                    self.assertIn("NUC agent restart deferred:", result.stderr)
                    self.assertIn(service, result.stderr)

    def test_deferred_agent_restart_can_retry_the_same_green_revision(self) -> None:
        sha = "a" * 40
        args = [f"--nuc-deploy-published={sha}", str(self.command), "switch", "--flake",
                f"github:edmundmiller/dotfiles/{sha}#nuc"]
        env = {"FAKE_GIT_REMOTE_MAIN": sha,
               "FAKE_ACTIVATION_PLAN": "would restart the following units: opnix-secrets.service"}
        busy = self.run_wrapper(*args, env=env | {"FAKE_AGENT_STATE": "activating"})
        self.assertEqual(busy.returncode, 75, busy.stderr)
        self.assertFalse(self.marker.exists())
        idle = self.run_wrapper(*args, env=env | {"FAKE_AGENT_STATE": "inactive"})
        self.assertEqual(idle.returncode, 0, idle.stderr)
        self.assertTrue(self.marker.exists())
        self.assertIn("ha_continuity=verified_same_pid_and_start", idle.stdout)

    def test_restart_authority_cannot_override_explicit_preservation(self) -> None:
        approved = self.approved_switch()
        for args in (
            ["--nuc-deploy-preserve-home-assistant", *approved],
            [*approved[:2], "--nuc-deploy-preserve-home-assistant", *approved[2:]],
            ["--nuc-deploy-ha-restart-authority= ", str(self.command), "switch"],
        ):
            result = self.run_wrapper(*args, env={"FAKE_GIT_REMOTE_MAIN": "a" * 40})
            self.assertEqual(result.returncode, 64)
            self.assertFalse(self.marker.exists())

    def test_exact_named_restart_approval_runs(self) -> None:
        result = self.run_wrapper(
            *self.approved_switch(), env={"FAKE_GIT_REMOTE_MAIN": "a" * 40}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.marker.exists())

    def test_operator_cannot_turn_generic_consent_into_exact_approval(self) -> None:
        comment = json.loads(self.approval.read_text())
        for change in (
            {"body": "Yes, authorize the HA restart and complete the deployment"},
            {"body": comment["body"].replace("a" * 40, "b" * 40)},
            {"user": {"id": 17, "login": "another-user", "type": "User"}},
        ):
            with self.subTest(change=change):
                self.approval.write_text(json.dumps(comment | change))
                result = self.run_wrapper(
                    *self.approved_switch(), env={"FAKE_GIT_REMOTE_MAIN": "a" * 40}
                )
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertFalse(self.marker.exists())

    def test_restart_rejects_general_or_other_revision_approval(self) -> None:
        args = self.approved_switch()
        valid = args[1].split("=", 1)[1]
        for authority in ("ship", "approval", valid.replace("a" * 40, "b" * 40),
                          valid.replace("Edmund Miller", "Another operator"),
                          valid.split("; approval=", 1)[0]):
            with self.subTest(authority=authority):
                result = self.run_wrapper(
                    args[0], "--nuc-deploy-ha-restart-authority=" + authority, *args[2:]
                )
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertFalse(self.marker.exists())

    def test_restart_rejects_unpinned_local_remote_and_rollback(self) -> None:
        authority = self.approved_switch()[1]
        for command in (
            ["switch"],
            ["switch", "--flake", ".#nuc"],
            ["switch", "--flake", "github:owner/repo#nuc"],
            ["switch", "--flake=github:edmundmiller/dotfiles#nuc"],
            ["switch", "--rollback"],
        ):
            for flags in ([], ["--nuc-deploy-allow-stale"]):
                result = self.run_wrapper(authority, *flags, str(self.command), *command)
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertFalse(self.marker.exists())

    def test_concurrent_mutation_reports_lock_owner(self) -> None:
        first = subprocess.Popen(
            [str(WRAPPER), *self.approved_switch()],
            env=self.env | {"COMMAND_SLEEP": "3", "FAKE_GIT_REMOTE_MAIN": "a" * 40},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.addCleanup(self.cleanup_process, first)
        for _ in range(50):
            if self.ready.exists():
                break
            time.sleep(0.05)
        self.assertTrue(self.ready.exists())

        second = self.run_wrapper(
            *self.approved_switch(), env={"FAKE_GIT_REMOTE_MAIN": "a" * 40}
        )
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("NUC deployment lock is held", second.stderr)
        self.assertIn("test-owner", second.stderr)
        first.wait(timeout=5)

    def test_interrupted_deploy_releases_lock(self) -> None:
        first = subprocess.Popen(
            [str(WRAPPER), *self.approved_switch()],
            env=self.env | {"COMMAND_HOLD": "1", "FAKE_GIT_REMOTE_MAIN": "a" * 40},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self.addCleanup(self.cleanup_process, first)
        for _ in range(50):
            if self.ready.exists():
                break
            time.sleep(0.05)
        self.assertTrue(self.ready.exists())
        first.terminate()
        first.wait(timeout=5)
        self.ready.unlink(missing_ok=True)

        second = self.run_wrapper(
            *self.approved_switch(), env={"FAKE_GIT_REMOTE_MAIN": "a" * 40}
        )
        self.assertEqual(second.returncode, 0, second.stderr)

    def test_build_remains_parallel_and_needs_no_source_metadata(self) -> None:
        result = self.run_wrapper(str(self.command), "build")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "deploy.lock").exists())

    def test_approved_revision_requires_live_main_even_with_stale_override(
        self,
    ) -> None:
        approved = "a" * 40
        for current, lookup_status, allowed in [
            (approved, "0", True),
            ("b" * 40, "0", False),
            (approved, "1", False),
            ("not-a-sha", "0", False),
        ]:
            with self.subTest(current=current, lookup_status=lookup_status):
                self.marker.unlink(missing_ok=True)
                result = self.run_wrapper(
                    f"--nuc-deploy-expected-main={approved}",
                    "--nuc-deploy-allow-stale",
                    str(self.command),
                    "switch",
                    "--flake",
                    f"github:edmundmiller/dotfiles/{approved}#nuc",
                    env={
                        "FAKE_GIT_REMOTE_MAIN": current,
                        "FAKE_GIT_LS_REMOTE_STATUS": lookup_status,
                        "NIXOS_DEPLOY_GIT": str(self.fake_git),
                        "NIXOS_DEPLOY_REMOTE_MAIN": approved,
                    },
                )
                self.assertEqual(result.returncode == 0, allowed, result.stderr)
                self.assertEqual(self.marker.exists(), allowed)
                if allowed:
                    self.assertIn(
                        f"github:edmundmiller/dotfiles/{approved}#nuc",
                        self.marker.read_text(),
                    )

    def test_published_revision_may_trail_live_main_but_must_be_reachable(self) -> None:
        approved, newer = "a" * 40, "b" * 40
        for current, fetch, ancestor, allowed in [
            (approved, "0", "1", True),  # Equal to main needs no history.
            (newer, "0", "0", True),  # Main advanced past a green commit.
            (newer, "0", "1", False),  # Unpublished or force-pushed away.
            (newer, "128", "0", False),  # History unavailable fails closed.
            ("not-a-sha", "0", "0", False),
        ]:
            with self.subTest(current=current, fetch=fetch, ancestor=ancestor):
                self.marker.unlink(missing_ok=True)
                (self.root / "git.log").unlink(missing_ok=True)
                result = self.run_wrapper(
                    f"--nuc-deploy-published={approved}",
                    "--nuc-deploy-allow-stale",
                    str(self.command),
                    "switch",
                    "--flake",
                    f"github:edmundmiller/dotfiles/{approved}#nuc",
                    env={
                        "FAKE_GIT_REMOTE_MAIN": current,
                        "FAKE_GIT_FETCH_STATUS": fetch,
                        "FAKE_GIT_ANCESTOR_STATUS": ancestor,
                        "NIXOS_DEPLOY_GIT": str(self.fake_git),
                        "NIXOS_DEPLOY_REMOTE_MAIN": approved,
                    },
                )
                self.assertEqual(result.returncode == 0, allowed, result.stderr)
                self.assertEqual(self.marker.exists(), allowed)
                if current == newer and fetch == "0":
                    self.assertIn(
                        f"merge-base --is-ancestor {approved} {newer}",
                        (self.root / "git.log").read_text(),
                    )

    def test_published_revision_keeps_exact_flake_binding(self) -> None:
        approved = "a" * 40
        for args in [
            [
                f"--nuc-deploy-published={approved}",
                str(self.command),
                "switch",
                "--flake",
                "github:edmundmiller/dotfiles/" + "b" * 40 + "#nuc",
            ],
            [
                f"--nuc-deploy-published={approved}",
                str(self.command),
                "--rollback",
                "switch",
            ],
            [
                f"--nuc-deploy-published={approved}",
                f"--nuc-deploy-expected-main={approved}",
                str(self.command),
                "switch",
                "--flake",
                f"github:edmundmiller/dotfiles/{approved}#nuc",
            ],
            ["--nuc-deploy-published=main", str(self.command), "switch"],
        ]:
            with self.subTest(args=args):
                result = self.run_wrapper(
                    *args,
                    env={
                        "FAKE_GIT_REMOTE_MAIN": approved,
                        "NIXOS_DEPLOY_GIT": str(self.fake_git),
                    },
                )
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertFalse(self.marker.exists())

    def test_published_revision_rechecks_active_generation_under_lock(self) -> None:
        approved = "a" * 40
        for revision, ancestor, allowed in [
            (f"dotfiles={'d' * 40};agents-workspace={'e' * 40}", "0", True),
            (f"dotfiles={'d' * 40};agents-workspace={'e' * 40}", "1", False),
            ("unknown-generation", "0", False),
        ]:
            with self.subTest(revision=revision, ancestor=ancestor):
                self.marker.unlink(missing_ok=True)
                result = self.run_wrapper(
                    f"--nuc-deploy-published={approved}",
                    str(self.command),
                    "switch",
                    "--flake",
                    f"github:edmundmiller/dotfiles/{approved}#nuc",
                    env={
                        "FAKE_GIT_REMOTE_MAIN": approved,
                        "FAKE_ACTIVE_REVISION": revision,
                        "FAKE_ACTIVE_ANCESTOR_STATUS": ancestor,
                        "NIXOS_DEPLOY_GIT": str(self.fake_git),
                    },
                )
                self.assertEqual(result.returncode == 0, allowed, result.stderr)
                self.assertEqual(self.marker.exists(), allowed)

    def test_approved_revision_rejects_branch_names_before_activation(self) -> None:
        result = self.run_wrapper(
            "--nuc-deploy-expected-main=main", str(self.command), "switch"
        )
        self.assertEqual(result.returncode, 64)
        self.assertFalse(self.marker.exists())

    def test_approved_revision_cannot_build_a_different_source(self) -> None:
        approved = "a" * 40
        for flake in [
            "github:edmundmiller/dotfiles/" + "b" * 40 + "#nuc",
            "github:edmundmiller/dotfiles#nuc",
            ".#nuc",
            f"github:edmundmiller/dotfiles/{approved}#other-host",
        ]:
            with self.subTest(flake=flake):
                result = self.run_wrapper(
                    f"--nuc-deploy-expected-main={approved}",
                    str(self.command),
                    "switch",
                    "--flake",
                    flake,
                    env={
                        "FAKE_GIT_REMOTE_MAIN": approved,
                        "NIXOS_DEPLOY_GIT": str(self.fake_git),
                    },
                )
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertFalse(self.marker.exists())

if __name__ == "__main__":
    unittest.main()
