"""Public mise/hey contracts, exercised in disposable projects."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("mise"), "installed mise required")
class AgentContextTaskTests(unittest.TestCase):
    def test_context_task_matches_direct_fallback_without_nix(self):
        with tempfile.TemporaryDirectory(prefix="agent context task ") as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            for name in ("bash", "uname", "tr", "sw_vers"):
                # Nix's Darwin build PATH omits the system version probe.
                if command := shutil.which(
                    name, path=os.defpath if name == "sw_vers" else None
                ):
                    (tools / name).symlink_to(command)
            command = root / "bin/hey.d/agent/context"
            command.parent.mkdir(parents=True)
            shutil.copy2(ROOT / "bin/hey.d/agent/context", command)
            shutil.copy2(ROOT / "mise.toml", root / "mise.toml")
            env = {
                "PATH": str(tools),
                "HOME": str(root),
                "FLAKE_HOST": "context-test-target",
                "MISE_TRUSTED_CONFIG_PATHS": str(root),
                "MISE_CONFIG_DIR": str(root / "mise-config"),
                "MISE_STATE_DIR": str(root / "mise-state"),
                "MISE_DATA_DIR": str(root / "mise-data"),
                "MISE_CACHE_DIR": str(root / "mise-cache"),
            }
            self.assertIsNone(shutil.which("nix", path=str(tools)))
            direct = subprocess.run([str(command)], env=env, capture_output=True, text=True)
            nested = root / "nested"
            nested.mkdir()
            task = subprocess.run(
                [shutil.which("mise"), "run", "agent:context"],
                cwd=nested, env=env, capture_output=True, text=True,
            )
            self.assertEqual(direct.returncode, 0, direct.stderr)
            self.assertIn("FLAKE_HOST=context-test-target (target only, not executor identity)", direct.stdout)
            self.assertEqual(task.returncode, 0, task.stderr)
            self.assertEqual(task.stdout, direct.stdout)


def compile_native_tasks(destination, boundaries, *, fake_platform=False):
    source = destination.parent / "native-task-source"
    replacements = boundaries | {"/usr/bin/env": shutil.which("env")}
    if blood := os.environ.get("HEY_TEST_BLOOD_SOURCE"):
        shutil.copytree(blood, source, ignore=shutil.ignore_patterns(".blood", "*.a", "*.h"))
        for path in source.glob("*.blood"):
            text = path.read_text()
            for original, replacement in replacements.items():
                text = text.replace(original, str(replacement))
            path.write_text(text)
        if fake_platform:
            host = source / "task_host.c"
            text = host.read_text()
            original = "  set_text(info.sysname);"
            if text.count(original) != 1:
                raise RuntimeError("Blood platform boundary changed; update the fixture")
            host.write_text(text.replace(original, """  const char *fixture = getenv("TEST_OS");
  set_text(fixture && !strcmp(fixture, "macos") ? "Darwin" : "Linux");"""))
        subprocess.run(
            ["bash", str(source / "build"), str(destination), "/unused/mise", "task"],
            env=os.environ | {"HEY_HEADERS": str(ROOT / "packages/hey")},
            check=True,
        )
        return
    shutil.copytree(ROOT / "packages/hey", source)
    for path in source.glob("*.bend"):
        text = path.read_text()
        for original, replacement in replacements.items():
            text = text.replace(original, str(replacement))
        path.write_text(text)
    if fake_platform:
        posix = source / "posix.c"
        text = posix.read_text()
        original = '''static Term hey_platform_name(Env e, Term *f, IoWork *w) {
  struct utsname info;
  if (uname(&info)) hey_posix_failure("uname", "");
  return io_str(e, info.sysname, strlen(info.sysname));
}'''
        replacement = '''static Term hey_platform_name(Env e, Term *f, IoWork *w) {
  const char *fixture = getenv("TEST_OS");
  const char *name = fixture && !strcmp(fixture, "macos") ? "Darwin" : "Linux";
  return io_str(e, name, strlen(name));
}'''
        if text.count(original) != 1:
            raise RuntimeError("native platform boundary changed; update the fixture")
        posix.write_text(text.replace(original, replacement))
    subprocess.run(
        ["bash", str(source / "build"), str(destination), "/unused/mise", "task-main.bend"],
        check=True,
    )


@unittest.skipUnless(
    shutil.which("hey") and shutil.which("mise"),
    "installed hey and mise required",
)
class MiseTasksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("HEY_TEST_TASK_BINARY"):
            cls.task_binary = Path(os.environ["HEY_TEST_TASK_BINARY"])
            if not cls.task_binary.is_file() or not os.access(cls.task_binary, os.X_OK):
                raise RuntimeError("HEY_TEST_TASK_BINARY is not an executable file")
            cls.desktop_binary = cls.task_binary.with_name("desktop")
            if not cls.desktop_binary.is_file() or not os.access(cls.desktop_binary, os.X_OK):
                raise RuntimeError("HEY_TEST_TASK_BINARY has no executable desktop task sibling")
            cls.macos_binary = cls.task_binary.with_name("macos")
            if not cls.macos_binary.is_file() or not os.access(cls.macos_binary, os.X_OK):
                raise RuntimeError("HEY_TEST_TASK_BINARY has no executable macOS task sibling")
            for family in ("prepare", "nuc", "snapshot"):
                binary = cls.task_binary.with_name(family)
                if not binary.is_file() or not os.access(binary, os.X_OK):
                    raise RuntimeError(f"HEY_TEST_TASK_BINARY has no executable {family} task sibling")
                setattr(cls, f"{family}_binary", binary)
            return
        cls.native_build = tempfile.TemporaryDirectory(prefix="hey mise native ")
        cls.addClassCleanup(cls.native_build.cleanup)
        cls.task_binary = Path(cls.native_build.name) / "hey-task"
        subprocess.run(
            ["bash", str(ROOT / "packages/hey/build"), str(cls.task_binary), "/unused/mise", "task-main.bend"],
            check=True,
        )
        cls.desktop_binary = Path(cls.native_build.name) / "desktop"
        subprocess.run(
            ["bash", str(ROOT / "packages/hey/build"), str(cls.desktop_binary), "/unused/mise", "desktop-main.bend"],
            check=True,
        )
        cls.macos_binary = Path(cls.native_build.name) / "macos"
        subprocess.run(
            ["bash", str(ROOT / "packages/hey/build"), str(cls.macos_binary), "/unused/mise", "macos-main.bend"],
            check=True,
        )
        for family in ("prepare", "nuc", "snapshot"):
            binary = Path(cls.native_build.name) / family
            subprocess.run(["bash", str(ROOT / "packages/hey/build"), str(binary), "/unused/mise", f"{family}-main.bend"], check=True)
            setattr(cls, f"{family}_binary", binary)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "project with spaces"
        self.root.mkdir()
        empty_config = Path(self.temp.name) / "empty.toml"
        empty_config.write_text("")
        self.env = os.environ | {
            "MISE_TRUSTED_CONFIG_PATHS": str(self.root),
            "MISE_DATA_DIR": str(Path(self.temp.name) / "mise-data"),
            "MISE_STATE_DIR": str(Path(self.temp.name) / "mise-state"),
            "MISE_CACHE_DIR": str(Path(self.temp.name) / "mise-cache"),
            "MISE_GLOBAL_CONFIG_FILE": str(empty_config),
            "MISE_SYSTEM_CONFIG_FILE": str(empty_config),
            "MISE_TASK_OUTPUT": "interleave",
            "MISE_AUTO_INSTALL": "0",
            # Tests run without a terminal; never route fake sudo to a real Rex pane.
            "HEY_REX": "0",
        }

    def run_command(self, *args, cwd=None):
        return subprocess.run(
            args,
            cwd=cwd or self.root,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def copy_project(self):
        shutil.copy2(ROOT / "mise.toml", self.root)
        shutil.copytree(ROOT / "bin/hey.d", self.root / "bin/hey.d")
        runner = self.root / "bin/hey-task"
        runner.symlink_to(self.task_binary)
        (self.root / "bin/hey-task-desktop").symlink_to(self.desktop_binary)
        (self.root / "bin/hey-task-macos").symlink_to(self.macos_binary)
        (self.root / "bin/hey-task-prepare").symlink_to(self.prepare_binary)
        (self.root / "bin/hey-task-nuc").symlink_to(self.nuc_binary)
        (self.root / "bin/hey-task-snapshot").symlink_to(self.snapshot_binary)
        (self.root / "scripts").mkdir()
        shutil.copy2(ROOT / "scripts/validation.py", self.root / "scripts")

    def test_discovery_preserves_task_catalog_and_excludes_shared_helpers(self):
        self.assertEqual(list((ROOT / "bin/hey.d").rglob("*.nu")), [])
        self.copy_project()
        # An executable and a TOML task would both be discovered in a visible directory.
        helpers = self.root / "bin/hey.d/.lib"
        helpers.mkdir(exist_ok=True)
        decoy = helpers / "not-a-task"
        decoy.write_text("#!/bin/sh\nexit 99\n")
        decoy.chmod(0o755)
        (helpers / "not-tasks.toml").write_text('[tasks.helper-leak]\nrun = "exit 99"\n')
        expected = {
            'agent:adopt': ['agent-adopt'],
            'agent:checkpoint': ['agent-checkpoint'],
            'agent:complete': ['agent-complete'],
            'agent:context': [],
            'agent:start': ['agent-start'],
            'agent:sweep': ['agent-sweep'],
            'asus': [],
            'bench': [],
            'check': [],
            'deploy': [],
            'agents:prepare': [],
            'deploy:check': ['deploy-check'],
            'deploy:dry': ['deploy-dry'],
            'dev': [],
            'disks': [],
            'ergodox:build-flash': ['ergodox-build-flash'],
            'ergodox:build': ['ergodox-build'],
            'ergodox:draw': ['ergodox-draw'],
            'ergodox:edit': ['ergodox-edit'],
            'ergodox:flash': ['ergodox-flash'],
            'ergodox:info': ['ergodox-info'],
            'gc': [],
            'login-items': [],
            'meshify:observer-install': [],
            'meshify:play': ['meshify-play'],
            'mole:upgrade': ['mole-upgrade'],
            'nuc': [],
            'nuc:generations': ['nuc-generations'],
            'nuc:logs': ['nuc-logs'],
            'nuc:orb-quota': [],
            'nuc:rebuild': ['rebuild-nuc'],
            'nuc:rollback': ['nuc-rollback'],
            'nuc:service': ['nuc-service'],
            'nuc:ssh': ['nuc-ssh'],
            'nuc:status': ['nuc-status'],
            'nuc:test': ['nuc-test'],
            'nuc:worktree': ['nuc-worktree', 'nuc-wt'],
            'opencode:update': ['opencode-update'],
            'pi:update': ['pi-update'],
            'qa-changed': [],
            'rebuild': ['re'],
            'reclaim-mac-development': [],
            'repl': [],
            'rollback': [],
            'search': [],
            'setup-caches': [],
            'shell': [],
            'show': [],
            'skillkit:sync': ['skillkit-sync'],
            'skills:amp-stage-done': [],
            'skills:bump': ['skills-bump'],
            'skills:cleanup-local-leaks': ['skills-cleanup-local-leaks'],
            'skills:sync': ['skills-sync'],
            'skills:update': ['skills-update'],
            'sup': [],
            'test': [],
            'tinytouch-setup': [],
            'unas': [],
            'unas:recover': ['unas-recover'],
            'unas:ssh': ['unas-ssh'],
            'update': ['u', 'pull'],
            'upgrade': [],
            'xcode:setup': ['xcode-setup'],
            'zbench': [],
            'zbench:baseline': ['zbench-baseline'],
            'zbench:check': ['zbench-check'],
            'zbench:compare': ['zbench-compare'],
            'zbench:history': ['zbench-history'],
            'zbench:save': ['zbench-save'],
            'ztest': [],
        }
        nested = self.root / "nested"
        nested.mkdir()
        for cwd in (self.root, nested):
            with self.subTest(cwd=cwd):
                result = self.run_command("mise", "tasks", "--hidden", "--json", cwd=cwd)
                self.assertEqual(result.returncode, 0, result.stderr)
                tasks = json.loads(result.stdout)
                self.assertEqual({task["name"]: task["aliases"] for task in tasks}, expected)
                for task in tasks:
                    self.assertTrue(Path(task["source"]).is_relative_to(self.root / "bin/hey.d"))

    @unittest.skipUnless(sys.platform == "darwin", "tinyTouch requires macOS")
    def test_tinytouch_install_is_idempotent_and_pairing_is_explicit(self):
        self.copy_project()
        home = self.root / "private home"
        cli = home / ".local/bin/tinytouch"
        cli.parent.mkdir(parents=True)
        cli.write_text(
            '#!/bin/sh\n'
            'if [ "$1" = --version ]; then echo "tinyTouch CLI 0.1.35"; exit; fi\n'
            'printf "<%s>\\n" "$@"\nexit 23\n'
        )
        cli.chmod(0o755)
        self.env["HOME"] = str(home)
        for _ in range(2):
            result = self.run_command("hey", "tinytouch-setup")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("is installed", result.stdout)
            self.assertNotIn("<setup>", result.stdout)
        result = self.run_command(
            "hey", "tinytouch-setup", "--pair", "--port", "/dev/cu.test device"
        )
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertIn(
            "<--port>\n</dev/cu.test device>\n<setup>\n<--mode>\n<hid>\n<--skip-enroll>",
            result.stdout,
        )

    @unittest.skipUnless(sys.platform == "darwin", "tinyTouch requires macOS")
    def test_tinytouch_rejects_changed_installer_without_executing_it(self):
        self.copy_project()
        home = self.root / "private home"
        home.mkdir()
        tools = self.root / "fake-tools"
        tools.mkdir()
        curl = tools / "curl"
        curl.write_text(
            '#!/bin/sh\n'
            'while [ "$1" != --output ]; do shift; done\n'
            'printf \'touch "$HOME/untrusted-installer-ran"\\n\' > "$2"\n'
        )
        curl.chmod(0o755)
        self.env |= {"HOME": str(home), "PATH": f"{tools}{os.pathsep}{self.env['PATH']}"}
        result = self.run_command("hey", "tinytouch-setup", "--pair")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("installer checksum mismatch", result.stderr)
        self.assertFalse((home / "untrusted-installer-ran").exists())
        self.assertFalse((home / ".local/bin/tinytouch").exists())

    @unittest.skipUnless(sys.platform == "darwin", "tinyTouch requires macOS")
    def test_tinytouch_download_failure_explains_error_and_preserves_old_cli(self):
        self.copy_project()
        home = self.root / "private home"
        cli = home / ".local/bin/tinytouch"
        cli.parent.mkdir(parents=True)
        cli.write_text('#!/bin/sh\necho "tinyTouch CLI 0.0.1"\n')
        cli.chmod(0o755)
        original_cli = cli.read_bytes()
        tools = self.root / "fake-tools"
        tools.mkdir()
        curl = tools / "curl"
        curl.write_text('#!/bin/sh\necho "fixture: connection refused" >&2\nexit 22\n')
        curl.chmod(0o755)
        self.env |= {
            "HOME": str(home),
            "PATH": f"{tools}{os.pathsep}{self.env['PATH']}",
        }
        result = self.run_command("hey", "tinytouch-setup", "--pair")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "tinyTouch installer download failed; the installed CLI was not replaced",
            result.stderr,
        )
        self.assertIn("fixture: connection refused", result.stderr)
        self.assertNotIn("External command had a non-zero exit code", result.stderr)
        self.assertEqual(cli.read_bytes(), original_cli)
        self.assertFalse((home / "Library").exists())

    def test_discovered_file_dispatch_preserves_raw_arguments_and_exit_status(self):
        self.copy_project()
        script = self.root / "bin/hey.d/dispatch-fixture"
        script.write_text(
            f'#!{shutil.which("bash")}\n#MISE raw_args=true\n#MISE raw=true\n'
            'printf "<%s>\\n" "$@"\nexit 23\n'
        )
        script.chmod(0o755)
        nested = self.root / "nested"
        nested.mkdir()
        for command in [("mise", "run"), ("hey",)]:
            with self.subTest(command=command):
                result = self.run_command(
                    *command, "dispatch-fixture", "a b", "--help", "$(false)", cwd=nested
                )
                self.assertEqual(result.returncode, 23, result.stderr)
                self.assertEqual(result.stdout, "<a b>\n<--help>\n<$(false)>\n")

    def test_hey_uses_current_project_and_preserves_arguments_and_failure(self):
        (self.root / "mise.toml").write_text(
            '[tasks.echo]\nraw_args = true\nraw = true\nfile = "echo.sh"\n'
        )
        script = self.root / "echo.sh"
        script.write_text(f'#!{shutil.which("bash")}\nprintf "<%s>\\n" "$@"\nexit 23\n')
        script.chmod(0o755)
        self.env["DOTFILES"] = str(ROOT)
        self.env["FLAKE_DIR"] = str(ROOT)
        result = self.run_command("hey", "echo", "a b", "--help", "$(false)")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(result.stdout, "<a b>\n<--help>\n<$(false)>\n")

    def test_tasks_preserve_caller_tool_precedence_over_the_system_profile(self):
        self.copy_project()
        tools = self.root / "fake-tools"
        tools.mkdir()
        nix = tools / "nix"
        nix.write_text(
            f"#!{shutil.which('bash')}\nset -euo pipefail\n"
            'if [[ "$1" == eval ]]; then echo x86_64-linux; else printf "%s\\n" "$PATH"; fi\n'
        )
        nix.chmod(0o755)
        system_bin = "/run/current-system/sw/bin"
        inherited = [p for p in self.env["PATH"].split(os.pathsep) if p != system_bin]
        self.env["PATH"] = os.pathsep.join([str(tools), *inherited, system_bin])
        for command in [("mise", "run"), ("hey",)]:
            with self.subTest(command=command):
                result = self.run_command(*command, "show")
                self.assertEqual(result.returncode, 0, result.stderr)
                paths = result.stdout.strip().split(os.pathsep)
                self.assertLess(paths.index(str(tools)), paths.index(system_bin))
                self.assertEqual(paths.count(system_bin), 1)

    def test_check_matches_ci_from_subdirectory_despite_stale_flake_dir(self):
        self.copy_project()
        self.run_command("git", "init", "--quiet")
        initial = self.run_command(
            "git",
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "--allow-empty",
            "--no-gpg-sign",
            "-m",
            "base",
        )
        self.assertEqual(initial.returncode, 0, initial.stderr)
        (self.root / "owned space.md").write_text("changed\n")
        nested = self.root / "nested"
        nested.mkdir()
        self.env["FLAKE_DIR"] = str(ROOT)
        self.env["HEY_VALIDATION_RUNNER"] = "python"
        direct = self.run_command(
            "python3", "scripts/validation.py", "--plan", "owned space.md"
        )
        self.assertEqual(direct.returncode, 0, direct.stderr)
        expected = json.loads(direct.stdout)
        self.assertEqual(expected["files"], ["owned space.md"])
        for command in [
            ("mise", "run", "check"),
            ("hey", "check"),
        ]:
            with self.subTest(command=command):
                result = self.run_command(
                    *command, "--plan", "owned space.md", cwd=nested
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), expected)

    def test_agent_tasks_select_agent_run_with_literal_repo_arguments_and_no_extra_policy(self):
        self.copy_project()
        mise = shutil.which("mise")
        tools = self.root / "fake-tools"
        tools.mkdir()
        log = self.root / "agent-commands.jsonl"
        program = tools / "agent-run"
        program.write_text(
            f"#!{sys.executable}\nimport json, os, sys\n"
            "with open(os.environ['TEST_AGENT_LOG'], 'a') as log:\n"
            "    log.write(json.dumps([sys.argv[1:], os.getcwd(), os.environ.get('AGENT_RUN_ROOT')]) + '\\n')\n"
            "raise SystemExit(int(os.environ['TEST_AGENT_EXIT']))\n"
        )
        program.chmod(0o755)
        for name in ("agent-review", "agent-worklog-check"):
            tripwire = tools / name
            tripwire.write_text(
                f"#!{sys.executable}\nimport json, os\n"
                "with open(os.environ['TEST_AGENT_LOG'], 'a') as log:\n"
                f"    log.write(json.dumps(['forbidden', {name!r}]) + '\\n')\n"
                "raise SystemExit(91)\n"
            )
            tripwire.chmod(0o755)
        self.env.update(PATH=str(tools) + os.pathsep + self.env["PATH"], TEST_AGENT_LOG=str(log),
                        AGENT_RUN_ROOT="/stale-agent-root", TEST_AGENT_EXIT="0")
        explicit_repo = str(self.root / "explicit receipt repo")
        literal = ["--repo", explicit_repo, "", "a b", "$(touch must-not-exist)"]
        for command in ("start", "adopt", "checkpoint", "complete", "sweep"):
            for task in (f"agent:{command}", f"agent-{command}"):
                with self.subTest(task=task):
                    log.unlink(missing_ok=True)
                    result = self.run_command(mise, "run", task, *literal)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual([json.loads(row) for row in log.read_text().splitlines()],
                                     [[[command, *literal], str(self.root), "/stale-agent-root"]])
                    self.assertFalse((self.root / "must-not-exist").exists())
        self.env["TEST_AGENT_EXIT"] = "19"
        result = self.run_command(mise, "run", "agent-start", *literal)
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertFalse((self.root / ".agents").exists())

    def test_skills_sync_updates_only_the_catalog_pin_before_guarded_rebuild(self):
        self.copy_project()
        mise = shutil.which("mise")
        tools = self.root / "fake-tools"
        tools.mkdir()
        log = self.root / "skills-commands.jsonl"
        nix = tools / "nix"
        nix.write_text(
            f"#!{sys.executable}\nimport json, os, sys\n"
            "args = sys.argv[1:]\nassert args == ['flake', 'update', 'skills-catalog']\n"
            "with open(os.environ['TEST_SKILLS_LOG'], 'a') as log:\n"
            "    log.write(json.dumps(['nix', args, os.getcwd()]) + '\\n')\n"
            "raise SystemExit(int(os.environ['TEST_SYNC_EXIT']))\n"
        )
        nix.chmod(0o755)
        rebuild = self.root / "bin/hey.d/rebuild"
        rebuild.write_text(
            f"#!{sys.executable}\nimport json, os\n"
            "with open(os.environ['TEST_SKILLS_LOG'], 'a') as log:\n"
            "    log.write(json.dumps(['rebuild', [], os.getcwd()]) + '\\n')\n"
        )
        self.env.update(PATH=str(tools) + os.pathsep + self.env["PATH"],
                        TEST_SKILLS_LOG=str(log), FLAKE_DIR="/wrong-checkout")
        for exit_code in (0, 23):
            with self.subTest(exit_code=exit_code):
                log.unlink(missing_ok=True)
                self.env["TEST_SYNC_EXIT"] = str(exit_code)
                result = self.run_command(mise, "run", "skills-sync")
                self.assertEqual(result.returncode, exit_code, result.stderr)
                expected = [["nix", ["flake", "update", "skills-catalog"], str(self.root)]]
                if exit_code == 0:
                    expected.append(["rebuild", [], str(self.root)])
                self.assertEqual([json.loads(row) for row in log.read_text().splitlines()], expected)

    def test_task_names_and_aliases_reach_the_parser_without_running_operations(self):
        self.copy_project()
        for task, parameter in [
            ("re", "[ACTION]"),
            ("nuc", "[TARGET]"),
            ("deploy", "<HOST>"),
            ("nuc:worktree", "[CONFIGURATION]"),
            ("nuc-worktree", "[CONFIGURATION]"),
            ("nuc-wt", "dry-activate"),
            ("nuc:logs", "[UNIT]"),
            ("nuc-logs", "[UNIT]"),
            ("ergodox:flash", "[HEX]"),
            ("ergodox-flash", "[HEX]"),
            ("agents:prepare", "--workspace"),
            ("zbench", "[ARGS]..."),
            ("zbench:save", "[ARGS]..."),
            ("pi:update", "<VERSION>"),
            ("pi-update", "<VERSION>"),
            ("xcode:setup", "<APP>"),
            ("xcode-setup", "<APP>"),
            ("unas", "[MODE]"),
            ("unas:recover", "<ROOT>"),
            ("unas-recover", "<ROOT>"),
            ("u", "[INPUTS]..."),
            ("pull", "--override"),
            ("sup", "--host"),
        ]:
            with self.subTest(task=task):
                result = self.run_command("mise", "run", task, "--help")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(parameter, result.stdout)
                self.assertIn("Usage: hey", result.stdout)

    def test_pi_update_uses_selected_checkout_and_never_rebuilds_after_failure(self):
        self.copy_project()
        tools = self.root / "fake-tools"
        tools.mkdir()
        nix = tools / "nix"
        nix.write_text(
            f"#!{shutil.which('bash')}\nset -euo pipefail\n"
            'if [[ "$1" == eval ]]; then echo x86_64-linux; exit; fi\n'
            '[[ "$*" == "run $MISE_PROJECT_ROOT#pi.updater -- $MISE_PROJECT_ROOT/overlays/pi 1.5.0" ]] || exit 92\n'
            'exit "$TEST_UPDATE_EXIT"\n'
        )
        nix.chmod(0o755)
        rebuild = self.root / "bin/hey.d/rebuild"
        rebuild.write_text(
            f"#!{shutil.which('bash')}\nprintf 'rebuilt %s\\n' \"$MISE_PROJECT_ROOT\"\n"
        )
        self.env["PATH"] = f"{tools}:{self.env['PATH']}"
        self.env["FLAKE_DIR"] = "/wrong-checkout"
        for exit_code in (0, 23):
            with self.subTest(exit_code=exit_code):
                self.env["TEST_UPDATE_EXIT"] = str(exit_code)
                result = self.run_command("mise", "run", "pi-update", "1.5.0")
                self.assertEqual(result.returncode, exit_code, result.stderr)
                self.assertEqual(
                    result.stdout, f"rebuilt {self.root}\n" if exit_code == 0 else ""
                )

    @unittest.skipUnless(
        os.environ.get("PI_SELF_UPDATE_TEST_LAUNCHER"), "Nix-built Pi launcher required"
    )
    def test_packaged_pi_update_runs_real_guards_with_only_boundary_mocks(self):
        self.copy_project()
        tools = self.root / "fake-tools"
        tools.mkdir()
        log = self.root / "operations"
        wrappers = self.root / "host-wrappers"
        profile = self.root / "host-profile"
        wrappers.mkdir()
        profile.mkdir()
        self.env.update(
            PATH=str(tools),
            HOME=str(Path(self.temp.name) / "home"),
            GH_CONFIG_DIR=str(Path(self.temp.name) / "gh"),
            FLAKE_DIR=str(self.root),
            TEST_LOG=str(log),
            TEST_OVERRIDES=str(self.root / "caller-tools"),
            TEST_PRIVILEGED_LOG=str(self.root / "privileged-calls"),
            NIX_CONFIG="experimental-features = nix-command flakes",
            XDG_CACHE_HOME=str(Path(self.temp.name) / "cache"),
        )
        for key in (
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GITHUB_ENTERPRISE_TOKEN",
            "GH_HOST",
        ):
            self.env.pop(key, None)
        Path(self.env["HOME"]).mkdir()
        (Path(self.env["HOME"]) / ".config").mkdir()
        (Path(self.env["HOME"]) / ".config/dotfiles").symlink_to(self.root)
        self.env["GH_PROMPT_DISABLED"] = "1"
        bash = shutil.which("bash")

        def executable(name, body, directory=tools):
            path = directory / name
            path.write_text(f"#!{bash}\nset -euo pipefail\n" + body)
            path.chmod(0o755)
            return path

        activation_body = 'echo activation >> "$TEST_LOG"\nexit "$TEST_ACTIVATION_EXIT"\n'
        activation = executable("darwin-rebuild", activation_body, profile)
        executable("nixos-rebuild", activation_body, profile)
        executable("sudo", 'echo sudo >> "$TEST_PRIVILEGED_LOG"\nexec "$@"\n', wrappers)
        executable("sudo", 'echo unsafe-sudo >> "$TEST_LOG"\nexit 96\n', profile)
        executable(
            "nix",
            """
