import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
MANAGE = REPO_ROOT / "hosts" / "meshify" / "omarchy" / "manage"


@unittest.skipIf(sys.platform == "darwin", "Omarchy is Linux-only")
class ManageCliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.root = Path(self.tempdir.name)
        self.module = self.root / "module"
        self.home = self.root / "home"
        self.module.mkdir()
        self.home.mkdir()
        shutil.copy2(MANAGE, self.module / "manage")
        # These cases are the Bash oracle; the Blood suite selects its own engine.
        engine = patch.dict(
            os.environ,
            MESHIFY_OMARCHY_ENGINE=os.environ.get("MESHIFY_OMARCHY_ENGINE", "bash"),
        )
        engine.start()
        self.addCleanup(engine.stop)

    def test_font_restore_rejects_bad_checksum_without_replacing_existing_font(self) -> None:
        font = self.home / ".local/share/fonts/GeistMonoHighlight.ttf"
        font.parent.mkdir(parents=True)
        font.write_bytes(b"existing font")
        curl = self.root / "curl"
        curl.write_text('#!/bin/bash\nprintf "corrupted download" > "${@: -1}"\n')
        curl.chmod(0o755)
        result = subprocess.run(
            ["bash", MANAGE.parent / "setup-geist-mono-highlight", "restore"],
            env={**os.environ, "HOME": str(self.home), "PATH": f"{self.root}:/usr/bin:/bin"},
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(font.read_bytes(), b"existing font")

    def test_hypr_computer_rejects_other_hosts_before_installing(self) -> None:
        uname = self.root / "uname"
        uname.write_text("#!/bin/sh\necho nuc\n")
        uname.chmod(0o755)
        result = subprocess.run(
            ["bash", MANAGE.parent / "setup-hypr-computer", "restore", self.home],
            env={**os.environ, "PATH": f"{self.root}:/usr/bin:/bin"},
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Meshify only", result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_hypr_computer_preserves_personal_rules_and_other_servers(self) -> None:
        codex = self.home / ".codex/AGENTS.md"
        codex.parent.mkdir()
        codex.write_text(
            "My rules\n<!-- meshify:hypr-computer -->\nOld default\n"
            "<!-- /meshify:hypr-computer -->\nMore rules\n"
        )
        pi = self.home / ".pi/agent/mcp.json"
        pi.parent.mkdir(parents=True)
        pi.write_text('{"mcpServers":{"other":{"command":"keep"}}}')

        def run(action):
            return subprocess.run(
                [
                    sys.executable,
                    MANAGE.parent / "hypr-computer-agents.py",
                    action,
                    "/shim",
                ],
                env={**os.environ, "HOME": str(self.home)},
                check=False,
                capture_output=True,
                text=True,
            )

        for action in ("restore", "restore", "check"):
            result = run(action)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(codex.read_text().startswith("My rules\n"))
        self.assertTrue(codex.read_text().endswith("More rules\n"))
        self.assertNotIn("Old default", codex.read_text())
        skill = Path("skills/using-hypr-computer/SKILL.md")
        self.assertEqual(codex.read_text().count(str(skill)), 1)
        installed = self.home / ".agents" / skill
        self.assertEqual(installed.read_text(), (MANAGE.parent / skill).read_text())
        installed.write_text("stale")
        self.assertNotEqual(run("check").returncode, 0)
        self.assertEqual(installed.read_text(), "stale")
        self.assertEqual(run("restore").returncode, 0)
        self.assertEqual(run("check").returncode, 0)
        self.assertTrue(
            (self.home / ".config/AGENTS.md").samefile(self.home / ".agents/AGENTS.md")
        )
        servers = json.loads(pi.read_text())["mcpServers"]
        self.assertEqual(servers["other"]["command"], "keep")
        self.assertEqual(servers["hypr-computer"]["command"], "/shim")
        codex.write_text("New rules\n")
        self.assertNotEqual(run("check").returncode, 0)
        self.assertEqual(codex.read_text(), "New rules\n")

    def write_json(self, relative_path: str, value: object) -> None:
        path = self.module / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + "\n")

    def write_minimal_module(self) -> None:
        source = self.module / "config" / "omarchy" / "shell.json"
        source.parent.mkdir(parents=True)
        source.write_text('{"bar": {}}\n')
        self.write_json(
            "manifest.json",
            {
                "schemaVersion": 1,
                "host": "meshify",
                "omarchy": {"version": "4.0.0-1"},
                "files": [
                    {
                        "source": "config/omarchy/shell.json",
                        "target": ".config/omarchy/shell.json",
                        "mode": "0600",
                        "sourceMode": "0644",
                    }
                ],
                "packages": [],
                "services": [],
                "privateState": [],
                "keyringSecrets": [],
                "manualRecovery": [],
                "inventory": {
                    "roots": [".config/omarchy"],
                    "omarchyDefaults": [],
                    "generated": [],
                    "manual": [],
                },
            },
        )
        self.write_json("plugins.lock.json", {"schemaVersion": 1, "plugins": []})

    def run_manage(
        self, *arguments: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self.module / "manage", *arguments],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

    def locked_install_environment(self) -> dict[str, str]:
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        scripts = {
            "fixture-command": "exit 0",
            "omarchy": (
                "if [[ $1 == version ]]; then echo 4.0.0-1; fi\n"
                'if [[ $1 == plugin && $2 == list ]]; then echo "[]"; fi'
            ),
            "omarchy-shell": "exit 0",
            "hyprctl": "exit 0",
            "curl": 'echo download >> "$ACTION_LOG"; cp "$DOWNLOAD" "${@: -1}"',
            "pkexec": 'exec "$@"',
            "sudo": 'exec "$@"',
            "pacman": (
                'case "$1" in\n'
                '  -Q) cat "$PACKAGE_STATE" ;;\n'
                '  -Qp) echo "${ARCHIVE_ID:-fixture-package 2.0-1}" ;;\n'
                '  -U) echo install >> "$ACTION_LOG"; echo "fixture-package 2.0-1" > "$PACKAGE_STATE" ;;\n'
                "  *) exit 1 ;;\nesac"
            ),
        }
        for name, body in scripts.items():
            path = fake_bin / name
            path.write_text(f"#!/usr/bin/env bash\nset -e\n{body}\n")
            path.chmod(0o755)
        env = os.environ.copy()
        env.update(
            HOME=str(self.home),
            PATH=f"{fake_bin}:{env['PATH']}",
            ACTION_LOG=str(self.root / "actions.log"),
            PACKAGE_STATE=str(self.root / "package.state"),
            DOWNLOAD=str(self.root / "download"),
        )
        return env

    def test_pi_restore_uses_target_home_not_callers_agent(self) -> None:
        self.write_minimal_module()
        env = self.locked_install_environment()
        (self.root / "bin" / "systemctl").symlink_to("/usr/bin/true")
        env["PI_CODING_AGENT_DIR"] = str(self.root / "caller-agent")
        setup = self.module / "setup-pi"
        setup.write_text(
            '#!/bin/sh\necho "$PI_CODING_AGENT_DIR" > "$HOME/agent-path"\n'
        )
        setup.chmod(0o755)
        target = self.root / "alternate"
        target.mkdir()
        result = self.run_manage(
            "restore", "--home", str(target), "--no-secrets", env=env
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            (target / "agent-path").read_text().strip(), str(target / ".pi/agent")
        )

    def test_archive_restore_checks_drift_and_is_idempotent(self) -> None:
        self.write_minimal_module()
        env = self.locked_install_environment()
        (self.root / "bin" / "systemctl").symlink_to("/usr/bin/true")
        payload = b"locked package fixture"
        Path(env["DOWNLOAD"]).write_bytes(payload)
        Path(env["PACKAGE_STATE"]).write_text("fixture-package 1.0-1\n")
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["packages"] = [
            {
                "name": "fixture-package",
                "command": "fixture-command",
                "manager": "archive",
                "version": "2.0-1",
                "url": "https://example.invalid/fixture.pkg.tar.zst",
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ]
        self.write_json("manifest.json", manifest)
        drift = self.run_manage("check", "--no-secrets", env=env)
        self.assertIn("package version drift", drift.stdout + drift.stderr)
        for _ in range(2):
            result = self.run_manage("restore", "--no-secrets", env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(Path(env["ACTION_LOG"]).read_text(), "download\ninstall\n")

        # The right checksum alone must not permit installing the wrong package.
        Path(env["PACKAGE_STATE"]).unlink()
        env["ARCHIVE_ID"] = "wrong-package 2.0-1"
        result = self.run_manage("restore", "--no-secrets", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("identity mismatch", result.stderr)
        self.assertFalse(Path(env["PACKAGE_STATE"]).exists())

        # Corrupted bytes must fail before privilege escalation/installation.
        Path(env["DOWNLOAD"]).write_bytes(b"tampered")
        result = self.run_manage("restore", "--no-secrets", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum mismatch", result.stderr)
        self.assertFalse(Path(env["PACKAGE_STATE"]).exists())

    def test_restore_keeps_meshify_on_local_ethernet(self) -> None:
        self.write_minimal_module()
        env = self.locked_install_environment()
        manifest = json.loads((self.module / "manifest.json").read_text())
        packages = json.loads(MANAGE.with_name("manifest.json").read_text())["packages"]
        manifest["packages"] = [p for p in packages if p["name"] == "tailscale"]
        self.write_json("manifest.json", manifest)
        Path(env["PACKAGE_STATE"]).write_text("tailscale 1.0-1\n")
        (self.root / "bin" / "systemctl").symlink_to("/usr/bin/true")
        cli = self.root / "bin" / "tailscale"
        cli.write_text(
            "#!/usr/bin/env bash\n"
            'echo "$*" >> "$ACTION_LOG"\n'
            'case "$*" in\n'
            '  "debug prefs") cat "$HOME/prefs" ;;\n'
            '  "set --accept-routes=false") echo \'{"RouteAll":false}\' > "$HOME/prefs" ;;\n'
            "  *) exit 1 ;;\nesac\n"
        )
        cli.chmod(0o755)
        offline = self.run_manage("restore", "--no-system", "--no-secrets", env=env)
        self.assertEqual(offline.returncode, 0, offline.stderr)
        self.assertFalse(Path(env["ACTION_LOG"]).exists())
        for prefs in ('{"RouteAll":true}', "{}", ""):
            (self.home / "prefs").write_text(prefs)
            check = self.run_manage("check", "--no-secrets", env=env)
            self.assertNotEqual(check.returncode, 0)
            self.assertIn("--accept-routes=false", check.stderr)
        for _ in range(2):
            result = self.run_manage("restore", "--no-secrets", env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(
                json.loads((self.home / "prefs").read_text()), {"RouteAll": False}
            )

    def test_library_package_needs_no_command_but_must_be_installed(self) -> None:
        self.write_minimal_module()
        env = self.locked_install_environment()
        systemctl = self.root / "bin" / "systemctl"
        systemctl.write_text("#!/usr/bin/env bash\nexit 0\n")
        systemctl.chmod(0o755)
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["packages"] = [{"name": "fixture-library", "manager": "repo"}]
        self.write_json("manifest.json", manifest)
        (self.root / "bin" / "omarchy").write_text(
            "#!/usr/bin/env bash\n"
            'case "$*" in\n'
            '  "version") echo 4.0.0-1 ;;\n'
            '  "plugin list --json") echo "[]" ;;\n'
            '  "pkg add fixture-library") echo install >> "$ACTION_LOG"; '
            'echo "fixture-library 1.0-1" > "$PACKAGE_STATE" ;;\n'
            "esac\n"
        )
        for _ in range(2):
            result = self.run_manage("restore", "--no-secrets", env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(Path(env["ACTION_LOG"]).read_text(), "install\n")

        Path(env["PACKAGE_STATE"]).unlink()
        result = self.run_manage("check", "--no-secrets", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing package: fixture-library", result.stderr)
        self.assertNotIn("missing command:", result.stderr)


    def git(self, cwd: Path, *arguments: str) -> str:
        result = subprocess.run(
            ["git", "-C", cwd, *arguments],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    def create_plugin_remote(
        self, plugin_id: str = "example.plugin", setup_script: str | None = None
    ) -> tuple[Path, str, str]:
        work = self.root / "plugin-work"
        remote = self.root / "plugin.git"
        work.mkdir()
        self.git(work, "init", "-b", "main")
        self.git(work, "config", "user.name", "Test")
        self.git(work, "config", "user.email", "test@example.invalid")
        (work / "manifest.json").write_text(
            json.dumps(
                {
                    "id": plugin_id,
                    "name": "Example",
                    "description": "Fixture",
                    "version": "1.0.0",
                    "schemaVersion": 1,
                    "kinds": ["service"],
                    "entryPoints": {"service": "Service.qml"},
                }
            )
            + "\n"
        )
        (work / "Service.qml").write_text("// version one\n")
        if setup_script is not None:
            (work / "setup").write_text(setup_script)
            (work / "setup").chmod(0o755)
        self.git(work, "add", ".")
        self.git(work, "commit", "-m", "version one")
        first = self.git(work, "rev-parse", "HEAD")
        (work / "Service.qml").write_text("// version two\n")
        self.git(work, "commit", "-am", "version two")
        second = self.git(work, "rev-parse", "HEAD")
        subprocess.run(
            ["git", "clone", "--bare", work, remote],
            check=True,
            capture_output=True,
            text=True,
        )
        return remote, first, second

    def test_help_exposes_the_supported_interface(self) -> None:
        result = self.run_manage("--help")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("restore", result.stdout)
        self.assertIn("check", result.stdout)
        self.assertIn("snapshot", result.stdout)
        self.assertIn("update", result.stdout)

    def test_check_accepts_matching_declared_state_in_a_temporary_home(self) -> None:
        self.write_minimal_module()
        target = self.home / ".config" / "omarchy" / "shell.json"
        target.parent.mkdir(parents=True)
        shutil.copy2(self.module / "config" / "omarchy" / "shell.json", target)
        target.chmod(0o600)

        result = self.run_manage(
            "check", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("check: ok", result.stdout)

    def test_check_detects_declared_file_content_and_mode_drift(self) -> None:
        self.write_minimal_module()
        target = self.home / ".config" / "omarchy" / "shell.json"
        target.parent.mkdir(parents=True)
        target.write_text('{"bar": {"drift": true}}\n')
        target.chmod(0o644)

        result = self.run_manage(
            "check", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("declared file drift", result.stderr)
        self.assertIn("mode drift", result.stderr)

    def test_restore_is_idempotent_for_declared_files(self) -> None:
        self.write_minimal_module()
        target = self.home / ".config" / "omarchy" / "shell.json"

        first = self.run_manage(
            "restore", "--home", str(self.home), "--no-system", "--no-secrets"
        )
        first_mtime = target.stat().st_mtime_ns
        second = self.run_manage(
            "restore", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(target.read_text(), '{"bar": {}}\n')
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(target.stat().st_mtime_ns, first_mtime)
        self.assertIn("restore: unchanged", second.stdout)

    def test_missing_amp_marks_both_saved_readings_stale(self) -> None:
        usage = self.home / "omarchy/agents/usage"
        usage.mkdir(parents=True)
        records = [usage / name for name in ("amp.json", "amp-claude.json")]
        for record in records:
            record.write_text('{"limitsFetchedAt": 123}')
        result = subprocess.run(
            [sys.executable, MANAGE.parent / "local/bin/amp-usage"],
            env={"PATH": str(self.root), "XDG_STATE_HOME": str(self.home)},
            check=False,
            capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        for record in records:
            reading = json.loads(record.read_text())
            self.assertTrue(reading.get("limitsStale"))
            self.assertEqual(reading["limitsFetchedAt"], 123)

    def test_generated_panel_restore_and_drift(self) -> None:
        self.write_minimal_module()
        env = self.locked_install_environment()
        env["OMARCHY_PATH"] = str(self.root / "omarchy")
        stock = Path(env["OMARCHY_PATH"]) / "shell/plugins"
        patches = self.module / "patches"
        icons = patches / "tailscale-icons"
        icons.mkdir(parents=True)
        (icons / "fallback.png").write_bytes(b"icon")
        ids = ["edmundmiller.agents", "edmundmiller.tailscale"]
        self.write_json(
            "config/omarchy/shell.json",
            {"bar": {"layout": {"right": [{"id": name} for name in ids]}}},
        )
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["inventory"]["generated"] = [".config/omarchy/plugins/*"]
        self.write_json("manifest.json", manifest)
        for source, patch in (
            ("agents", "agents-remaining"),
            ("panels/tailscale", "tailscale-services"),
        ):
            plugin = stock / source
            plugin.mkdir(parents=True)
            (plugin / "manifest.json").write_text(
                json.dumps({"id": f"omarchy.{plugin.name}"})
            )
            (plugin / "Panel.qml").write_text("stock\n")
            (patches / f"{patch}.patch").write_text(
                "--- a/Panel.qml\n+++ b/Panel.qml\n@@ -1 +1 @@\n-stock\n+patched\n"
            )
        args = ("--home", str(self.home), "--no-secrets")
        plugins = self.home / ".config/omarchy/plugins"
        for _ in range(2):
            result = self.run_manage("restore", *args, "--no-system", env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for name in ids:
                self.assertTrue((plugins / name / "Panel.qml").is_file())
                self.assertEqual(
                    (plugins / name / "Panel.qml").read_text(), "patched\n"
                )
        disabled = self.run_manage("check", *args, env=env)
        for name in ids:
            self.assertIn(f"plugin is not enabled: {name}", disabled.stderr)
        (plugins / ids[0] / "Panel.qml").write_text("edited\n")
        (plugins / ids[1] / "icons/fallback.png").unlink()
        drift = self.run_manage("check", *args, "--no-system", env=env)
        self.assertNotEqual(drift.returncode, 0)
        for name in ids:
            self.assertIn(f"generated panel drift: {name}", drift.stderr)
        self.assertEqual((plugins / ids[0] / "Panel.qml").read_text(), "edited\n")

    def test_restore_preserves_launcher_safeguards(self) -> None:
        self.write_minimal_module()
        declared = json.loads((MANAGE.parent / "manifest.json").read_text())
        manifest = json.loads((self.module / "manifest.json").read_text())
        shell_target = ".config/omarchy/shell.json"
        desktop_target = ".local/share/applications/omarchy-agent-amp.desktop"
        epic_desktop_target = ".local/share/applications/epic-games-launcher.desktop"
        epic_autostart_target = ".config/autostart/epic-games-launcher.desktop"
        plugin_prefixes = (
            ".config/omarchy/plugins/edmundmiller.menu/",
            ".config/omarchy/plugins/edmundmiller.dock/",
            ".config/omarchy/plugins/edmundmiller.tinytype/",
        )
        manifest["files"] = [
            entry
            for entry in declared["files"]
            if entry["target"]
            in (
                shell_target,
                ".config/systemd/user/tinytype.service",
                ".config/systemd/user/hypr-computer.service",
                ".config/systemd/user/hypr-computer.socket",
                desktop_target,
                epic_desktop_target,
                epic_autostart_target,
            )
            or entry["target"].startswith(plugin_prefixes)
        ]
        manifest["services"] = [
            entry for entry in declared["services"] if entry["setup"] == "hypr-computer"
        ]
        self.assertTrue(manifest["services"])
        (self.module / "setup-hypr-computer").write_text('touch "$2/adapter-ran"\n')
        env = dict(os.environ, OMARCHY_PATH=str(self.root / "no-shell"))
        for entry in manifest["files"]:
            source = self.module / entry["source"]
            source.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(MANAGE.parent / entry["source"], source)
        self.write_json("manifest.json", manifest)
        arguments = ("--home", str(self.home), "--no-system", "--no-secrets")
        for _ in range(2):
            result = self.run_manage("restore", *arguments, env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("restore: unchanged", result.stdout)

        config = json.loads((self.home / shell_target).read_text())
        self.assertFalse((self.home / "adapter-ran").exists())
        self.assertTrue(
            {"omarchy.agents", "omarchy.tailscale"}.issubset(
                entry["id"] for entry in config["bar"]["layout"]["right"]
            )
        )
        self.assertIn(
            "edmundmiller.menu",
            {entry["id"] for entry in config["bar"]["layout"]["left"]},
        )
        self.assertIn(
            "edmundmiller.tinytype",
            {entry["id"] for entry in config["bar"]["layout"]["right"]},
        )
        self.assertTrue((self.home / ".config/systemd/user/tinytype.service").is_file())
        self.assertFalse((self.home / ".local/share/tinytype").exists())
        for unit in ("hypr-computer.service", "hypr-computer.socket"):
            self.assertTrue((self.home / ".config/systemd/user" / unit).is_file())
        self.assertFalse((self.home / ".local/lib/hypr-computer").exists())
        self.assertFalse((self.home / ".config/amp/settings.json").exists())
        self.assertIn("edmundmiller.dock", {p["id"] for p in config["plugins"]})
        self.assertTrue(
            {"omarchy.menu", "omarchy.dock"}.issubset(config["disabledPlugins"])
        )
        for prefix in plugin_prefixes:
            # Every cloned file must survive a fresh-home restore, not just its manifest.
            source_dir = MANAGE.parent / prefix.removeprefix(".")
            for source in source_dir.iterdir():
                target = self.home / prefix / source.name
                self.assertEqual(target.read_bytes(), source.read_bytes())
        self.assertIn("Hidden=true", (self.home / desktop_target).read_text())
        self.assertIn("Hidden=true", (self.home / epic_autostart_target).read_text())
        self.assertIn(
            "Exec=uwsm-app -- ", (self.home / epic_desktop_target).read_text()
        )

        settings = (
            self.home / ".local/share/com.epicgames.eglv2/settings/app-settings.json"
        )
        self.assertEqual(json.loads(settings.read_text())["minimizeToTray"], False)
        previous = {"minimizeToTray": True, "language": "fr", "other": {"keep": 7}}
        settings.write_text(json.dumps(previous))
        settings.chmod(0o600)
        drift = self.run_manage("check", *arguments, env=env)
        self.assertNotEqual(drift.returncode, 0)
        self.assertIn("Epic minimize-to-tray preference drifted", drift.stderr)
        for _ in range(2):
            restored = self.run_manage("restore", *arguments, env=env)
            self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
        self.assertEqual(
            json.loads(settings.read_text()), previous | {"minimizeToTray": False}
        )
        self.assertEqual(stat.S_IMODE(settings.stat().st_mode), 0o600)
        self.assertTrue(
            any(
                json.loads(backup.read_text()) == previous
                for backup in (self.home / ".local/state/meshify-omarchy/backups").glob(
                    "*/.local/share/com.epicgames.eglv2/settings/app-settings.json"
                )
            )
        )

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_menu_excludes_removal_commands_from_both_sources(self) -> None:
        model = MANAGE.parent / "config/omarchy/plugins/edmundmiller.menu/MenuModel.js"
        result = subprocess.run(
            [
                "node",
                "-e",
                """
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const model = vm.createContext({});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), model);
const defaults = model.parseMenuJsonc(JSON.stringify({items: {
  remove: {label: 'Remove'},
  'remove.ai.amp': {action: 'omarchy-remove-ai-amp'},
  'install.ai.amp': {action: 'omarchy-install-ai-amp'},
  'personal.remove-notes': {action: 'open-notes'},
}}));
const overrides = model.parseMenuJsonc(JSON.stringify({items: {
  'remove.ai.amp': {label: 'Override must not restore removal'},
  'remove.custom': {action: 'custom-remove'},
  'install.ai.amp': {label: 'Install Amp', action: 'omarchy-install-ai-amp'},
}}));
const merged = model.mergeMenuSources(defaults, overrides);
assert.deepEqual(Array.from(merged.itemOrder),
  ['root', 'install.ai.amp', 'personal.remove-notes']);
assert.deepEqual(Object.keys(merged.items).sort(),
  ['install.ai.amp', 'personal.remove-notes', 'root']);
assert.equal(merged.items['install.ai.amp'].action, 'omarchy-install-ai-amp');
assert.equal(merged.items['install.ai.amp'].label, 'Install Amp');
""",
                str(model),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(shutil.which("ssh"), "OpenSSH is required")
    def test_restored_blip_bridge_cannot_fall_back_to_onepassword(self) -> None:
        self.write_minimal_module()
        declared = json.loads((MANAGE.parent / "manifest.json").read_text())
        manifest = json.loads((self.module / "manifest.json").read_text())
        for target in (".ssh/config", ".config/blip/bridge.conf"):
            entry = next(e for e in declared["files"] if e["target"] == target)
            source = self.module / entry["source"]
            source.parent.mkdir(parents=True)
            shutil.copy2(MANAGE.parent / entry["source"], source)
            manifest["files"].append(entry)
        self.write_json("manifest.json", manifest)
        arguments = ("--home", str(self.home), "--no-system", "--no-secrets")
        for _ in range(2):
            restored = self.run_manage("restore", *arguments)
            self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
        bridge = dict(
            line.split("=", 1)
            for line in (self.home / ".config/blip/bridge.conf")
            .read_text()
            .splitlines()
            if line and not line.startswith("#")
        )
        self.assertEqual(bridge["transport"], "openssh")
        self.assertEqual(bridge["automation"], "off")
        config = self.home / ".ssh/config"
        for target in (config, self.home / ".config/blip/bridge.conf"):
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

        # OpenSSH expands %d from passwd, even with -F and a temporary HOME.
        probe = self.root / "locked"
        config.write_text(
            config.read_text().replace("%d/.local/bin/meshify-ssh-locked", str(probe))
        )
        probe.write_text("#!/bin/sh\nexit 1\n")
        probe.chmod(0o755)

        def effective_options(host: str) -> dict[str, str]:
            result = subprocess.run(
                ["ssh", "-F", str(config), "-G", host],
                check=True,
                capture_output=True,
                text=True,
            )
            return dict(line.split(" ", 1) for line in result.stdout.splitlines())

        blip = effective_options(bridge["host"])
        self.assertEqual(blip["identityagent"], "none")
        self.assertEqual(blip["identityfile"], "~/.ssh/blip_ed25519")
        self.assertEqual(blip["identitiesonly"], "yes")
        self.assertEqual(blip["batchmode"], "yes")
        github = effective_options("github.com")
        self.assertEqual(github["user"], "git")
        self.assertTrue(github["identityagent"].endswith("/.1password/agent.sock"))
        self.assertTrue(
            effective_options("another-host")["identityagent"].endswith(
                "/.1password/agent.sock"
            )
        )
        probe.write_text("#!/bin/sh\nexit 0\n")
        self.assertEqual(effective_options("github.com")["identityagent"], "none")
        self.assertEqual(effective_options(bridge["host"]), blip)

    def test_restore_recovers_declared_steamwebhelper_mute(self) -> None:
        self.write_minimal_module()
        target_path = ".local/state/omarchy/toggles/crash-ignore/steamwebhelper"
        declared = json.loads((MANAGE.parent / "manifest.json").read_text())
        entries = [
            entry for entry in declared["files"] if entry["target"] == target_path
        ]
        self.assertEqual(len(entries), 1, "Steam crash mute must be declared")
        entry = entries[0]
        source = self.module / entry["source"]
        source.parent.mkdir(parents=True)
        shutil.copy2(MANAGE.parent / entry["source"], source)
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["files"].append(entry)
        self.write_json("manifest.json", manifest)
        target = self.home / target_path
        unrelated = target.with_name("another-program")
        unrelated.parent.mkdir(parents=True)
        unrelated.touch()
        arguments = ("--home", str(self.home), "--no-system", "--no-secrets")

        for _ in range(2):
            restored = self.run_manage("restore", *arguments)
            self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_bytes(), b"")
            self.assertTrue(unrelated.is_file())
            if _ == 0:
                first_mtime = target.stat().st_mtime_ns
            else:
                self.assertEqual(target.stat().st_mtime_ns, first_mtime)

        target.unlink()
        checked = self.run_manage("check", *arguments)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn(f"missing declared file: {target_path}", checked.stderr)
        restored = self.run_manage("restore", *arguments)
        self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
        self.assertTrue(target.is_file())

    def test_restore_pins_plugins_and_check_detects_revision_drift(self) -> None:
        self.write_minimal_module()
        remote, locked_revision, newer_revision = self.create_plugin_remote()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["inventory"]["generated"] = [".config/omarchy/plugins/*"]
        self.write_json("manifest.json", manifest)
        self.write_json(
            "plugins.lock.json",
            {
                "schemaVersion": 1,
                "plugins": [
                    {
                        "id": "example.plugin",
                        "url": remote.as_uri(),
                        "revision": locked_revision,
                        "enabled": True,
                        "setup": "none",
                    }
                ],
            },
        )

        restored = self.run_manage(
            "restore", "--home", str(self.home), "--no-system", "--no-secrets"
        )
        checkout = self.home / ".config" / "omarchy" / "plugins" / "example.plugin"

        self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
        self.assertEqual(self.git(checkout, "rev-parse", "HEAD"), locked_revision)

        self.git(checkout, "checkout", "--detach", newer_revision)
        checked = self.run_manage(
            "check", "--home", str(self.home), "--no-system", "--no-secrets"
        )
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("plugin revision drift: example.plugin", checked.stderr)

    def test_failed_plugin_preparation_preserves_live_lock_configuration(self) -> None:
        self.write_minimal_module()
        remote, revision, _ = self.create_plugin_remote()
        live_config = self.home / ".config/omarchy/shell.json"
        live_config.parent.mkdir(parents=True)
        previous = '{"plugins":[{"id":"edmundmiller.lock"}]}\n'
        live_config.write_text(previous)
        self.write_json(
            "config/omarchy/shell.json",
            {"disabledPlugins": ["omarchy.lock", "edmundmiller.lock"]},
        )
        env = self.locked_install_environment()
        # Reject an otherwise valid local checkout without contacting the host.
        validator = self.root / "bin/omarchy"
        validator.write_text(
            '#!/usr/bin/env bash\necho "fixture validation failed" >&2\nexit 42\n'
        )
        for url, diagnostic in (
            ((self.root / "missing.git").as_uri(), str(self.root / "missing.git")),
            (remote.as_uri(), "fixture validation failed"),
        ):
            with self.subTest(url=url):
                self.write_json(
                    "plugins.lock.json",
                    {
                        "schemaVersion": 1,
                        "plugins": [
                            {
                                "id": "example.plugin",
                                "url": url,
                                "revision": revision,
                                "enabled": True,
                                "setup": "none",
                            }
                        ],
                    },
                )
                restored = self.run_manage("restore", "--no-secrets", env=env)
                self.assertNotEqual(restored.returncode, 0)
                self.assertIn(diagnostic, restored.stderr)
                self.assertEqual(live_config.read_text(), previous)

    def test_snapshot_refuses_unknown_paths_and_copies_only_allowlisted_state(
        self,
    ) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["privateState"] = [
            {
                "id": "private-fixture",
                "target": ".config/omarchy/private.json",
                "mode": "0600",
                "onePasswordRef": "op://Private/fixture/value",
                "format": "json",
            }
        ]
        self.write_json("manifest.json", manifest)
        target = self.home / ".config" / "omarchy" / "shell.json"
        target.parent.mkdir(parents=True)
        target.write_text('{"bar": {"changed": true}}\n')
        target.chmod(0o600)
        private = target.parent / "private.json"
        private.write_text('{"token": "DO-NOT-COPY"}\n')
        private.chmod(0o600)
        unknown = target.parent / "unknown.txt"
        unknown.write_text("unclassified\n")

        refused = self.run_manage(
            "snapshot", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("unclassified active path", refused.stderr)
        self.assertEqual(
            (self.module / "config" / "omarchy" / "shell.json").read_text(),
            '{"bar": {}}\n',
        )
        self.assertNotIn("DO-NOT-COPY", refused.stdout + refused.stderr)

        unknown.unlink()
        captured = self.run_manage(
            "snapshot", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertEqual(captured.returncode, 0, captured.stdout + captured.stderr)
        self.assertEqual(
            (self.module / "config" / "omarchy" / "shell.json").read_text(),
            '{"bar": {"changed": true}}\n',
        )
        self.assertNotIn("DO-NOT-COPY", captured.stdout + captured.stderr)

    def test_restore_preserves_existing_private_state_when_onepassword_is_unavailable(
        self,
    ) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["privateState"] = [
            {
                "id": "private-fixture",
                "target": ".config/omarchy/private.json",
                "mode": "0600",
                "onePasswordRef": "op://Private/fixture/value",
                "format": "json",
            }
        ]
        self.write_json("manifest.json", manifest)
        private = self.home / ".config" / "omarchy" / "private.json"
        private.parent.mkdir(parents=True)
        private.write_text('{"token": "PRESERVE-CANARY"}\n')
        private.chmod(0o600)
        stale_temp = private.parent / ".meshify-private.stale"
        stale_temp.write_text("STALE-SECRET-CANARY")
        stale_temp.chmod(0o600)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        op = fake_bin / "op"
        op.write_text("#!/usr/bin/env bash\nsleep 10\nexit 1\n")
        op.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = f"{fake_bin}:{env['PATH']}"
        env["MESHIFY_OMARCHY_OP_TIMEOUT"] = "0.1s"

        result = self.run_manage(
            "restore", "--home", str(self.home), "--no-system", env=env
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(private.read_text(), '{"token": "PRESERVE-CANARY"}\n')
        self.assertFalse(stale_temp.exists())
        self.assertIn("preserved existing private state", result.stderr)
        self.assertIn("check: ok (1 warning(s))", result.stdout)
        self.assertNotIn("PRESERVE-CANARY", result.stdout + result.stderr)

    def test_if_missing_private_state_never_overwrites_live_application_state(
        self,
    ) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["privateState"] = [
            {
                "id": "mutable-fixture",
                "target": ".config/application/state.json",
                "mode": "0600",
                "onePasswordRef": "op://Private/fixture/state",
                "format": "json",
                "restore": "if-missing",
            }
        ]
        self.write_json("manifest.json", manifest)
        state = self.home / ".config" / "application" / "state.json"
        state.parent.mkdir(parents=True)
        state.write_text('{"value": "LIVE-CANARY"}\n')
        state.chmod(0o644)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        op = fake_bin / "op"
        op.write_text(
            "#!/usr/bin/env bash\nprintf '%s' '{\"value\":\"REPLACEMENT-CANARY\"}'\n"
        )
        op.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = f"{fake_bin}:{env['PATH']}"

        result = self.run_manage(
            "restore", "--home", str(self.home), "--no-system", env=env
        )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(state.read_text(), '{"value": "LIVE-CANARY"}\n')
        self.assertEqual(stat.S_IMODE(state.stat().st_mode), 0o600)
        self.assertNotIn("LIVE-CANARY", result.stdout + result.stderr)
        self.assertNotIn("REPLACEMENT-CANARY", result.stdout + result.stderr)

    def test_restore_bootstraps_omamail_files_and_keyring_without_exposure(
        self,
    ) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["privateState"] = [
            {
                "id": "omamail-accounts",
                "target": ".config/omamail/accounts.json",
                "mode": "0600",
                "onePasswordRef": "op://Private/fixture/omamail-accounts",
                "format": "json",
                "restore": "if-missing",
            },
            {
                "id": "omamail-credentials",
                "target": ".config/omamail/credentials.json",
                "mode": "0600",
                "onePasswordRef": "op://Private/fixture/omamail-credentials",
                "format": "json",
                "restore": "if-missing",
            },
        ]
        manifest["keyringSecrets"] = [
            {
                "id": "omamail-gmail-refresh-token",
                "onePasswordRef": "op://Private/fixture/gmail-token",
                "adapter": "omamail-gmail-refresh-token",
                "configTarget": ".config/omamail/accounts.json",
                "credentialsTarget": ".config/omamail/credentials.json",
            },
            {
                "id": "omamail-fastmail-password",
                "onePasswordRef": "op://Private/fixture/fastmail-password",
                "adapter": "omamail-fastmail-password",
                "configTarget": ".config/omamail/accounts.json",
            },
        ]
        self.write_json("manifest.json", manifest)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        op = fake_bin / "op"
        op.write_text(
            "#!/usr/bin/env bash\n"
            'case "${!#}" in\n'
            '  */omamail-accounts) printf \'%s\' \'{"version":1,"activeId":"imap:fast@example.invalid","accounts":[{"id":"imap:fast@example.invalid","email":"fast@example.invalid","provider":"imap","imap":{"imapHost":"imap.fastmail.com"}},{"id":"gmail@example.invalid","email":"gmail@example.invalid","provider":"gmail"}]}\' ;;\n'
            '  */omamail-credentials) printf \'%s\' \'{"installed":{"client_id":"CLIENT-CANARY"}}\' ;;\n'
            "  */gmail-token) printf '%s' 'GMAIL-TOKEN-CANARY' ;;\n"
            "  */fastmail-password) printf '%s' 'FASTMAIL-PASSWORD-CANARY' ;;\n"
            "  *) exit 1 ;;\n"
            "esac\n"
        )
        op.chmod(0o755)
        secret_tool = fake_bin / "secret-tool"
        secret_tool.write_text(
            "#!/usr/bin/env bash\n"
            "if [[ $1 == lookup ]]; then cat >/dev/null; exit 0; fi\n"
            'printf \'%s\\n\' "$*" >>"$SECRET_ARGV_CAPTURE"\n'
            'cat >>"$SECRET_STDIN_CAPTURE"\n'
            "printf '\\n' >>\"$SECRET_STDIN_CAPTURE\"\n"
        )
        secret_tool.chmod(0o755)
        env = os.environ.copy()
        env.update(
            {
                "HOME": str(self.home),
                "PATH": f"{fake_bin}:{env['PATH']}",
                "SECRET_ARGV_CAPTURE": str(self.root / "secret.argv"),
                "SECRET_STDIN_CAPTURE": str(self.root / "secret.stdin"),
            }
        )

        result = self.run_manage("restore", "--no-system", env=env)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        combined = result.stdout + result.stderr
        argv = Path(env["SECRET_ARGV_CAPTURE"]).read_text()
        secret_input = Path(env["SECRET_STDIN_CAPTURE"]).read_text()
        for secret in ("GMAIL-TOKEN-CANARY", "FASTMAIL-PASSWORD-CANARY"):
            self.assertNotIn(secret, combined)
            self.assertNotIn(secret, argv)
            self.assertIn(secret, secret_input)
        self.assertIn("kind refresh-token", argv)
        self.assertIn("kind imap-password", argv)
        self.assertEqual(
            stat.S_IMODE(
                (self.home / ".config" / "omamail" / "accounts.json").stat().st_mode
            ),
            0o600,
        )

    def test_restore_streams_keyring_secrets_without_printing_or_argv_exposure(
        self,
    ) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["privateState"] = [
            {
                "id": "hass-config",
                "target": ".config/omarchy/hass/config.json",
                "mode": "0600",
                "onePasswordRef": "op://Private/meshify/hass-config",
                "format": "json",
            }
        ]
        manifest["keyringSecrets"] = [
            {
                "id": "hass-token",
                "onePasswordRef": "op://Private/meshify/hass-token",
                "adapter": "hass-token",
                "configTarget": ".config/omarchy/hass/config.json",
            }
        ]
        self.write_json("manifest.json", manifest)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        op = fake_bin / "op"
        op.write_text(
            "#!/usr/bin/env bash\n"
            'case "${!#}" in\n'
            "  */hass-config) printf '%s' '{\"baseUrl\":\"https://ha.invalid\"}' ;;\n"
            "  */hass-token) printf '%s' 'KEYRING-SECRET-CANARY' ;;\n"
            "  *) exit 1 ;;\n"
            "esac\n"
        )
        op.chmod(0o755)
        secret_tool = fake_bin / "secret-tool"
        secret_tool.write_text(
            "#!/usr/bin/env bash\n"
            "[[ $1 == lookup ]] && exit 0\n"
            'printf \'%s\\n\' "$*" >"$SECRET_ARGV_CAPTURE"\n'
            'cat >"$SECRET_STDIN_CAPTURE"\n'
        )
        secret_tool.chmod(0o755)
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        env["PATH"] = f"{fake_bin}:{env['PATH']}"
        env["SECRET_ARGV_CAPTURE"] = str(self.root / "secret.argv")
        env["SECRET_STDIN_CAPTURE"] = str(self.root / "secret.stdin")

        result = self.run_manage("restore", "--no-system", env=env)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        combined = result.stdout + result.stderr
        self.assertNotIn("KEYRING-SECRET-CANARY", combined)
        self.assertNotIn(
            "KEYRING-SECRET-CANARY", Path(env["SECRET_ARGV_CAPTURE"]).read_text()
        )
        self.assertEqual(
            Path(env["SECRET_STDIN_CAPTURE"]).read_text(), "KEYRING-SECRET-CANARY"
        )

    def test_check_detects_system_dependency_service_and_version_failures(self) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["packages"] = [
            {"name": "missing-package", "manager": "repo", "command": "missing-cmd"}
        ]
        manifest["services"] = [
            {"name": "fixture.service", "setup": "omapods"},
            {"name": "generic.service", "setup": "none"},
        ]
        self.write_json("manifest.json", manifest)
        target = self.home / ".config" / "omarchy" / "shell.json"
        target.parent.mkdir(parents=True)
        shutil.copy2(self.module / "config" / "omarchy" / "shell.json", target)
        target.chmod(0o600)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        scripts = {
            "omarchy": "#!/usr/bin/env bash\n[[ $1 == version ]] && { echo 9.9.9; exit 0; }\nexit 1\n",
            "pacman": "#!/usr/bin/env bash\nexit 1\n",
            "systemctl": "#!/usr/bin/env bash\nexit 3\n",
            "hyprctl": "#!/usr/bin/env bash\nexit 0\n",
            "omarchy-shell": "#!/usr/bin/env bash\nexit 0\n",
        }
        for name, body in scripts.items():
            path = fake_bin / name
            path.write_text(body)
            path.chmod(0o755)
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        env["PATH"] = f"{fake_bin}:{env['PATH']}"

        result = self.run_manage("check", "--no-secrets", env=env)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incompatible Omarchy version", result.stderr)
        self.assertIn("missing package: missing-package", result.stderr)
        self.assertIn("missing command: missing-cmd", result.stderr)
        self.assertIn("inactive user service: fixture.service", result.stderr)

    def test_restore_installs_packages_and_runs_setup_once_per_locked_revision(
        self,
    ) -> None:
        self.write_minimal_module()
        remote, locked_revision, _ = self.create_plugin_remote(
            "io.github.thisisgm.omapods",
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'echo setup >>"$ACTION_LOG"\n'
            'touch "$SERVICE_STATE"\n',
        )
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["packages"] = [
            {
                "name": "fixture-package",
                "manager": "repo",
                "command": "fixture-command",
            }
        ]
        manifest["services"] = [
            {"name": "fixture.service", "setup": "omapods"},
            {"name": "generic.service", "setup": "none"},
        ]
        manifest["inventory"]["generated"] = [".config/omarchy/plugins/*"]
        self.write_json("manifest.json", manifest)
        self.write_json(
            "plugins.lock.json",
            {
                "schemaVersion": 1,
                "plugins": [
                    {
                        "id": "io.github.thisisgm.omapods",
                        "url": remote.as_uri(),
                        "revision": locked_revision,
                        "enabled": True,
                        "setup": "omapods",
                    }
                ],
            },
        )
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        action_log = self.root / "actions.log"
        package_state = self.root / "package.installed"
        service_state = self.root / "service.active"
        scripts = {
            "fixture-command": "#!/usr/bin/env bash\nexit 0\n",
            "pacman": (
                "#!/usr/bin/env bash\n[[ -e $PACKAGE_STATE ]] && exit 0\nexit 1\n"
            ),
            "omarchy": (
                "#!/usr/bin/env bash\n"
                "if [[ $1 == version ]]; then echo 4.0.0-1; exit 0; fi\n"
                'if [[ $1 == pkg ]]; then echo "$*" >>"$ACTION_LOG"; touch "$PACKAGE_STATE"; exit 0; fi\n'
                "if [[ $1 == plugin && $2 == validate ]]; then exit 0; fi\n"
                'if [[ $1 == plugin && $2 == list ]]; then printf \'%s\\n\' \'[{"id":"io.github.thisisgm.omapods","enabled":true}]\'; exit 0; fi\n'
                "exit 0\n"
            ),
            "omarchy-shell": "#!/usr/bin/env bash\nexit 0\n",
            "systemctl": (
                "#!/usr/bin/env bash\n"
                "if [[ $* == '--user enable --now fixture.service' "
                "|| $* == '--user enable --now generic.service' ]]; then\n"
                '  echo "$*" >>"$ACTION_LOG"\n'
                "fi\n"
                "[[ -e $SERVICE_STATE ]] && exit 0\n"
                "exit 3\n"
            ),
            "hyprctl": "#!/usr/bin/env bash\nexit 0\n",
        }
        for name, body in scripts.items():
            path = fake_bin / name
            path.write_text(body)
            path.chmod(0o755)
        env = os.environ.copy()
        env.update(
            {
                "HOME": str(self.home),
                "PATH": f"{fake_bin}:{env['PATH']}",
                "ACTION_LOG": str(action_log),
                "PACKAGE_STATE": str(package_state),
                "SERVICE_STATE": str(service_state),
            }
        )

        first = self.run_manage("restore", "--no-secrets", env=env)
        second = self.run_manage("restore", "--no-secrets", env=env)

        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        actions = action_log.read_text().splitlines()
        self.assertEqual(actions.count("pkg add fixture-package"), 1)
        self.assertEqual(actions.count("setup"), 1)
        self.assertEqual(actions.count("--user enable --now fixture.service"), 2)
        self.assertEqual(actions.count("--user enable --now generic.service"), 2)

    def test_infomarchy_preferences_preserve_history_and_detect_drift(self) -> None:
        self.write_minimal_module()
        remote, _, _ = self.create_plugin_remote("nixfred.infomarchy")
        work = self.root / "plugin-work"
        (work / "InfoModel.qml").write_text("original\n")
        (self.module / "patches").mkdir()
        (self.module / "patches/infomarchy-amp.patch").write_text(
            "--- a/InfoModel.qml\n+++ b/InfoModel.qml\n@@ -1 +1 @@\n-original\n+patched\n"
        )
        # Fixture for the upstream stdin-patch interface, not a full state restore.
        (work / "dashboard-state.ts").write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            'path = Path(os.environ["XDG_STATE_HOME"]) / "infomarchy/dashboard.json"\n'
            "state = json.loads(path.read_text()) if path.exists() else {}\n"
            "state.update(json.loads(sys.stdin.readline()))\n"
            "path.parent.mkdir(parents=True, exist_ok=True)\n"
            "path.write_text(json.dumps(state))\n"
        )
        self.git(work, "add", ".")
        self.git(work, "commit", "-m", "settings helper")
        self.git(work, "push", str(remote), "HEAD:main")
        revision = self.git(work, "rev-parse", "HEAD")
        preferences = {"privacyMode": True, "webEnabled": False, "sections": {"needs": False}}
        self.write_json("config/infomarchy/preferences.json", preferences)
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["files"].append(
            {
                "source": "config/infomarchy/preferences.json",
                "target": ".config/infomarchy/preferences.json",
                "mode": "0600",
                "sourceMode": "0644",
                "format": "json",
            }
        )
        manifest["inventory"]["generated"] = [".config/omarchy/plugins/*"]
        self.write_json("manifest.json", manifest)
        self.write_json(
            "plugins.lock.json",
            {
                "schemaVersion": 1,
                "plugins": [
                    {
                        "id": "nixfred.infomarchy",
                        "url": remote.as_uri(),
                        "revision": revision,
                        "enabled": True,
                        "setup": "infomarchy",
                    }
                ],
            },
        )
        env = self.locked_install_environment()
        env["XDG_STATE_HOME"] = str(self.root / "unrelated-state")
        fake_bin = self.root / "bin"
        for name, body in {
            "bun": 'exec python3 "$@"',
            "systemctl": "exit 0",
            "omarchy": (
                "if [[ $1 == version ]]; then echo 4.0.0-1; fi\n"
                "if [[ $1 == plugin && $2 == list ]]; then\n"
                '  echo \'[{"id":"nixfred.infomarchy","enabled":true}]\'\n'
                "fi"
            ),
        }.items():
            path = fake_bin / name
            path.write_text(f"#!/usr/bin/env bash\n{body}\n")
            path.chmod(0o755)
        state_path = Path(env["XDG_STATE_HOME"]) / "infomarchy/dashboard.json"
        state_path.parent.mkdir(parents=True)
        history = {"pinnedPrompts": {"private-session:123": True}}
        state_path.write_text(json.dumps({**history, "webEnabled": True}))

        live_config = self.home / ".config/omarchy/shell.json"
        live_config.parent.mkdir(parents=True)
        previous = '{"plugins":[{"id":"omarchy.background"}]}\n'
        live_config.write_text(previous)
        bun = fake_bin / "bun"
        bun.write_text(
            '#!/usr/bin/env bash\necho "fixture preference patch failed" >&2\nexit 31\n'
        )
        failed = self.run_manage("restore", "--no-secrets", env=env)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("fixture preference patch failed", failed.stderr)
        self.assertEqual(live_config.read_text(), previous)
        bun.write_text('#!/usr/bin/env bash\nexec python3 "$@"\n')

        for _ in range(2):
            restored = self.run_manage("restore", "--no-secrets", env=env)
            self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)
            self.assertEqual(json.loads(state_path.read_text()), history | preferences)
        self.assertFalse((self.home / ".local/state/infomarchy").exists())

        model = self.home / ".config/omarchy/plugins/nixfred.infomarchy/InfoModel.qml"
        self.assertEqual(model.read_text(), "patched\n")
        model.write_text("local edit\n")
        refused = self.run_manage("restore", "--no-secrets", env=env)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(model.read_text(), "local edit\n")
        model.write_text("patched\n")

        drift = {"privacyMode": False, "webEnabled": True, "sections": {"needs": True}}
        for key, value in drift.items():
            with self.subTest(preference=key):
                state_path.write_text(json.dumps(history | preferences | {key: value}))
                checked = self.run_manage("check", "--no-secrets", env=env)
                self.assertNotEqual(checked.returncode, 0)
                self.assertIn("Infomarchy dashboard preferences", checked.stderr)
        repaired = self.run_manage("restore", "--no-secrets", env=env)
        self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
        self.assertEqual(json.loads(state_path.read_text()), history | preferences)

        # --home recovery must not patch the caller's session state directory.
        alternate_home = self.root / "recovery-home"
        alternate_state = alternate_home / ".local/state/infomarchy/dashboard.json"
        alternate_state.parent.mkdir(parents=True)
        alternate_state.write_text(json.dumps({**history, "webEnabled": True}))
        session_state = state_path.read_bytes()
        alternate = self.run_manage(
            "restore", "--home", str(alternate_home), "--no-secrets", env=env
        )
        self.assertEqual(alternate.returncode, 0, alternate.stdout + alternate.stderr)
        self.assertEqual(json.loads(alternate_state.read_text()), history | preferences)
        self.assertEqual(state_path.read_bytes(), session_state)

    def test_restore_retires_services_without_reenabling_them(self) -> None:
        self.write_minimal_module()
        manifest = json.loads((self.module / "manifest.json").read_text())
        desktop = json.loads((MANAGE.parent / "manifest.json").read_text())
        models = {"bouncer-model.service", "nemotron-decision.service"}
        manifest["services"] = [
            *(unit for unit in desktop["services"] if unit["name"] in models),
            {"name": "voxtype.service", "setup": "none", "enabled": False},
            {"name": "librepods.service", "setup": "none", "enabled": False},
            {"name": "absent.service", "setup": "none", "enabled": False},
            {"name": "hex.service", "setup": "none"},
        ]
        self.write_json("manifest.json", manifest)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        service_state = self.root / "services"
        service_state.mkdir()
        # A running retired service and a stopped-but-still-enabled one both
        # need retirement. The replacement starts absent and must be enabled.
        (service_state / "voxtype.service.active").touch()
        (service_state / "voxtype.service.enabled").touch()
        (service_state / "librepods.service.enabled").touch()
        for model in models:
            (service_state / f"{model}.enabled").touch()
            (service_state / f"{model}.active").touch()
        scripts = {
            "omarchy": (
                "#!/usr/bin/env bash\n"
                "if [[ $1 == version ]]; then echo 4.0.0-1; exit 0; fi\n"
                "if [[ $1 == plugin && $2 == list ]]; then echo '[]'; exit 0; fi\n"
                "exit 0\n"
            ),
            "omarchy-shell": "#!/usr/bin/env bash\nexit 0\n",
            "hyprctl": "#!/usr/bin/env bash\nexit 0\n",
            "systemctl": (
                "#!/usr/bin/env bash\n"
                'service="${@: -1}"\n'
                'case "$2" in\n'
                "cat) [[ $service != absent.service ]] ;;\n"
                'stop) rm -f "$SERVICE_STATE/$service.active" ;;\n'
                'disable) rm -f "$SERVICE_STATE/$service.enabled" ;;\n'
                'enable) touch "$SERVICE_STATE/$service.active" "$SERVICE_STATE/$service.enabled" ;;\n'
                'is-active) test -f "$SERVICE_STATE/$service.active" ;;\n'
                'is-enabled) test -f "$SERVICE_STATE/$service.enabled" ;;\n'
                "*) exit 0 ;;\n"
                "esac\n"
            ),
        }
        for name, body in scripts.items():
            path = fake_bin / name
            path.write_text(body)
            path.chmod(0o755)
        env = os.environ.copy()
        env.update(
            {
                "HOME": str(self.home),
                "PATH": f"{fake_bin}:{env['PATH']}",
                "SERVICE_STATE": str(service_state),
            }
        )

        unchanged = sorted(path.name for path in service_state.iterdir())
        offline = self.run_manage("restore", "--no-system", "--no-secrets", env=env)
        self.assertEqual(offline.returncode, 0, offline.stdout + offline.stderr)
        self.assertEqual(
            sorted(path.name for path in service_state.iterdir()), unchanged
        )

        drift = self.run_manage("check", "--no-secrets", env=env)
        self.assertIn(
            "retired user service is active or enabled: voxtype.service", drift.stderr
        )
        self.assertIn(
            "retired user service is active or enabled: librepods.service", drift.stderr
        )
        for _ in range(2):
            result = self.run_manage("restore", "--no-secrets", env=env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            sorted(path.name for path in service_state.iterdir()),
            ["hex.service.active", "hex.service.enabled"],
        )

        # An active-but-disabled retired service must fail check as well.
        (service_state / "voxtype.service.active").touch()
        drift = self.run_manage("check", "--no-secrets", env=env)
        self.assertNotEqual(drift.returncode, 0)
        self.assertIn(
            "retired user service is active or enabled: voxtype.service", drift.stderr
        )

    def test_update_intentionally_advances_the_lock_and_checkout(self) -> None:
        self.write_minimal_module()
        remote, locked_revision, newer_revision = self.create_plugin_remote()
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["inventory"]["generated"] = [".config/omarchy/plugins/*"]
        self.write_json("manifest.json", manifest)
        self.write_json(
            "plugins.lock.json",
            {
                "schemaVersion": 1,
                "plugins": [
                    {
                        "id": "example.plugin",
                        "url": remote.as_uri(),
                        "revision": locked_revision,
                        "enabled": True,
                        "setup": "none",
                    }
                ],
            },
        )
        restored = self.run_manage(
            "restore", "--home", str(self.home), "--no-system", "--no-secrets"
        )
        self.assertEqual(restored.returncode, 0, restored.stdout + restored.stderr)

        shell = self.home / ".config/omarchy/shell.json"
        shell.write_text('{"local":true}\n')
        before = self.run_manage("outdated", "--home", str(self.home))
        self.assertEqual(before.returncode, 0, before.stderr)
        self.assertIn(f"example.plugin: {locked_revision[:12]} -> {newer_revision[:12]}", before.stdout)

        updated = self.run_manage(
            "update",
            "--home",
            str(self.home),
            "--no-system",
            "--no-secrets",
            "--yes",
        )
        lock = json.loads((self.module / "plugins.lock.json").read_text())
        checkout = self.home / ".config" / "omarchy" / "plugins" / "example.plugin"

        self.assertEqual(updated.returncode, 0, updated.stdout + updated.stderr)
        self.assertEqual(lock["plugins"][0]["revision"], newer_revision)
        self.assertEqual(self.git(checkout, "rev-parse", "HEAD"), newer_revision)
        self.assertIn("update: advanced example.plugin", updated.stdout)
        self.assertEqual(shell.read_text(), '{"local":true}\n')
        after = self.run_manage("outdated", "--home", str(self.home))
        self.assertEqual(after.returncode, 0, after.stderr)
        self.assertIn("0 changed upstream, 0 unreachable", after.stdout)

        remote.rename(self.root / "offline.git")
        offline = self.run_manage("outdated", "--home", str(self.home))
        self.assertNotEqual(offline.returncode, 0)
        self.assertIn("1 unreachable", offline.stdout)

    def test_check_rejects_duplicate_plugin_ids_and_unsafe_paths(self) -> None:
        self.write_minimal_module()
        lock_entry = {
            "id": "example.plugin",
            "url": "https://example.invalid/plugin.git",
            "revision": "a" * 40,
            "enabled": True,
            "setup": "none",
        }
        self.write_json(
            "plugins.lock.json",
            {"schemaVersion": 1, "plugins": [lock_entry, lock_entry]},
        )

        duplicate = self.run_manage(
            "check", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertNotEqual(duplicate.returncode, 0)
        self.assertIn("plugin lock schema validation failed", duplicate.stderr)

        self.write_json("plugins.lock.json", {"schemaVersion": 1, "plugins": []})
        manifest = json.loads((self.module / "manifest.json").read_text())
        manifest["files"][0]["target"] = "../outside"
        self.write_json("manifest.json", manifest)
        unsafe = self.run_manage(
            "check", "--home", str(self.home), "--no-system", "--no-secrets"
        )

        self.assertNotEqual(unsafe.returncode, 0)
        self.assertIn("unsafe declared file path", unsafe.stderr)

        for target in (".ssh/id_ed25519", ".ssh/config.bak"):
            with self.subTest(target=target):
                manifest["files"][0]["target"] = target
                self.write_json("manifest.json", manifest)
                rejected = self.run_manage(
                    "check", "--home", str(self.home), "--no-system", "--no-secrets"
                )
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn("target must be under", rejected.stderr)


if __name__ == "__main__":
    unittest.main()
