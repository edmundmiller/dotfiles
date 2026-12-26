"""Differential acceptance tests: two throwaway module copies and homes per case."""

import fcntl
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

OMARCHY = Path(__file__).resolve().parents[1]
PLANNER = Path(os.environ["OMARCHY_BLOOD_PLAN"]).resolve()
TARGET = ".config/omarchy/preferences.json"
SOURCE = "config/preferences.json"
PLUGIN_ID = "example.local"
PLUGIN_URL = "https://example.invalid/plugin.git"
DESIRED = b'{"preferred": true}\n'
DRIFT = b'not json\n'


class Fixture:
    keep_engine_notice = False

    def __init__(self, root, candidate):
        self.root = root
        self.plugin_id = PLUGIN_ID
        self.home = root / "home"
        self.home.mkdir(parents=True)
        self.module = root / "module"
        self.module.mkdir()
        self.target = self.home / TARGET
        self.target.parent.mkdir(parents=True)
        self.source = self.module / SOURCE
        self.source.parent.mkdir()
        self.source.write_bytes(DESIRED)
        self.source.chmod(0o644)
        self.command = self.module / ("manage-blood" if candidate else "manage")
        shutil.copy2(OMARCHY / "manage", self.module / "manage")
        if candidate:
            shutil.copy2(OMARCHY / "manage-blood", self.command)
            (self.module / "blood-manage").mkdir()
            for adapter in (
                "file-effects.sh", "plugin-effects.sh", "fixture-transport.sh", "plugin-update-effects.sh", "load-effects.sh",
            ):
                shutil.copy2(OMARCHY / "blood-manage" / adapter, self.module / "blood-manage" / adapter)
        self.metadata(
            "manifest.json",
            {
                "schemaVersion": 1,
                "host": "meshify",
                "omarchy": {"version": "4.0.0-1"},
                "files": [
                    {
                        "source": SOURCE,
                        "target": TARGET,
                        "mode": "0600",
                        "sourceMode": "0644",
                        "format": "json",
                    }
                ],
                "packages": [],
                "services": [],
                "privateState": [],
                "keyringSecrets": [],
                "manualRecovery": [{"id": "fixture", "message": "example gate"}],
                "inventory": {
                    "roots": [".config/omarchy"],
                    "omarchyDefaults": [],
                    "generated": [".config/omarchy/plugins/*"],
                    "manual": [],
                },
            },
        )
        self.metadata("plugins.lock.json", {"schemaVersion": 1, "plugins": []})
        self.env = {
            "HOME": str(self.home),
            "TMPDIR": str(self.home),
            "PATH": os.environ["PATH"],
            "LC_ALL": "C",
            "OMARCHY_BLOOD_PLAN": str(PLANNER),
            "OMARCHY_PATH": str(self.root / "no-stock-shell"),
            "GIT_ALLOW_PROTOCOL": "",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z",
            "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
        }
        if not candidate:
            self.env["MESHIFY_OMARCHY_ENGINE"] = "bash"
        if sys.platform == "darwin" and shutil.which("flock") is None:
            # Exercise equivalent advisory-lock contention locally; Linux uses util-linux.
            tool_dir = root / "tools"
            tool_dir.mkdir()
            lock = tool_dir / "flock"
            lock.write_text(
                f"#!{sys.executable}\n"
                "import fcntl, sys\n"
                "assert len(sys.argv) == 3 and sys.argv[1] == '-n'\n"
                "try:\n"
                "    fcntl.flock(int(sys.argv[2]), fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
                "except BlockingIOError:\n"
                "    sys.exit(1)\n"
            )
            lock.chmod(0o755)
            self.env["PATH"] = f"{tool_dir}:{self.env['PATH']}"

    @property
    def state(self):
        return self.home / ".local/state/meshify-omarchy"

    def metadata(self, name, data):
        (self.module / name).write_text(json.dumps(data))

    def live(self, data, mode):
        self.target.write_bytes(data)
        self.target.chmod(mode)

    @property
    def checkout(self):
        return self.home / ".config/omarchy/plugins" / self.plugin_id

    def git(self, *args):
        return self.git_at(self.checkout, *args)

    def git_at(self, cwd, *args):
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            env=self.env,
            capture_output=True,
            check=True,
            text=True,
            timeout=10,
        ).stdout.strip()

    def lock_plugin(self, revision, url=PLUGIN_URL):
        self.metadata("plugins.lock.json", {
            "schemaVersion": 1,
            "plugins": [{
                "id": self.plugin_id, "url": url, "revision": revision,
                "enabled": True, "setup": "none",
            }],
        })

    def initialize_plugin(self):
        self.checkout.mkdir(parents=True)
        self.git("init", "-b", "fixture")
        self.git("remote", "add", "origin", PLUGIN_URL)  # Metadata only; no connection.
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.checkout / "manifest.json").write_text(json.dumps({"id": self.plugin_id}))
        (self.checkout / "Panel.qml").write_text("stock\n")
        (self.checkout / "content").write_text("locked version\n")
        self.git("add", ".")
        self.git("commit", "-m", "first")
        first = self.git("rev-parse", "HEAD")
        (self.checkout / "content").write_text("newer version\n")
        self.git("commit", "-am", "second")
        self.lock_plugin(first)
        return first, self.git("rev-parse", "HEAD")

    def enable_fixture_transport(self):
        self.env.update(
            OMARCHY_BLOOD_FIXTURE_ROOT=str(self.root.resolve()),
            GIT_ALLOW_PROTOCOL="file",
        )
        self.remotes = self.root / "remotes"
        self.remotes.mkdir()

    def publish_fixture_plugin(self, tip, *, seed_checkout=True):
        self.enable_fixture_transport()
        publisher = self.root / "publisher"
        publisher.mkdir()
        self.git_at(publisher, "init", "-b", "fixture")
        self.git_at(publisher, "config", "user.name", "Fixture")
        self.git_at(publisher, "config", "user.email", "fixture@example.invalid")
        (publisher / "manifest.json").write_text(json.dumps({"id": self.plugin_id}))
        (publisher / "content").write_text("first\n")
        self.git_at(publisher, "add", ".")
        self.git_at(publisher, "commit", "-m", "first")
        base = self.git_at(publisher, "rev-parse", "HEAD")
        if tip == "diverged":
            (publisher / "content").write_text("left\n")
            self.git_at(publisher, "commit", "-am", "left")
        old = self.git_at(publisher, "rev-parse", "HEAD")

        if seed_checkout:
            self.checkout.parent.mkdir()
            self.git_at(self.home, "clone", "--quiet", publisher.resolve().as_uri(), str(self.checkout))
        if tip == "diverged":
            self.git_at(publisher, "switch", "-c", "other", base)
        if tip != "current":
            (publisher / "content").write_text("remote tip\n")
            if tip == "invalid-manifest":
                (publisher / "manifest.json").write_text('{"id":"wrong"}')
            self.git_at(publisher, "commit", "-am", "remote tip")
        new = self.git_at(publisher, "rev-parse", "HEAD")

        remote = self.remotes / "example.git"
        self.git_at(self.remotes, "clone", "--bare", "--quiet", publisher.resolve().as_uri(), str(remote))
        url = remote.resolve().as_uri()
        if seed_checkout:
            self.git("remote", "set-url", "origin", url)
        self.lock_plugin(old, url)
        return old, new, url

    def invoke(self, command, *extra):
        result = subprocess.run(
            [self.command, command, "--no-system", "--no-secrets", *extra],
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        def normalize(text):
            return text.replace(str(self.root), "<fixture>")

        # The engine notice is selector output, covered by compare_production_selector.py.
        stderr = result.stderr if self.keep_engine_notice else result.stderr.removeprefix("manage: selected Bash engine\n")
        return result.returncode, normalize(result.stdout), normalize(stderr)


class CompareFileReconciliation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="omarchy-compare-")
        self.addCleanup(temp.cleanup)
        self.legacy = Fixture(Path(temp.name) / "legacy", False)
        self.candidate = Fixture(Path(temp.name) / "candidate", True)
        self.fixtures = (self.legacy, self.candidate)

    def compare(self, command, *extra):
        expected, actual = (fixture.invoke(command, *extra) for fixture in self.fixtures)
        self.assertEqual(actual, expected)
        return actual

    def test_check_accumulates_drift_in_legacy_order(self):
        for fixture in self.fixtures:
            fixture.live(DRIFT, 0o644)
        self.assertEqual(self.compare("check"), (
            1,
            "INFO: manual recovery gate (fixture): example gate\n",
            f"ERROR: declared file drift: {TARGET}\n"
            f"ERROR: mode drift for {TARGET}: expected 600, got 644\n"
            f"ERROR: invalid JSON in declared file: {TARGET}\n"
            "check: failed (3 error(s), 0 warning(s))\n",
        ))

    def test_restore_backs_up_contents_and_mode_and_is_idempotent(self):
        for fixture in self.fixtures:
            fixture.live(DRIFT, 0o640)
        status, out, err = self.compare("restore")
        self.assertEqual((status, err), (0, ""))
        self.assertIn(f"restore: installed {TARGET}\nrestore: changed 1 file(s)\n", out)
        mtimes = []
        for fixture in self.fixtures:
            self.assertEqual(fixture.target.read_bytes(), DESIRED)
            self.assertEqual(stat.S_IMODE(fixture.target.stat().st_mode), 0o600)
            (backup,) = (fixture.state / "backups").glob(f"*/{TARGET}")
            self.assertEqual(backup.read_bytes(), DRIFT)
            self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o640)
            mtimes.append(fixture.target.stat().st_mtime_ns)
        self.assertIn("restore: unchanged\n", self.compare("restore")[1])
        for fixture, mtime in zip(self.fixtures, mtimes, strict=True):
            self.assertEqual(fixture.target.stat().st_mtime_ns, mtime)
            self.assertEqual(len(list((fixture.state / "backups").glob(f"*/{TARGET}"))), 1)

    def test_failed_backup_does_not_install(self):
        for fixture in self.fixtures:
            fixture.live(DESIRED, 0o640)  # Mode-only drift still needs a backup.
            fixture.state.mkdir(parents=True)
            (fixture.state / "backups").touch()
        status, out, err = self.compare("restore")
        self.assertNotEqual(status, 0)
        self.assertNotIn("restore: installed", out)
        self.assertIn("mkdir:", err)
        self.assertIn("/meshify-omarchy/backups", err)
        for fixture in self.fixtures:
            self.assertEqual(fixture.target.read_bytes(), DESIRED)
            self.assertEqual(stat.S_IMODE(fixture.target.stat().st_mode), 0o640)

    def test_symlink_and_dangling_symlink_are_never_replaced_or_captured(self):
        for dangling in (False, True):
            with self.subTest(dangling=dangling):
                for fixture in self.fixtures:
                    payload = fixture.home / ("missing" if dangling else "payload")
                    if not dangling:
                        payload.write_bytes(b"leave me alone")
                    fixture.target.symlink_to(payload)
                self.assertIn(f"ERROR: missing declared file: {TARGET}", self.compare("check")[2])
                self.assertEqual(self.compare("restore"), (
                    1, "", f"manage: refusing to replace symlinked declared file: {TARGET}\n",
                ))
                self.assertEqual(self.compare("snapshot"), (
                    1, "", f"ERROR: cannot snapshot missing or non-regular declared file: {TARGET}\n",
                ))
                for fixture in self.fixtures:
                    self.assertTrue(fixture.target.is_symlink())
                    self.assertEqual(fixture.source.read_bytes(), DESIRED)
                    if not dangling:
                        self.assertEqual(fixture.target.read_bytes(), b"leave me alone")
                    fixture.target.unlink()

    def test_snapshot_refuses_unknown_paths_before_write_then_captures_at_source_mode(self):
        for fixture in self.fixtures:
            fixture.live(b'{"preferred": false}\n', 0o700)
            fixture.target.with_name("unknown\nfile").touch()
        self.assertEqual(self.compare("snapshot"), (
            1, "", "ERROR: unclassified active path: .config/omarchy/unknown\nfile\n"
            "snapshot: refused (1 unclassified or invalid path(s))\n",
        ))
        for fixture in self.fixtures:
            self.assertEqual(fixture.source.read_bytes(), DESIRED)
            fixture.target.with_name("unknown\nfile").unlink()
        self.assertEqual(self.compare("snapshot"), (
            0, f"snapshot: captured {TARGET}\nsnapshot: changed 1 file(s)\n", "",
        ))
        for fixture in self.fixtures:
            self.assertEqual(fixture.source.read_bytes(), b'{"preferred": false}\n')
            self.assertEqual(stat.S_IMODE(fixture.source.stat().st_mode), 0o644)
        self.assertEqual(self.compare("snapshot"), (0, "snapshot: unchanged\n", ""))

    def test_lock_contention_precedes_mutation(self):
        for fixture in self.fixtures:
            fixture.state.mkdir(parents=True)
            with (fixture.state / "manage.lock").open("w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(fixture.invoke("restore"), (
                    1, "", "manage: another meshify Omarchy operation is running\n",
                ))
            self.assertFalse(fixture.target.exists())

    def test_staged_shell_fallback_is_installed_after_other_declared_files(self):
        shell_target = ".config/omarchy/shell.json"
        for fixture in self.fixtures:
            metadata = json.loads((fixture.module / "manifest.json").read_text())
            metadata["files"].insert(0, {
                "source": "config/omarchy/shell.json", "target": shell_target,
                "mode": "0600", "sourceMode": "0644", "format": "json",
            })
            fixture.metadata("manifest.json", metadata)
            config = fixture.module / "config/omarchy/shell.json"
            config.parent.mkdir()
            config.write_text(json.dumps({
                "bar": {"layout": {"right": [{"id": "edmundmiller.agents"}]}}
            }))
        status, out, err = self.compare("restore")
        self.assertEqual(status, 0, err)
        self.assertIn(f"restore: installed {TARGET}\nrestore: installed {shell_target}\n", out)
        self.assertIn("using the stock widget instead of edmundmiller.agents", err)
        for fixture in self.fixtures:
            live = json.loads((fixture.home / shell_target).read_text())
            self.assertEqual(live["bar"]["layout"]["right"], [{"id": "omarchy.agents"}])
        self.assertIn("restore: unchanged\n", self.compare("restore")[1])

    def test_candidate_aborts_if_install_would_overwrite_a_new_unbacked_file(self):
        fixture = self.candidate
        planner = fixture.root / "planner"
        planner.write_text(
            '#!/usr/bin/env bash\n'
            'set -euo pipefail\n'
            'if [[ $1 == restore-file ]]; then\n'
            f'  printf "new file\\n" > "$HOME/{TARGET}"\n'
            'fi\n'
            'exec "$FIXTURE_REAL_PLANNER" "$@"\n'
        )
        planner.chmod(0o755)
        fixture.env["FIXTURE_REAL_PLANNER"] = str(PLANNER)
        fixture.env["OMARCHY_BLOOD_PLAN"] = str(planner)
        self.assertEqual(fixture.invoke("restore"), (
            1, "", f"manage: declared file changed during restore planning: {TARGET}\n",
        ))
        self.assertEqual(fixture.target.read_bytes(), b"new file\n")

    def test_plugin_check_reports_all_drift_and_dirty_restore_preserves_checkout(self):
        before = []
        for fixture in self.fixtures:
            before.append(fixture.initialize_plugin()[1])
            fixture.live(DESIRED, 0o600)
            fixture.git("remote", "set-url", "origin", "https://different.invalid/")
            (fixture.checkout / "manifest.json").write_text('{"id":"wrong"}')
            fixture.lock_plugin("1" * 40)
        self.assertEqual(self.compare("check"), (
            1, "INFO: manual recovery gate (fixture): example gate\n",
            f"ERROR: plugin origin drift: {PLUGIN_ID}\n"
            f"ERROR: plugin revision drift: {PLUGIN_ID}\n"
            f"ERROR: locked plugin commit is unavailable locally: {PLUGIN_ID}\n"
            f"ERROR: plugin checkout is dirty: {PLUGIN_ID}\n"
            f"ERROR: plugin manifest id mismatch: {PLUGIN_ID}\n"
            "check: failed (5 error(s), 0 warning(s))\n",
        ))
        self.assertEqual(self.compare("restore"), (
            1, "", f"manage: refusing to overwrite dirty plugin checkout: {PLUGIN_ID}\n",
        ))
        for fixture, head in zip(self.fixtures, before, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), head)
            self.assertEqual((fixture.checkout / "manifest.json").read_text(), '{"id":"wrong"}')

    def test_restore_checks_out_a_clean_locked_local_commit(self):
        pins = [fixture.initialize_plugin()[0] for fixture in self.fixtures]
        status, _, err = self.compare("restore")
        self.assertEqual((status, err), (0, ""))
        for fixture, pin in zip(self.fixtures, pins, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), pin)
            self.assertEqual((fixture.checkout / "content").read_text(), "locked version\n")

    def test_infomarchy_admits_only_the_exact_patch_tree(self):
        plugin_id = "nixfred.infomarchy"
        pins = []
        for fixture in self.fixtures:
            fixture.plugin_id = plugin_id
            pins.append(fixture.initialize_plugin()[0])
            panel = fixture.checkout / "Panel.qml"
            panel.write_text("patched\n")
            patch_dir = fixture.module / "patches"
            patch_dir.mkdir()
            (patch_dir / "infomarchy-amp.patch").write_text(fixture.git("diff", "--", "Panel.qml") + "\n")
            panel.write_text("patched\npersonal edit\n")
        self.assertEqual(self.compare("restore"), (
            1, "", f"manage: refusing to overwrite dirty plugin checkout: {plugin_id}\n",
        ))
        for fixture in self.fixtures:
            panel = fixture.checkout / "Panel.qml"
            self.assertEqual(panel.read_text(), "patched\npersonal edit\n")
            panel.write_text("patched\n")
        status, _, err = self.compare("restore")
        self.assertEqual((status, err), (0, ""))
        for fixture, pin in zip(self.fixtures, pins, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), pin)
            self.assertEqual((fixture.checkout / "Panel.qml").read_text(), "patched\n")

    def test_candidate_refuses_missing_objects_without_fixture_transport(self):
        fixture = self.candidate
        new = fixture.initialize_plugin()[1]
        fixture.lock_plugin("1" * 40)
        self.assertEqual(fixture.invoke("restore"), (
            1, "", f"manage: manage-blood cannot fetch missing locked plugin commit: {PLUGIN_ID}\n",
        ))
        self.assertEqual(fixture.git("rev-parse", "HEAD"), new)
        self.assertFalse(fixture.target.exists())
        for command in ("outdated", "update"):
            self.assertEqual(fixture.invoke(command), (
                1, "", f"manage: manage-blood {command} requires OMARCHY_BLOOD_FIXTURE_ROOT\n",
            ))

    def test_fixture_restore_clones_and_detaches_at_locked_commit(self):
        pins = [fixture.publish_fixture_plugin("changed", seed_checkout=False)[0] for fixture in self.fixtures]
        status, out, err = self.compare("restore")
        self.assertEqual((status, err), (0, ""))
        self.assertIn(f"restore: cloned plugin {PLUGIN_ID}\n", out)
        for fixture, pin in zip(self.fixtures, pins, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), pin)
            with self.assertRaises(subprocess.CalledProcessError):
                fixture.git("symbolic-ref", "-q", "HEAD")
            self.assertEqual((fixture.checkout / "content").read_text(), "first\n")
        self.assertIn("restore: unchanged\n", self.compare("restore")[1])

    def test_fixture_restore_fetches_only_when_locked_object_is_missing(self):
        pins = []
        for fixture in self.fixtures:
            _, new, url = fixture.publish_fixture_plugin("changed")
            pins.append(new)
            with self.assertRaises(subprocess.CalledProcessError):
                fixture.git("cat-file", "-e", f"{new}^{{commit}}")
            fixture.lock_plugin(new, url)
        status, out, err = self.compare("restore")
        self.assertEqual((status, err), (0, ""))
        self.assertNotIn("restore: cloned", out)
        for fixture, pin in zip(self.fixtures, pins, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), pin)
            self.assertEqual(fixture.git("rev-parse", "FETCH_HEAD"), pin)
            self.assertEqual((fixture.checkout / "content").read_text(), "remote tip\n")

    def test_outdated_compares_changed_current_and_unreachable_remotes_without_checkout(self):
        before = []
        for fixture in self.fixtures:
            old, new, url = fixture.publish_fixture_plugin("changed")
            lock = fixture.module / "plugins.lock.json"
            data = json.loads(lock.read_text())
            data["plugins"].extend([
                {"id": "already.current", "url": url, "revision": new, "enabled": True, "setup": "none"},
                {"id": "not.reachable", "url": (fixture.remotes / "absent.git").resolve().as_uri(),
                 "revision": old, "enabled": True, "setup": "none"},
            ])
            fixture.metadata("plugins.lock.json", data)
            before.append((old, new, lock.read_bytes()))
        status, out, err = self.compare("outdated")
        old, new, _ = before[0]
        self.assertEqual(status, 1)
        self.assertEqual(out, f"{PLUGIN_ID}: {old[:12]} -> {new[:12]}\nPlugins: 1 changed upstream, 1 unreachable\n")
        self.assertIn("ERROR: could not check upstream: not.reachable\n", err)
        for fixture, (old, new, lock_bytes) in zip(self.fixtures, before, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
            self.assertEqual((fixture.module / "plugins.lock.json").read_bytes(), lock_bytes)
            with self.assertRaises(subprocess.CalledProcessError):
                fixture.git("cat-file", "-e", f"{new}^{{commit}}")

    def test_update_requires_consent_then_advances_lock_and_checkout(self):
        history = [fixture.publish_fixture_plugin("changed") for fixture in self.fixtures]
        status, out, err = self.compare("update")
        self.assertEqual(status, 1)
        self.assertIn(f"Changes for {PLUGIN_ID}:", out)
        self.assertIn("update requires confirmation; pass --yes", err)
        for fixture, (old, _, _) in zip(self.fixtures, history, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
            self.assertEqual(json.loads((fixture.module / "plugins.lock.json").read_text())["plugins"][0]["revision"], old)
        status, out, err = self.compare("update", "--yes")
        self.assertEqual((status, err), (0, ""))
        self.assertIn(f"update: advanced {PLUGIN_ID} to {history[0][1][:12]}\n", out)
        for fixture, (_, new, _) in zip(self.fixtures, history, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), new)
            self.assertEqual(json.loads((fixture.module / "plugins.lock.json").read_text())["plugins"][0]["revision"], new)
        self.assertEqual(self.compare("update", "--yes"), (0, "update: unchanged\n", ""))

    def assert_update_refused(self, tip, diagnostic):
        before = []
        for fixture in self.fixtures:
            old, _, _ = fixture.publish_fixture_plugin(tip)
            before.append((old, (fixture.module / "plugins.lock.json").read_bytes()))
        status, out, err = self.compare("update", "--yes")
        self.assertEqual((status, err), (1, diagnostic))
        for fixture, (old, lock_bytes) in zip(self.fixtures, before, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
            self.assertEqual(fixture.git("status", "--porcelain"), "")
            self.assertEqual((fixture.module / "plugins.lock.json").read_bytes(), lock_bytes)
        return out

    def test_update_refuses_diverged_checkout_before_preview(self):
        self.assertEqual(self.assert_update_refused(
            "diverged", f"manage: plugin update is not a fast-forward: {PLUGIN_ID}\n",
        ), "")

    def test_update_rolls_back_checkout_and_preserves_lock_on_bad_manifest(self):
        self.assertIn(f"Changes for {PLUGIN_ID}:\n", self.assert_update_refused(
            "invalid-manifest", f"manage: updated plugin manifest id mismatch: {PLUGIN_ID}\n",
        ))

    def test_update_refuses_dirty_checkout_before_fetch(self):
        histories = []
        for fixture in self.fixtures:
            histories.append(fixture.publish_fixture_plugin("changed"))
            (fixture.checkout / "content").write_text("unsaved local edit\n")
        self.assertEqual(self.compare("update", "--yes"), (
            1, "", f"manage: refusing to update dirty plugin checkout: {PLUGIN_ID}\n",
        ))
        for fixture, (old, new, _) in zip(self.fixtures, histories, strict=True):
            self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
            self.assertEqual((fixture.checkout / "content").read_text(), "unsaved local edit\n")
            with self.assertRaises(subprocess.CalledProcessError):
                fixture.git("cat-file", "-e", f"{new}^{{commit}}")

    def test_candidate_rolls_back_if_the_post_checkout_plan_fails(self):
        fixture = self.candidate
        old, _, _ = fixture.publish_fixture_plugin("changed")
        lock = fixture.module / "plugins.lock.json"
        before = lock.read_bytes()
        planner = fixture.root / "planner"
        planner.write_text(
            '#!/usr/bin/env bash\n'
            'if [[ $1 == plugin-update && $2 == validate ]]; then exit 44; fi\n'
            'exec "$FIXTURE_REAL_PLANNER" "$@"\n'
        )
        planner.chmod(0o755)
        fixture.env["FIXTURE_REAL_PLANNER"] = str(PLANNER)
        fixture.env["OMARCHY_BLOOD_PLAN"] = str(planner)
        status, out, err = fixture.invoke("update", "--yes")
        self.assertEqual(status, 1)
        self.assertIn(f"Changes for {PLUGIN_ID}:\n", out)
        self.assertEqual(err, "manage: Blood plugin update transition refused (validate manifest-valid)\n")
        self.assertEqual(fixture.git("rev-parse", "HEAD"), old)
        self.assertEqual(fixture.git("status", "--porcelain"), "")
        self.assertEqual(lock.read_bytes(), before)

    def test_candidate_disallows_transport_outside_fixture_remotes_and_notifications(self):
        fixture = self.candidate
        fixture.enable_fixture_transport()
        redirected = fixture.remotes / "redirected.git"
        redirected.symlink_to(fixture.root / "outside.git")
        for url in ("https://example.invalid/plugin.git", redirected.as_uri()):
            with self.subTest(url=url):
                fixture.lock_plugin("1" * 40, url)
                self.assertEqual(fixture.invoke("outdated"), (
                    1, "", "manage: plugin transport requires a file URL below the fixture remotes directory\n",
                ))
                self.assertEqual(fixture.invoke("restore"), (
                    1, "", f"manage: manage-blood cannot clone missing plugin checkout: {PLUGIN_ID}\n",
                ))
                self.assertFalse(fixture.checkout.exists())
        self.assertEqual(fixture.invoke("outdated", "--notify"), (
            1, "", "manage: manage-blood does not send desktop notifications\n",
        ))

    def test_invalid_metadata_refuses_restore(self):
        for fixture in self.fixtures:
            fixture.metadata("plugins.lock.json", {"schemaVersion": 2, "plugins": []})
        self.assertEqual(self.compare("restore"), (1, "", "ERROR: plugin lock schema validation failed\n"))
        for fixture in self.fixtures:
            self.assertFalse(fixture.target.exists())


if __name__ == "__main__":
    unittest.main()