case "$1" in
  eval) echo x86_64-linux ;;
  run)
    [[ "$*" == "run $MISE_PROJECT_ROOT#pi.updater -- $MISE_PROJECT_ROOT/overlays/pi 1.5.0" ]] || exit 94
    echo update >> "$TEST_LOG"; exit "$TEST_UPDATE_EXIT" ;;
  flake)
    echo archive >> "$TEST_LOG"
    if [[ "$TEST_OS" == macos ]]; then
      if [[ "$TEST_AUTH" == present ]]; then
        [[ "$NIX_CONFIG" == *'access-tokens = github.com=fixture-only-token'* ]] || exit 91
      else
        [[ "$NIX_CONFIG" == 'experimental-features = nix-command flakes' ]] || exit 92
        exit 41
      fi
    fi
    exit "$TEST_ARCHIVE_EXIT" ;;
  build)
    system="$MISE_PROJECT_ROOT/built-system"
    installable="${!#}"
    if [[ "$installable" == *"#darwinConfigurations.hey.system" ]]; then
      # hey's prebuilt flake must name the system it just built.
      grep -qF "outPath = builtins.storePath \\"$system\\";" "${installable%%#*}/flake.nix" || exit 95
      echo resolve >> "$TEST_LOG"
    else
      echo build >> "$TEST_LOG"
      mkdir -p "$system/sw/bin"
      : > "$system/activate"
      printf '#!%s\n%s' "$BASH" "$TEST_ACTIVATION_BODY" > "$system/sw/bin/darwin-rebuild"
      chmod +x "$system/sw/bin/darwin-rebuild"
    fi
    printf '[{"drvPath":"%s.drv","outputs":{"out":"%s"}}]\n' "$system" "$system" ;;
  *) exit 93 ;;
esac
""",
        )
        (profile / "nix").symlink_to(tools / "nix")
        native = self.root / "guarded-hey-task"
        compile_native_tasks(
            native,
            {
                "/run/current-system/sw/bin": profile,
                "/run/wrappers/bin": wrappers,
                "/nix/var/nix/profiles/default/bin": self.root / "nix-profile",
                "/usr/bin/sudo": wrappers / "sudo",
            },
            fake_platform=True,
        )
        runner = self.root / "bin/hey-task"
        runner.unlink()
        runner.symlink_to(native)
        wait = self.root / "bin/hey.d/.lib/wait-homebrew-idle.sh"
        wait.write_text(f"#!{bash}\nexit 0\n")
        self.env["TEST_ACTIVATION_BODY"] = activation_body
        (self.root / "flake.lock").write_text("{}\n")
        (self.root / "flake.nix").write_text("{}\n")
        git = shutil.which("git")
        subprocess.run([git, "init", "--quiet", str(self.root)], check=True)
        subprocess.run([git, "-C", str(self.root), "add", "."], check=True)
        launcher = self.root / "pi-self-update"
        launcher.write_text(
            Path(os.environ["PI_SELF_UPDATE_TEST_LAUNCHER"])
            .read_text()
            .replace("/run/current-system/sw/bin", str(profile))
            .replace("/run/wrappers/bin", str(wrappers))
        )
        launcher.chmod(0o755)
        for os_name in ("linux", "macos"):
            for case in (
                "success",
                "caller-tools",
                "dotfiles",
                "home",
                "invalid-lock",
                "conflict",
                "no-auth",
                "auth-failure",
                "update-failure",
                "archive-failure",
                "private-auth",
                "private-auth-failure",
                "private-auth-caller",
                "activation-failure",
                "fallback",
            ):
                if os_name == "macos" and case.startswith("private-auth"):
                    continue
                with self.subTest(os=os_name, case=case):
                    self.env.pop("FLAKE_DIR", None)
                    self.env.pop("DOTFILES", None)
                    if case == "dotfiles":
                        self.env["DOTFILES"] = str(self.root)
                    elif case != "home":
                        self.env["FLAKE_DIR"] = str(self.root)
                        self.env["DOTFILES"] = "/wrong-lower-priority-checkout"
                    self.env.update(
                        TEST_OS=os_name,
                        TEST_AUTH="absent"
                        if case in ("no-auth", "auth-failure")
                        else "present",
                        TEST_UPDATE_EXIT="23" if case == "update-failure" else "0",
                        TEST_ARCHIVE_EXIT="42"
                        if case in ("archive-failure", "private-auth-failure")
                        else "0",
                        TEST_ACTIVATION_EXIT="43"
                        if case == "activation-failure"
                        else "0",
                    )
                    self.env.pop("GH_TOKEN", None)
                    if case != "no-auth":
                        self.env["GH_TOKEN"] = "fixture-only-token"
                    if case == "auth-failure":
                        executable("gh", "exit 23\n")
                    else:
                        (tools / "gh").unlink(missing_ok=True)
                    if case.startswith("private-auth"):
                        executable(
                            "nix-private-github",
                            'echo "$1" >> "$TEST_PRIVILEGED_LOG"\nexec "$@"\n',
                            profile,
                        )
                    else:
                        (profile / "nix-private-github").unlink(missing_ok=True)
                    if case == "private-auth-caller":
                        executable(
                            "sudo",
                            'echo caller-sudo >> "$TEST_PRIVILEGED_LOG"\nexec "$@"\n',
                        )
                    else:
                        (tools / "sudo").unlink(missing_ok=True)
                    Path(self.env["TEST_PRIVILEGED_LOG"]).unlink(missing_ok=True)
                    for name in ("mise",):
                        if case == "caller-tools":
                            executable(
                                name,
                                f'echo {name} >> "$TEST_OVERRIDES"\n'
                                f'exec "{shutil.which(name)}" "$@"\n',
                            )
                        else:
                            (tools / name).unlink(missing_ok=True)
                    Path(self.env["TEST_OVERRIDES"]).unlink(missing_ok=True)
                    lock = (
                        "bad json\n"
                        if case == "invalid-lock"
                        else "<<<<<<< conflict\n"
                        if case == "conflict"
                        else "{}\n"
                    )
                    (self.root / "flake.lock").write_text(lock)
                    if case == "fallback":
                        activation.rename(profile / "activation")
                    log.unlink(missing_ok=True)
                    result = self.run_command(launcher, "1.5.0", cwd=self.temp.name)
                    if case == "fallback":
                        (profile / "activation").rename(activation)
                    operations = log.read_text().splitlines()
                    expected = ["update"]
                    if case not in ("invalid-lock", "conflict", "update-failure"):
                        expected.append("archive")
                        if case not in (
                            "archive-failure",
                            "private-auth-failure",
                        ) and not (
                            os_name == "macos" and case in ("no-auth", "auth-failure")
                        ):
                            if os_name == "macos":
                                # Evaluate once as the caller; root switches
                                # to that prebuilt system via darwin-rebuild.
                                expected += ["build", "resolve"]
                            expected.append("activation")
                    self.assertEqual(operations, expected, result.stderr)
                    success = case in (
                        "success",
                        "caller-tools",
                        "dotfiles",
                        "home",
                        "fallback",
                        "private-auth",
                        "private-auth-caller",
                    ) or (os_name == "linux" and case in ("no-auth", "auth-failure"))
                    self.assertEqual(result.returncode == 0, success, result.stderr)
                    if case == "invalid-lock":
                        self.assertIn("flake.lock is not valid JSON", result.stderr)
                    if case == "conflict":
                        self.assertIn(
                            "flake.lock contains git conflict markers", result.stderr
                        )
                    self.assertNotIn(
                        "fixture-only-token", result.stdout + result.stderr
                    )
                    if case.startswith("private-auth"):
                        self.assertEqual(
                            Path(self.env["TEST_PRIVILEGED_LOG"])
                            .read_text()
                            .splitlines(),
                            ["sudo", "nix"]
                            if case == "private-auth-failure"
                            else ["caller-sudo", "nix", "sudo", "nixos-rebuild"]
                            if case == "private-auth-caller"
                            else ["sudo", "nix", "sudo", "nixos-rebuild"],
                        )
                    if case == "caller-tools":
                        self.assertEqual(
                            set(
                                Path(self.env["TEST_OVERRIDES"])
                                .read_text()
                                .splitlines()
                            ),
                            {"mise"},
                        )

    def test_environment_and_dev_credentials_stay_scoped(self):
        self.copy_project()
        self.env.pop("WORKTRUNK_WORKTREE_PATH", None)
        result = self.run_command(
            "mise",
            "exec",
            "--",
            "bash",
            "-c",
            'test -z "${WORKTRUNK_WORKTREE_PATH+x}" && printenv BEADS_NO_DAEMON',
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "1\n")

        # Stand in for Nix's process boundary, without evaluating or activating hosts.
        tools = self.root / "fake-tools"
        tools.mkdir()
        for name, body in {
            "gh": """
[[ "$*" == 'auth token --hostname github.com' ]] || exit 93
case "$TEST_AUTH" in
  available) printf 'fixture-token\\n' ;;
  empty) : ;;
  missing) exit 127 ;;
  failure) printf 'fixture-token\\n'; exit 1 ;;
esac
""",
            "nix": """
expected_config="$TEST_CALLER_CONFIG"
if [[ "$TEST_AUTH" == available ]]; then
  expected_config+=$'\\nextra-access-tokens = github.com=fixture-token'
fi
[[ "${NIX_CONFIG:-}" == "$expected_config" ]] || exit 90
[[ "$1" == develop && "$2" == "$MISE_PROJECT_ROOT#$TEST_SHELL" ]] || exit 91
[[ "$3" == --no-update-lock-file ]] || exit 94
while [[ "$1" != --command ]]; do
  if [[ "$1" == --unset ]]; then shift; unset "$1"; fi
  shift
done
# Nix runs shellHook here, before the command used to restore the caller's config.
[[ -z "${NIX_CONFIG+x}" ]] || exit 92
shift
exec "$@"
""",
        }.items():
            script = tools / name
            script.write_text(
                f"#!{shutil.which('bash')}\nset -euo pipefail\n" + body + "\n"
            )
            script.chmod(0o755)
        self.env["PATH"] = f"{tools}:{self.env['PATH']}"
        for auth in ("available", "empty", "missing", "failure"):
            for configured in (False, True):
                for shell in ("default", "full"):
                    with self.subTest(auth=auth, configured=configured, shell=shell):
                        caller_config = (
                            "keep-going = true\naccess-tokens = git.example.com=existing-token"
                            if configured
                            else ""
                        )
                        self.env.pop("NIX_CONFIG", None)
                        if configured:
                            self.env["NIX_CONFIG"] = caller_config
                        self.env.update(
                            TEST_AUTH=auth,
                            TEST_CALLER_CONFIG=caller_config,
                            TEST_SHELL=shell,
                        )
                        result = self.run_command(
                            "mise",
                            "run",
                            "dev",
                            shell,
                            "bash",
                            "-c",
                            'test "$NIX_CONFIG" = "$TEST_CALLER_CONFIG" && '
                            'test -z "${DOTFILES_DEV_NIX_CONFIG+x}" && '
                            'printf "%s\\n" "$NIX_CONFIG"',
                        )
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stdout, caller_config + "\n")
                        self.assertNotIn("fixture-token", result.stdout + result.stderr)
        invalid = self.run_command("mise", "run", "dev", "unknown")
        self.assertEqual(invalid.returncode, 2, invalid.stderr)


@unittest.skipUnless(
    shutil.which("blood" if os.environ.get("HEY_TEST_BLOOD_SOURCE") else "bend") and shutil.which("clang") and shutil.which("bash"),
    "Native compiler, clang and bash required",
)
class SystemRebuildTests(unittest.TestCase):
    """Run native rebuild policy with remapped host and privilege boundaries."""

    @classmethod
    def setUpClass(cls):
        cls.fixture = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.fixture.cleanup)
        base = Path(cls.fixture.name).resolve()
        cls.current_case = base / "case"
        cls.native = base / "hey-task"
        compile_native_tasks(
            cls.native,
            {
                "/run/current-system/sw/bin": cls.current_case / "current-system-bin",
                "/run/wrappers/bin": cls.current_case / "wrappers",
                "/nix/var/nix/profiles/default/bin": cls.current_case / "no-profile",
                "/usr/bin/sudo": cls.current_case / "wrappers/sudo",
            },
            fake_platform=True,
        )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name).resolve()
        # Reuse compiled code, but never another test's files or operations.
        self.current_case.symlink_to(base, target_is_directory=True)
        self.addCleanup(self.current_case.unlink)
        self.flake = base / "flake with spaces"
        self.tools = base / "tools"
        self.profile = base / "current-system-bin"
        self.wrappers = base / "wrappers"
        self.system = base / "store" / "built-system"
        self.log = base / "operations"
        self.cache = base / "cache"
        for directory in (self.flake, self.tools, self.profile, self.wrappers):
            directory.mkdir()
        lib = self.flake / "bin/hey.d/.lib"
        lib.mkdir(parents=True)
        self.bash = shutil.which("bash")
        (lib / "wait-homebrew-idle.sh").write_text(f"#!{self.bash}\nexit 0\n")
        # Each stub logs: tool, whether it runs under (fake) sudo, arguments.
        record = (
            'args="$*"\n'
            'printf "%s\\t%s\\t%s\\n" "${0##*/}" "${FAKE_ROOT:-0}" "$args" >> "$TEST_LOG"\n'
        )
        self.executable("sudo", 'export FAKE_ROOT=1\nexec "$@"\n', self.wrappers)
        self.executable("gh", "exit 1\n")
        if not shutil.which("ps"):
            # Nix build sandboxes have no ps; the lock then falls back to kill -0.
            self.executable("ps", "exit 0\n")
        # Fake Nix: the host config "evaluates" to TEST_SYSTEM; a prebuilt
        # flake evaluates to whatever store path its flake.nix names.
        self.executable(
            "nix",
            record
            + """
case "$1" in
  eval) echo aarch64-darwin ;;
  flake) ;;
  build)
    installable="${!#}"
    if [[ "$installable" == *"#darwinConfigurations.TestHost.system" ]]; then
      out="$TEST_SYSTEM"
      mkdir -p "$out/sw/bin"
      : > "$out/activate"
      cp "$TEST_DARWIN_REBUILD" "$out/sw/bin/darwin-rebuild"
    else
      out=$(sed -n 's/.*outPath = builtins.storePath "\\(.*\\)";/\\1/p' "${installable%%#*}/flake.nix")
    fi
    link=result
    while (($#)); do
      case "$1" in
        --no-link) link= ;;
        --out-link) link="$2"; shift ;;
      esac
      shift
    done
    [[ -z "$link" ]] || ln -sfn "$out" "$link"
    printf '[{"drvPath":"%s.drv","outputs":{"out":"%s"}}]\\n' "$out" "$out" ;;
  *) exit 93 ;;
esac
""",
        )
        # Upstream darwin-rebuild stand-in: shows which system its --flake names.
        darwin_rebuild = self.executable(
            "darwin-rebuild-stub",
            record
            + """
while (($#)); do
  if [[ "$1" == --flake ]]; then
    flake="${2%%#*}/flake.nix"
    if [[ "$2" == *"#hey" ]]; then
      [[ -f "$flake" ]] || exit 96
      echo "flake-system: $(grep -o 'storePath "[^"]*"' "$flake" | tr '\\n' ' ')" >> "$TEST_LOG"
    fi
  fi
  shift
done
exit "${TEST_ACTIVATION_EXIT:-0}"
""",
            base,
        )
        self.current = self.profile / "darwin-rebuild"
        shutil.copy2(darwin_rebuild, self.current)
        self.env = {
            "PATH": f"{self.tools}:{os.environ['PATH']}",
            "HOME": str(base),
            "XDG_CACHE_HOME": str(self.cache),
            "MISE_PROJECT_ROOT": str(self.flake),
            "FLAKE_HOST": "TestHost",
            "TEST_OS": "macos",
            "TEST_LOG": str(self.log),
            "TEST_SYSTEM": str(self.system),
            "TEST_DARWIN_REBUILD": str(darwin_rebuild),
        }
        self.lock = self.cache / "hey/system-eval.lock"
        self.env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
        (self.flake / "flake.lock").write_text("{}\n")
        (self.flake / "flake.nix").write_text("{}\n")
        subprocess.run(["git", "init", "--quiet", str(self.flake)], env=self.env, check=True)
        subprocess.run(["git", "-C", str(self.flake), "add", "flake.lock", "flake.nix"], env=self.env, check=True)
        self.host_build = (
            "build --log-format raw --json --out-link {link} --no-write-lock-file "
            f"{self.flake}#darwinConfigurations.TestHost.system"
        )

    def executable(self, name, body, directory=None):
        path = (directory or self.tools) / name
        path.write_text(f"#!{self.bash}\nset -euo pipefail\n{body}")
        path.chmod(0o755)
        return path

    def native_process(self, *args):
        return subprocess.Popen(
            [self.native, "rebuild", *args],
            cwd=self.flake,
            env=self.env,
            # Nixpkgs bash sources /etc/bashrc (resetting PATH) when stdin is a socket.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def rebuild(self, *args):
        process = self.native_process(*args)
        stdout, stderr = process.communicate(timeout=120)
        return process.returncode, stdout, stderr

    def operations(self):
        if not self.log.exists():
            return []
        return [
            tuple(line.split("\t"))
            for line in self.log.read_text().splitlines()
            # nix eval/flake archive are context and pre-fetch, not the rebuild.
            if not line.startswith(("nix\t0\teval", "nix\t0\tflake"))
        ]

    def test_dirty_rebuild_names_tracked_edits_once_and_still_switches(self):
        git = ["git", "-C", str(self.flake), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git, "commit", "-qm", "base"], env=self.env, check=True)
        (self.flake / "untracked.nix").touch()
        code, _, stderr = self.rebuild()
        self.assertEqual(code, 0, stderr)
        self.assertNotIn("uncommitted changes", stderr)
        self.assertNotIn("warn-dirty", self.log.read_text())
        self.log.unlink()

        (self.flake / "local only.nix").touch()
        subprocess.run([*git, "add", "local only.nix"], env=self.env, check=True)
        (self.flake / "flake.nix").write_text("# private contents\n{}\n")
        before = subprocess.check_output([*git, "status", "--porcelain"], env=self.env)
        code, _, stderr = self.rebuild()
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr.count("uncommitted changes"), 1, stderr)
        self.assertIn("  M\tflake.nix\n  A\tlocal only.nix", stderr)
        self.assertNotIn("untracked.nix", stderr)
        self.assertNotIn("private contents", stderr)
        self.assertLess(stderr.index("uncommitted changes"), stderr.index("building the system"))
        self.assertIn("flake archive --no-update-lock-file --option warn-dirty false", self.log.read_text())
        build, _, activate, _ = self.operations()
        self.assertIn("--option warn-dirty false", build[2])
        self.assertTrue(activate[2].endswith(" switch"))
        self.assertEqual(subprocess.check_output([*git, "status", "--porcelain"], env=self.env), before)

    def assert_prebuilt_activation(self, action):
        code, _, stderr = self.rebuild(action)
        self.assertEqual(code, 0, stderr)
        build, resolve, activate, flake_system = self.operations()
        # The full host config is evaluated exactly once, by the caller.
        self.assertEqual(build[:2], ("nix", "0"))
        link = build[2].split()[5]
        self.assertEqual(build[2], self.host_build.format(link=link))
        self.assertEqual(Path(link).name, "system")
        # The caller confirms the generated flake resolves to that system.
        prebuilt = resolve[2].split()[-1].split("#")[0]
        self.assertEqual(
            resolve,
            ("nix", "0", "build --json --no-link --impure --no-write-lock-file "
             f"{prebuilt}#darwinConfigurations.hey.system"),
        )
        # Root runs only upstream darwin-rebuild, on that trivial flake.
        self.assertEqual(
            activate,
            ("darwin-rebuild", "1",
             f"--flake {prebuilt}#hey --no-write-lock-file --impure {action}"),
        )
        self.assertEqual(
            flake_system,
            (f'flake-system: storePath "{self.system}.drv" storePath "{self.system}" ',),
        )
        self.assertFalse(Path(prebuilt).exists(), "temporary flake left behind")
        self.assertFalse(self.lock.exists())

    def test_switch_evaluates_once_as_caller_then_switches_prebuilt_system(self):
        self.assert_prebuilt_activation("switch")

    def test_check_uses_the_same_prebuilt_system(self):
        self.assert_prebuilt_activation("check")

    def test_build_needs_no_root_and_leaves_result_link(self):
        code, stdout, stderr = self.rebuild("build", "-L")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            self.operations(),
            [("nix", "0", f"build --log-format raw --json --out-link {self.flake}/result "
              "--no-write-lock-file -L "
              f"{self.flake}#darwinConfigurations.TestHost.system")],
        )
        self.assertEqual((self.flake / "result").resolve(), self.system)
        self.assertIn(str(self.system), stdout)

    def test_profile_flags_keep_upstream_darwin_rebuild(self):
        code, _, stderr = self.rebuild("switch", "--rollback")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            self.operations(),
            [("darwin-rebuild", "1",
              f"--flake {self.flake}#TestHost --no-write-lock-file switch --rollback")],
        )

    def test_missing_current_darwin_rebuild_uses_the_built_one(self):
        self.current.unlink()
        code, _, stderr = self.rebuild("changelog")
        self.assertEqual(code, 0, stderr)
        build, activate = self.operations()
        self.assertEqual(
            build,
            ("nix", "0", "build --log-format raw --json --no-link --no-write-lock-file "
             f"{self.flake}#darwinConfigurations.TestHost.system"),
        )
        self.assertEqual(
            activate,
            ("darwin-rebuild", "1",
             f"--flake {self.flake}#TestHost --no-write-lock-file changelog"),
        )

    def test_build_failure_streams_diagnostics_and_never_activates(self):
        self.executable("nix", '''
case "$1" in
  eval) echo aarch64-darwin ;;
  flake) ;;
  build)
    printf "nix\\t0\\t%s\\n" "$*" >> "$TEST_LOG"
    echo 'builder failed before activation' >&2
    exit 37 ;;
esac
''')
        code, stdout, stderr = self.rebuild("switch")
        self.assertEqual(code, 37, stderr)
        self.assertIn("builder failed before activation", stderr)
        self.assertEqual(stdout, "")
        self.assertEqual(len(self.operations()), 1, self.operations())
        self.assertEqual(self.operations()[0][:2], ("nix", "0"))
        self.assertFalse(self.lock.exists())

    def test_activation_failure_propagates_and_releases_lock(self):
        self.env["TEST_ACTIVATION_EXIT"] = "43"
        code, _, stderr = self.rebuild("switch")
        self.assertEqual(code, 43, stderr)
        self.assertFalse(self.lock.exists())

    def test_rebuild_waits_for_live_lock_holder_and_reclaims_it_after_exit(self):
        holder = subprocess.Popen(["sleep", "60"])
        self.addCleanup(holder.kill)
        started = subprocess.run(
            ["ps", "-o", "lstart=", "-p", str(holder.pid)],
            env=self.env, capture_output=True, text=True,
        ).stdout.strip()
        self.lock.mkdir(parents=True)
        (self.lock / "owner.nuon").write_text(
            f'{{pid: {holder.pid}, started: "{started}", label: "other session", '
            f'cwd: "/elsewhere", acquired: "earlier"}}'
        )
        process = self.native_process("switch")
        self.addCleanup(process.kill)
        waiting = process.stderr.readline()
        while "waiting for the system-evaluation lock" not in waiting:
            self.assertNotEqual(waiting, "", "rebuild exited without waiting")
            waiting = process.stderr.readline()
        self.assertIn(f"pid {holder.pid}", waiting)
        self.assertIn("other session", waiting)
        self.assertIn("/elsewhere", waiting)
        time.sleep(3)
        self.assertEqual(self.operations(), [], "built while another evaluation held the lock")
        holder.kill()
        holder.wait()
        _, stderr = process.communicate(timeout=120)
        self.assertEqual(process.returncode, 0, stderr)
        self.assertIn("reclaiming stale system-evaluation lock", stderr)
        self.assertEqual(self.operations()[-2][2].split()[-1], "switch")
        self.assertFalse(self.lock.exists())


class RebuildSourceGuardTests(unittest.TestCase):
    """bin/hey.d/rebuild activates only from the repository's main checkout."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.main = self.tmp / "main"
        self.worktree = self.tmp / "worktree"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q", str(self.main)], check=True)
        subprocess.run([*git, "-C", str(self.main), "commit", "-q", "--allow-empty", "-m", "base"], check=True)
        subprocess.run([*git, "-C", str(self.main), "worktree", "add", "-q", "--detach", str(self.worktree)], check=True)
        # Stand in for the real rebuild: record the arguments it would receive.
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls"
        stub = self.bin / "hey-task"
        stub.write_text(
            f'#!/bin/sh\nprintf "%s\\n" "$*" >> {self.log}\n'
            'printf "%b" "${STUB_OUTPUT:-}"\nprintf "%b" "${STUB_ERROR:-}" >&2\nexit "${STUB_EXIT:-0}"\n'
        )
        stub.chmod(0o755)
        # A signed app the operator owns: where the App Management probe looks.
        self.home = self.tmp / "home"
        self.app = self.home / "Applications/Signed.app"
        (self.app / "Contents").mkdir(parents=True)

    def run_task(self, cwd, *args, **env):
        return subprocess.run(
            ["bash", str(ROOT / "bin/hey.d/rebuild"), *args],
            cwd=cwd,
            env=os.environ
            | {
                "PATH": f"{self.bin}:{os.environ['PATH']}",
                "HOME": str(self.home),
                "XDG_STATE_HOME": str(self.tmp / "state"),
            }
            | env,
            capture_output=True,
            text=True,
        )

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def transcripts(self):
        return sorted((self.tmp / "state/hey/rebuild").glob("*.log"))

    def hey_lines(self, stderr):
        return [line for line in stderr.splitlines() if not line.startswith("hey re: ")]

    def test_main_checkout_activates_with_arguments_intact(self):
        result = self.run_task(self.main, "--show-trace")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), ["rebuild --show-trace"])

    def test_worktree_activation_is_refused_and_names_the_main_checkout(self):
        result = self.run_task(self.worktree)
        self.assertEqual(result.returncode, 1)
        self.assertIn("refusing to activate", result.stderr)
        self.assertIn(str(self.main.resolve()), result.stderr)
        self.assertEqual(self.calls(), [])

    def test_directory_outside_git_is_refused(self):
        outside = self.tmp / "plain"
        outside.mkdir()
        result = self.run_task(outside)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.calls(), [])

    def test_non_activating_actions_run_from_a_worktree(self):
        for args in (["build"], ["check"], ["switch", "--dry-run"], ["--list-generations"], ["--rollback"], ["--help"]):
            with self.subTest(args=args):
                self.assertEqual(self.run_task(self.worktree, *args).returncode, 0)
        self.assertEqual(len(self.calls()), 6)

    def test_explicit_override_activates_from_a_worktree(self):
        result = self.run_task(self.worktree, HEY_REBUILD_FROM_WORKTREE="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), ["rebuild"])

    def deny_app_management(self):
        """Stand in for TCC: creating anything inside an app bundle gets EPERM."""
        stub = self.bin / "mkdir"
        stub.write_text(
            '#!/bin/sh\ncase "$*" in *.app/*) echo "mkdir: $1: Operation not permitted" >&2; exit 1;; esac\n'
            'exec /bin/mkdir "$@"\n'
        )
        stub.chmod(0o755)
        session = self.bin / "launchctl"
        session.write_text('#!/bin/sh\necho "${STUB_SESSION:-Aqua}"\n')
        session.chmod(0o755)

    @unittest.skipUnless(sys.platform == "darwin", "App Management is macOS-only")
    def test_permitted_app_update_probe_leaves_the_app_unchanged_and_activates(self):
        result = self.run_task(self.main)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), ["rebuild"])
        self.assertEqual(sorted(p.name for p in self.app.iterdir()), ["Contents"])

    @unittest.skipUnless(sys.platform == "darwin", "App Management is macOS-only")
    def test_activation_without_app_management_stops_before_building(self):
        self.deny_app_management()
        result = self.run_task(self.main)
        self.assertEqual(result.returncode, 1)
        self.assertIn("may not update apps", result.stderr)
        self.assertIn("System Settings > Privacy & Security > App Management", result.stderr)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.transcripts(), [])
        over_ssh = self.run_task(self.main, STUB_SESSION="Background")
        self.assertEqual(over_ssh.returncode, 1)
        self.assertIn("Remote Login", over_ssh.stderr)
        self.assertEqual(self.calls(), [])

    @unittest.skipUnless(sys.platform == "darwin", "App Management is macOS-only")
    def test_app_management_is_not_required_to_build_or_when_skipped(self):
        self.deny_app_management()
        self.assertEqual(self.run_task(self.main, "build").returncode, 0)
        skipped = self.run_task(self.main, HEY_REBUILD_SKIP_APP_MANAGEMENT="1")
        self.assertEqual(skipped.returncode, 0, skipped.stderr)
        self.assertEqual(self.calls(), ["rebuild build", "rebuild"])

    def test_activation_that_could_not_place_files_fails_the_rebuild(self):
        for line in (
            "Existing file '/Users/t/.claude/agents/coder.md' would be clobbered",
            "Moving '/Users/t/.claude/agents/coder.md' failed!",
            "cp: /Users/t/x: Permission denied",
        ):
            with self.subTest(line=line):
                result = self.run_task(self.main, STUB_OUTPUT=f"Activating linkGeneration\\n{line}\\n")
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, f"Activating linkGeneration\n{line}\n")
                self.assertIn("could not place some files", result.stderr)
                self.assertIn(f"  {line}", result.stderr)

    def test_failures_on_stderr_are_seen_and_streams_stay_separate(self):
        line = "Existing file '/Users/t/.zshrc' would be clobbered"
        result = self.run_task(self.main, STUB_OUTPUT="Activating checkLinkTargets\\n", STUB_ERROR=f"{line}\\n")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "Activating checkLinkTargets\n")
        self.assertEqual(self.hey_lines(result.stderr)[0], line)
        self.assertIn("could not place some files", result.stderr)

    def test_skipped_steps_are_summarised_without_failing(self):
        line = "Hex settings: skipped; restart Hex, then re-run activation"
        result = self.run_task(self.main, STUB_OUTPUT=f"Activating hexSettings\\n{line}\\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("activation steps were skipped", result.stderr)
        self.assertIn(f"  {line}", result.stderr)

    def test_indexing_permission_error_is_advisory_only_for_indexing(self):
        output = ("Activating linkGeneration\n"
                  "macos-dev-exclusions (activation): tmutil: Permission denied\n"
                  "Development indexing exclusions: skipped; run macos-dev-exclusions --check\n")
        result = self.run_task(self.main, STUB_OUTPUT=output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("macos-dev-exclusions --check", result.stderr)
        result = self.run_task(self.main, STUB_OUTPUT=output + "cp: /Users/t/x: Permission denied\n")
        self.assertEqual(result.returncode, 1, result.stderr)

    def test_clean_activation_and_build_log_noise_stay_quiet(self):
        noise = "builder: Permission denied while probing cache\\nActivating linkGeneration\\ndone\\n"
        result = self.run_task(self.main, STUB_OUTPUT=noise)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.hey_lines(result.stderr), [])

    def test_rebuild_failure_status_is_kept(self):
        result = self.run_task(self.main, STUB_EXIT="7", STUB_OUTPUT="Activating x\\nwould be clobbered\\n")
        self.assertEqual(result.returncode, 7)
        self.assertNotIn("could not place", result.stderr)

    def test_transcript_names_itself_first_and_ends_with_the_verdict(self):
        # Agents waiting on a rebuild pane read this verdict instead of a stale
        # pane capture that may still show a sudo prompt the operator answered.
        cases = (
            ({"STUB_OUTPUT": "Activating x\\ndone\\n"}, 0),
            ({"STUB_OUTPUT": "Activating x\\nwould be clobbered\\n"}, 1),
            ({"STUB_EXIT": "7"}, 7),
        )
        for env, status in cases:
            with self.subTest(status=status):
                before = set(self.transcripts())
                result = self.run_task(self.main, **env)
                self.assertEqual(result.returncode, status)
                (log,) = set(self.transcripts()) - before
                lines = result.stderr.splitlines()
                self.assertEqual(lines[0], f"hey re: log: {log} (its last line is the verdict once the run ends)")
                verdict = f"hey re: exit {status}; full log: {log}"
                self.assertEqual(lines[-1], verdict)
                self.assertEqual(log.read_text().splitlines()[-1], verdict)

    def test_non_activating_actions_keep_no_transcript(self):
        self.assertEqual(self.run_task(self.main, "build").returncode, 0)
        self.assertEqual(self.transcripts(), [])

    def run_at_terminal(self, **env):
        """Run the task the way a person does, on a terminal; return what stays on screen."""
        import pty

        controller, terminal = pty.openpty()
        process = subprocess.Popen(
            ["bash", str(ROOT / "bin/hey.d/rebuild")],
            cwd=self.main,
            env=os.environ
            | {
                "PATH": f"{self.bin}:{os.environ['PATH']}",
                "HOME": str(self.home),
                "XDG_STATE_HOME": str(self.tmp / "state"),
                "HEY_REBUILD_VERBOSE": "",
            }
            | env,
            stdin=terminal,
            stdout=terminal,
            stderr=terminal,
            start_new_session=True,
        )
        os.close(terminal)
        output = b""
        while True:
            try:
                chunk = os.read(controller, 65536)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
        os.close(controller)
        return process.wait(timeout=30), screen_rows(output)

    def test_terminal_shows_phases_warnings_and_verdict_while_the_log_keeps_everything(self):
        steps = "".join(f"Activating step{n}\\n" for n in range(40))
        output = (
            "building the system configuration...\\n"
            "warning: Git tree is dirty\\nwarning: Git tree is dirty\\n"
            f"{steps}trace: warning: option x is deprecated\\n  use option y\\nActivating last\\n"
        )
        status, rows = self.run_at_terminal(STUB_OUTPUT=output)
        self.assertEqual(status, 0, rows)
        (log,) = self.transcripts()
        self.assertEqual(
            rows,
            [
                f"hey re: log: {log} (its last line is the verdict once the run ends)",
                "building the system configuration...",
                "warning: Git tree is dirty",
                "trace: warning: option x is deprecated",
                "  use option y",
                f"hey re: exit 0; full log: {log}",
            ],
        )
        transcript = log.read_text()
        for n in range(40):
            self.assertIn(f"Activating step{n}\n", transcript)

    def test_terminal_keeps_everything_after_an_error_and_the_failing_tail(self):
        output = "Activating quiet\\nerror: builder for x failed\\nlast 2 log lines:\\n> boom\\n"
        status, rows = self.run_at_terminal(STUB_OUTPUT=output, STUB_EXIT="3")
        self.assertEqual(status, 3, rows)
        self.assertNotIn("Activating quiet", rows[: rows.index("hey re: last lines before the failure:")])
        for line in ("error: builder for x failed", "last 2 log lines:", "> boom"):
            self.assertIn(line, rows)
        self.assertTrue(rows[-1].startswith("hey re: exit 3; full log: "))

    def test_verbose_terminal_shows_every_line(self):
        status, rows = self.run_at_terminal(STUB_OUTPUT="Activating quiet\\n", HEY_REBUILD_VERBOSE="1")
        self.assertEqual(status, 0, rows)
        self.assertIn("Activating quiet", rows)


def screen_rows(output):
    """What a terminal still shows: erase-line redraws drop what they overwrote."""
    rows = []
    for row in output.decode(errors="replace").split("\n"):
        text = row.split("\r\x1b[K")[-1].replace("\r", "").replace("\x1b[0m", "")
        if text.strip():
            rows.append(text)
    return rows


class RebuildTerseTests(unittest.TestCase):
    """bin/hey.d/.lib/rebuild-terse decides what a rebuild leaves on screen."""

    def rows(self, text, *args):
        result = subprocess.run(
            [sys.executable, str(ROOT / "bin/hey.d/.lib/rebuild-terse"), *args],
            input=text.encode(),
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return screen_rows(result.stdout)

    def test_detail_stops_at_the_next_ordinary_line_but_an_error_keeps_the_rest(self):
        rows = self.rows("warning: a\n  detail\nnoise\n  indented noise\nerror: b\nplain\nmore\n")
        self.assertEqual(rows, ["warning: a", "  detail", "error: b", "plain", "more"])

    def test_a_phase_ends_the_error_and_colour_survives_classification(self):
        rows = self.rows("\x1b[31merror:\x1b[0m bad\nwhy\nHomebrew bundle...\nnoise\n")
        self.assertEqual(rows, ["\x1b[31merror: bad", "why", "Homebrew bundle..."])

    def test_progress_redraws_and_terminal_queries_leave_nothing(self):
        rows = self.rows("\x1b[?25l\rfetching 1/9\rfetching 9/9\r\x1b]11;?\x1b\\{\"status\":\"ok\"}\n")
        self.assertEqual(rows, [])

    def test_agent_status_marks_reach_the_terminal(self):
        mark = "\x1b]7501;state=working:id=hey\x1b\\"
        result = subprocess.run(
            [sys.executable, str(ROOT / "bin/hey.d/.lib/rebuild-terse")],
            input=f"{mark}noise\n".encode(),
            capture_output=True,
            timeout=30,
        )
        self.assertIn(mark.encode(), result.stdout)

    def test_a_prompt_without_a_newline_is_shown_while_it_waits(self):
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "bin/hey.d/.lib/rebuild-terse")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        process.stdin.write(b"Password:")
        process.stdin.flush()
        deadline = time.time() + 10
        shown = b""
        os.set_blocking(process.stdout.fileno(), False)
        while b"Password:" not in shown and time.time() < deadline:
            shown += process.stdout.read() or b""
            time.sleep(0.05)
        process.stdin.close()
        process.wait(timeout=10)
        process.stdout.close()
        self.assertIn(b"Password:", shown)

    def test_tail_prints_the_last_lines_as_plain_text(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "bin/hey.d/.lib/rebuild-terse"), "--tail", "2"],
            input=b"one\r\n\x1b[31mtwo\x1b[0m\r\n\r\nthree\r\n",
            capture_output=True,
            text=False,
            timeout=30,
        )
        self.assertEqual(result.stdout.decode(), "  two\n  three\n")


class CheckLogTests(unittest.TestCase):
    """bin/hey.d/check keeps every run in a log whose last line is the verdict."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        # Stand in for the validator: echo arguments on both streams, then exit as told.
        scripts = self.tmp / "project/scripts"
        scripts.mkdir(parents=True)
        (scripts / "validation.py").write_text(
            "import os, sys\n"
            "print('out', *sys.argv[1:])\n"
            "print('err', file=sys.stderr)\n"
            "sys.exit(int(os.environ.get('STUB_EXIT', '0')))\n"
        )

    def run_task(self, *args, **env):
        return subprocess.run(
            ["bash", str(ROOT / "bin/hey.d/check"), *args],
            env=os.environ
            | {
                "MISE_PROJECT_ROOT": str(self.tmp / "project"),
                "HEY_VALIDATION_RUNNER": "python",
                "XDG_STATE_HOME": str(self.tmp / "state"),
                # Fixture runs must not queue behind a real run on this machine.
                "HEY_MACHINE_LOCK": str(self.tmp / "fixture.lock"),
                "HEY_MACHINE_LOCK_HELD": "",
            }
            | env,
            capture_output=True,
            text=True,
        )

    def logs(self):
        return sorted((self.tmp / "state/hey/check").glob("*.log"))

    def test_success_is_logged_with_both_streams_and_a_final_verdict(self):
        result = self.run_task("docs/a.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "out docs/a.md\n")
        self.assertTrue(result.stderr.startswith("err\n"), result.stderr)
        (log,) = self.logs()
        lines = log.read_text().splitlines()
        self.assertIn("out docs/a.md", lines)
        self.assertIn("err", lines)
        self.assertEqual(lines[-1], f"hey check: exit 0; full log: {log}")
        self.assertIn(lines[-1], result.stderr)

    def test_failure_keeps_the_validator_exit_status(self):
        result = self.run_task(STUB_EXIT="3")
        self.assertEqual(result.returncode, 3)
        (log,) = self.logs()
        self.assertEqual(log.read_text().splitlines()[-1], f"hey check: exit 3; full log: {log}")

    def test_caller_chosen_log_path_is_used(self):
        target = self.tmp / "mine.log"
        self.assertEqual(self.run_task(HEY_CHECK_LOG=str(target)).returncode, 0)
        self.assertTrue(target.read_text().endswith(f"full log: {target}\n"))
        self.assertEqual(self.logs(), [])

    def test_plan_output_stays_machine_readable_and_unlogged(self):
        result = self.run_task("--plan", "docs/a.md")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "out --plan docs/a.md\n", "err\n"))
        self.assertEqual(self.logs(), [])

    def test_unwritable_state_directory_still_runs_the_check(self):
        blocker = self.tmp / "blocked"
        blocker.write_text("")
        result = self.run_task(XDG_STATE_HOME=str(blocker), STUB_EXIT="2")
        self.assertEqual(result.returncode, 2)
        self.assertIn("out", result.stdout)
        self.assertNotIn("full log", result.stderr)


class MachineLockTests(unittest.TestCase):
    """Rebuilds and checks from every worktree queue behind one lock in the main checkout."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.main = self.tmp / "main"
        self.worktree = self.tmp / "worktree"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q", str(self.main)], check=True)
        subprocess.run([*git, "-C", str(self.main), "commit", "-q", "--allow-empty", "-m", "base"], check=True)
        subprocess.run([*git, "-C", str(self.main), "worktree", "add", "-q", "--detach", str(self.worktree)], check=True)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("HEY_MACHINE_LOCK")}
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        # Stand-ins for the real work: hold the lock until told to stop.
        self.release = self.tmp / "release"
        hold = f'echo held; while [ ! -e {self.release} ]; do sleep 0.05; done\n'
        (bin_dir / "hey-task").write_text("#!/bin/sh\n" + hold)
        (bin_dir / "hey-task").chmod(0o755)
        project = self.tmp / "project/scripts"
        project.mkdir(parents=True)
        (project / "validation.py").write_text("print('checked')\n")
        self.env |= {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "MISE_PROJECT_ROOT": str(self.tmp / "project"),
            "HEY_VALIDATION_RUNNER": "python",
            "XDG_STATE_HOME": str(self.tmp / "state"),
        }

    def start_rebuild(self):
        holder = subprocess.Popen(
            ["bash", str(ROOT / "bin/hey.d/rebuild"), "build"],
            cwd=self.main, env=self.env, stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline(), "held\n")
        return holder

    def test_check_in_a_worktree_waits_for_a_rebuild_in_the_main_checkout(self):
        holder = self.start_rebuild()
        check = subprocess.Popen(
            ["bash", str(ROOT / "bin/hey.d/check")],
            cwd=self.worktree, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.addCleanup(check.wait)
        self.addCleanup(check.kill)
        waiting = check.stderr.readline()
        self.assertIn(f"hey: waiting for hey re (pid {holder.pid}) in ", waiting)
        self.assertIn(str((self.main / ".git/hey.lock").resolve()), waiting)
        self.assertIsNone(check.poll())
        self.release.touch()
        output, _ = check.communicate(timeout=30)
        self.assertEqual((check.returncode, output), (0, "checked\n"))

    def test_lock_is_released_when_its_holder_dies(self):
        holder = self.start_rebuild()
        holder.kill()
        holder.wait()
        result = subprocess.run(
            ["bash", str(ROOT / "bin/hey.d/check")],
            cwd=self.worktree, env=self.env, capture_output=True, text=True, timeout=30,
        )
        # A just-killed holder's last child may hold the lock for a moment, so a
        # brief wait is fine; the check must still get its turn without help.
        self.assertEqual((result.returncode, result.stdout), (0, "checked\n"))

    def test_a_run_started_under_the_lock_does_not_wait_for_itself(self):
        nested = ["python3", str(ROOT / "bin/hey.d/.lib/machine-lock"), "inner", "--", "echo", "ran"]
        result = subprocess.run(
            ["python3", str(ROOT / "bin/hey.d/.lib/machine-lock"), "outer", "--", *nested],
            cwd=self.main, env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "ran\n", ""))


if __name__ == "__main__":
    unittest.main()
