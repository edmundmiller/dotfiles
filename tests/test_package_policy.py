import json
import re
import runpy
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class PackagePolicyTest(unittest.TestCase):
    def test_hex_refresh_keeps_release_and_cargo_pins_together(self):
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "hex"
            package.mkdir()
            for name in ("default.nix", "package-harness.json", "update.py"):
                shutil.copyfile(ROOT / "packages/hex" / name, package / name)
            definition = package / "default.nix"
            original = re.sub(r'  version = "[^"]+";', '  version = "3.5.2";', definition.read_text())
            definition.write_text(original)
            harness = package / "package-harness.json"
            original_harness = harness.read_text()
            upstream = Path(temporary) / "upstream"
            upstream.mkdir()
            (upstream / "Cargo.toml").write_text('[package]\nversion = "3.5.2"\n')
            (upstream / "Cargo.lock").write_text(
                '[[package]]\nname = "first"\nversion = "2.1.0"\n'
                'source = "git+https://example.test/one?branch=release#abc"\n'
                '[[package]]\nname = "workspace-sibling"\nversion = "2.1.0"\n'
                'source = "git+https://example.test/one?branch=release#abc"\n'
                '[[package]]\nname = "second"\nversion = "0.9.0"\n'
                'source = "git+https://example.test/two?rev=def#def"\n'
                '[[package]]\nname = "registry"\nversion = "1.0.0"\n'
                'source = "registry+https://example.test/index"\n'
            )

            def fetch(args, **kwargs):
                if "--unpack" in args:
                    self.assertTrue(args[-1].endswith("/v3.5.2.tar.gz"))
                    return json.dumps({"hash": "sha256-source", "storePath": str(upstream)})
                if args[0] == "nix-prefetch-git":
                    self.assertIn("--fetch-submodules", args)
                    self.assertIn(args[2], ["https://example.test/one", "https://example.test/two"])
                    return json.dumps({"sha256": args[4]})
                if "convert" in args:
                    return f"sha256-{args[-1]}\n"
                self.assertTrue(args[-1].endswith("/v3.5.2/hex-3.5.2-macos-arm64.zip"))
                if fail_release:
                    raise subprocess.CalledProcessError(1, args)
                return json.dumps({"hash": "sha256-release"})

            with patch("subprocess.check_output", side_effect=fetch):
                fail_release = True
                with self.assertRaises(subprocess.CalledProcessError):
                    runpy.run_path(str(package / "update.py"), run_name="__main__")
                self.assertEqual(definition.read_text(), original)
                self.assertEqual(harness.read_text(), original_harness)
                fail_release = False
                runpy.run_path(str(package / "update.py"), run_name="__main__")
                updated = definition.read_text()
                self.assertIn('hash = "sha256-source";', updated)
                self.assertIn('hash = "sha256-release";', updated)
                self.assertIn('"first-2.1.0" = "sha256-abc";', updated)
                self.assertIn('"second-0.9.0" = "sha256-def";', updated)
                self.assertNotIn('"workspace-sibling-2.1.0"', updated)
                self.assertNotIn('"registry-1.0.0"', updated)
                self.assertNotIn('"transcribe-rs-', updated)
                self.assertEqual(json.loads(harness.read_text())["ref"], "v3.5.2")
                runpy.run_path(str(package / "update.py"), run_name="__main__")
                self.assertEqual(definition.read_text(), updated)

    def test_packages_do_not_fetch_git_during_evaluation(self):
        offenders = [
            str(path.relative_to(ROOT))
            for path in (ROOT / "packages").rglob("*.nix")
            if "allowBuiltinFetchGit = true;" in path.read_text()
        ]

        self.assertEqual(
            offenders,
            [],
            "Package Git dependencies must use outputHashes instead of evaluation-time fetchGit",
        )

    def test_hunk_metadata_matches_locked_input(self):
        metadata = json.loads((ROOT / "overlays/hunk/package-harness.json").read_text())
        self.assertIsInstance(metadata, dict, "Hunk metadata must be an object")
        for field in ("source", "ref"):
            self.assertIsInstance(metadata.get(field), str, f"Hunk metadata {field} must be a string")
        lock = json.loads((ROOT / "flake.lock").read_text())
        root_node_id = lock.get("root")
        self.assertIsInstance(root_node_id, str, "flake.lock root must be a node id")
        root_node = lock.get("nodes", {}).get(root_node_id)
        self.assertIsInstance(root_node, dict, "flake.lock root node is missing")
        hunk_node_id = root_node.get("inputs", {}).get("hunk")
        self.assertIsInstance(hunk_node_id, str, "flake.lock root input hunk must be a node id")
        original = lock.get("nodes", {}).get(hunk_node_id, {}).get("original")
        self.assertIsInstance(original, dict, "flake.lock Hunk original metadata is missing")
        for field in ("owner", "repo", "ref"):
            self.assertIsInstance(original.get(field), str, f"flake.lock Hunk original.{field} must be a string")
        self.assertEqual(metadata["source"], f"https://github.com/{original['owner']}/{original['repo']}.git")
        self.assertEqual(metadata["ref"], original["ref"])

        validated = subprocess.run(
            [
                sys.executable,
                ROOT / "bin/import-renovate-patch-repair",
                "hunk",
                ROOT,
                "--trusted-metadata",
                ROOT / "overlays/hunk/package-harness.json",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(validated.returncode, 0, validated.stderr)

    def test_patch_locality_guard(self):
        script = ROOT / "bin/check-patch-locality"

        allowed = subprocess.run(
            [
                "bash",
                script,
                "packages/critique/patches/fix.patch",
                "overlays/hunk/patches/fix.patch",
                "modules/services/gatus/patches/0001-fix.patch",
                "skills/overlays/skill-doctor/pi-support.patch",
                "hosts/meshify/omarchy/patches/6844-amp-default-agent.patch",
                "hosts/meshify/omarchy/patches/6844-packaging.patch",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        locality_message = (
            "Patch must live at packages/<name>/patches/*.patch, "
            "overlays/<name>/patches/*.patch, modules/<path>/patches/*.patch, "
            "skills/overlays/<name>/*.patch, "
            "or hosts/meshify/omarchy/patches/*.patch"
        )
        invalid_cases = [
            (["patches/fix.patch"], "patches/fix.patch"),
            (["modules/fix.patch"], "modules/fix.patch"),
            (["modules/patches/fix.patch"], "modules/patches/fix.patch"),
            (["modules/services/gatus/fix.patch"], "modules/services/gatus/fix.patch"),
            (
                ["modules/services/gatus/patches/nested/fix.patch"],
                "modules/services/gatus/patches/nested/fix.patch",
            ),
            (["misc/fix.patch"], "misc/fix.patch"),
            (["skills/fix.patch"], "skills/fix.patch"),
            (["skills/overlays/fix.patch"], "skills/overlays/fix.patch"),
            (
                ["skills/overlays/skill-doctor/nested/fix.patch"],
                "skills/overlays/skill-doctor/nested/fix.patch",
            ),
            (["packages/group/tool/patches/fix.patch"], "packages/group/tool/patches/fix.patch"),
            (
                ["hosts/other/omarchy/patches/fix.patch"],
                "hosts/other/omarchy/patches/fix.patch",
            ),
            (["hosts/meshify/omarchy/fix.patch"], "hosts/meshify/omarchy/fix.patch"),
            (
                ["hosts/meshify/omarchy/patches/nested/fix.patch"],
                "hosts/meshify/omarchy/patches/nested/fix.patch",
            ),
            (
                ["other/hosts/meshify/omarchy/patches/fix.patch"],
                "other/hosts/meshify/omarchy/patches/fix.patch",
            ),
            (
                ["hosts/meshify/omarchy/patches/fix.patch.backup"],
                "hosts/meshify/omarchy/patches/fix.patch.backup",
            ),
            (
                [
                    "hosts/meshify/omarchy/patches/6844-amp-default-agent.patch",
                    "misc/fix.patch",
                    "hosts/meshify/omarchy/patches/6844-packaging.patch",
                ],
                "misc/fix.patch",
            ),
            (
                [
                    "packages/critique/patches/fix.patch",
                    "misc/fix.patch",
                    "overlays/hunk/patches/fix.patch",
                ],
                "misc/fix.patch",
            ),
        ]
        for paths, offending_path in invalid_cases:
            with self.subTest(paths=paths):
                rejected = subprocess.run(["bash", script, *paths], capture_output=True, text=True)
                self.assertEqual(rejected.returncode, 1)
                self.assertIn(locality_message, rejected.stderr)
                self.assertIn(offending_path, rejected.stderr)

    def test_renovate_patch_repair_uses_trusted_agent_shell(self):
        agent = (ROOT / ".flue/agents/renovate-patch-repair.ts").read_text()
        command = "nix develop /trusted#agent --command pkg-check <target>"
        self.assertIn(command, agent)
        self.assertNotIn("nix develop --command pkg-check <target>", agent)

    def test_renovate_patch_repair_path_guard(self):
        script = ROOT / "bin/check-renovate-patch-paths"
        allowed = {
            "hunk": [
                "flake.nix",
                "flake.lock",
                "overlays/hunk/package-harness.json",
                "overlays/hunk/patches/0001-fix.patch",
            ],
        }

        for target, paths in allowed.items():
            with self.subTest(target=target):
                accepted = subprocess.run(
                    ["bash", script, target, *paths],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(accepted.returncode, 0, accepted.stderr)

        rejected_cases = [
            ("hunk", ".github/workflows/renovate-patch-repair.yml"),
            ("hunk", "overlays/hunk/patches/nested/fix.patch"),
        ]
        for target, path in rejected_cases:
            with self.subTest(target=target, path=path):
                rejected = subprocess.run(
                    ["bash", script, target, path],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(rejected.returncode, 1)
                self.assertIn(f"Renovate {target} repair cannot change: {path}", rejected.stderr)

        unknown = subprocess.run(
            ["bash", script, "other", "flake.nix"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(unknown.returncode, 2)
        self.assertIn("usage:", unknown.stderr)

    def test_renovate_patch_repair_importer(self):
        script = ROOT / "bin/import-renovate-patch-repair"
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            destination = root / "destination"
            for workspace in (source, destination):
                (workspace / "overlays/hunk/patches").mkdir(parents=True)
                (workspace / "flake.nix").write_text("old flake\n")
                (workspace / "flake.lock").write_text("old lock\n")

            old_harness = {
                "source": "https://example.test/hunk.git",
                "ref": "v1.0.0",
                "patches": ["patches/0001-delete.patch"],
                "checks": [["bun", "test"]],
            }
            (destination / "overlays/hunk/package-harness.json").write_text(
                json.dumps(old_harness, indent=2) + "\n"
            )
            (destination / "overlays/hunk/patches/0001-delete.patch").write_text("delete\n")
            (source / "flake.nix").write_text("malicious flake\n")
            (source / "flake.lock").write_text("malicious lock\n")
            (source / "overlays/hunk/package-harness.json").write_text("{}\n")
            (source / "overlays/hunk/patches/0002-add.patch").write_text("add\n")

            imported = subprocess.run(
                [sys.executable, script, "hunk", source, destination],
                capture_output=True,
                text=True,
            )
            self.assertEqual(imported.returncode, 0, imported.stderr)
            self.assertEqual((destination / "flake.nix").read_text(), "old flake\n")
            self.assertEqual((destination / "flake.lock").read_text(), "old lock\n")
            imported_harness = json.loads(
                (destination / "overlays/hunk/package-harness.json").read_text()
            )
            self.assertEqual(
                imported_harness,
                {**old_harness, "patches": ["patches/0002-add.patch"]},
            )
            self.assertFalse(
                (destination / "overlays/hunk/patches/0001-delete.patch").exists()
            )
            self.assertEqual(
                (destination / "overlays/hunk/patches/0002-add.patch").read_text(),
                "add\n",
            )
            (source / "overlays/hunk/patches/not-a-patch.txt").write_text("reject\n")
            rejected_extra = subprocess.run(
                [sys.executable, script, "hunk", source, destination],
                capture_output=True,
                text=True,
            )
            self.assertEqual(rejected_extra.returncode, 1)
            self.assertIn("Invalid patch artifact:", rejected_extra.stderr)

    def test_package_layout_guard(self):
        script = ROOT / "bin/check-package-layout"
        flat_packages = sorted(str(path.relative_to(ROOT)) for path in (ROOT / "packages").glob("*.nix"))

        current_tree = subprocess.run(
            ["bash", script, *flat_packages],
            capture_output=True,
            text=True,
        )
        self.assertEqual(current_tree.returncode, 0, current_tree.stderr)

        allowed = subprocess.run(
            ["bash", script, "packages/sem.nix", "packages/example/default.nix"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(allowed.returncode, 0, allowed.stderr)

        rejected = subprocess.run(
            ["bash", script, "packages/new-package.nix"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(rejected.returncode, 1)
        self.assertIn(
            "Package must live at packages/<name>/default.nix: packages/new-package.nix",
            rejected.stderr,
        )

    def test_renovate_config_keeps_hash_refresh_and_reduces_noise(self):
        config = json.loads((ROOT / "renovate.json").read_text())
        workflow = (ROOT / ".github/workflows/renovate.yml").read_text()
        command = "nix run --accept-flake-config .#renovate-update-nix-hashes"

        self.assertIn("config:recommended", config["extends"])
        self.assertTrue(config["nix"]["enabled"])
        self.assertTrue(config["dependencyDashboard"])
        self.assertTrue(config["lockFileMaintenance"]["enabled"])
        self.assertEqual(config["timezone"], "America/Chicago")
        self.assertEqual(config["schedule"], ["* 4-8 * * 1"])
        self.assertFalse(config["updateNotScheduled"])
        self.assertEqual(config["lockFileMaintenance"]["schedule"], config["schedule"])
        self.assertEqual(config["minimumReleaseAge"], "3 days")
        self.assertEqual(config["prHourlyLimit"], 2)
        self.assertLessEqual(config["prConcurrentLimit"], 5)
        self.assertTrue(config["dependencyDashboardApproval"])
        # Bare renovate branches do not trigger CI. Waiting for checks before
        # creating their PR would delay the event that starts those checks.
        self.assertEqual(config["prCreation"], "immediate")
        self.assertFalse(config["automerge"])
        self.assertFalse(config["platformAutomerge"])
        self.assertFalse(config["pruneStaleBranches"], "Existing PRs/branches are on hold")
        for policy in [config["lockFileMaintenance"], config["vulnerabilityAlerts"], *config["packageRules"]]:
            self.assertFalse(policy.get("automerge", False), "Use exact-SHA candidate admission")
        repair = (ROOT / ".github/workflows/renovate-patch-repair.yml").read_text()
        self.assertNotIn("gh pr merge", repair)
        self.assertIn("docs/runbooks/candidate-ci.md", repair)
        self.assertIn("main unchanged", repair)
        # Command execution is allowed by the self-hosted runner, not repo config.
        self.assertNotIn("allowedCommands", config)
        self.assertIn("RENOVATE_ALLOWED_COMMANDS", workflow)
        self.assertEqual(config["postUpgradeTasks"]["commands"], [command])
        for pattern in (
            "packages/**/*.nix",
            "packages/**/package-harness.json",
            "packages/**/package-lock.json",
            "packages/**/bun.nix",
        ):
            self.assertIn(pattern, config["postUpgradeTasks"]["fileFilters"])
        self.assertIn("nix run --accept-flake-config", workflow)
        self.assertIn("renovate-update-nix-hashes", workflow)
        self.assertIn("accept-flake-config = true", workflow)
        flake_text = (ROOT / "flake.nix").read_text()
        self.assertIn('exec python3 "$root/scripts/renovate_update_nix_hashes.py"', flake_text)
        hash_script = (ROOT / "scripts/renovate_update_nix_hashes.py").read_text()
        self.assertIn('"nix-update", "--flake", "--version=skip"', hash_script)
        self.assertNotIn('"--build"', hash_script)

        descriptions = {manager["description"] for manager in config["customManagers"]}
        self.assertGreaterEqual(len(config["customManagers"]), 6)
        self.assertTrue(any("packages/" in description for description in descriptions))
        self.assertTrue(any("GitHub Release" in description for description in descriptions))
        self.assertTrue(any("Hunk's flake input" in description for description in descriptions))

        grouped_without_name = [
            rule
            for rule in config["packageRules"]
            if rule.get("groupSlug") and "groupName" not in rule
        ]
        self.assertEqual(
            grouped_without_name,
            [],
            "groupSlug without groupName collapses unrelated PRs onto one branch",
        )

        slugs = [rule.get("groupSlug") for rule in config["packageRules"]]
        javascript = next(
            rule
            for rule in config["packageRules"]
            if rule.get("groupName") == "{{packageFileDir}} dependencies"
        )
        workspace = next(
            rule
            for rule in config["packageRules"]
            if rule.get("groupSlug") == "pi-workspace-dependencies"
        )
        self.assertNotIn("matchDepTypes", javascript, "Runtime/dev updates share locks")
        self.assertEqual(javascript["groupSlug"], javascript["groupName"])
        self.assertEqual(javascript["matchManagers"], ["npm", "bun"])
        self.assertEqual(
            javascript["matchUpdateTypes"],
            ["minor", "patch", "pin", "digest"],
        )
        self.assertEqual(workspace["matchFileNames"], ["packages/pi-packages/**"])
        self.assertGreater(config["packageRules"].index(workspace), config["packageRules"].index(javascript))
        self.assertLess(slugs.index("pi-workspace-dependencies"), slugs.index("hunk"))
        actions = next(
            rule for rule in config["packageRules"] if rule.get("groupSlug") == "github-actions"
        )
        self.assertIn("digest", actions["matchUpdateTypes"])
        hunk = next(rule for rule in config["packageRules"] if rule.get("groupSlug") == "hunk")
        self.assertFalse(hunk["automerge"])
        self.assertEqual(
            {rule["groupSlug"] for rule in config["packageRules"] if rule.get("dependencyDashboardApproval") is False},
            {"callstack-types-patches", "callstack-tsgolint-patches"},
        )
        for slug, dependency, updates, label in (
            ("callstack-types-patches", "@types/bun", ["minor", "patch"], "renovate-types-pilot"),
            ("callstack-tsgolint-patches", "oxlint-tsgolint", ["patch"], "renovate-lint-pilot"),
        ):
            with self.subTest(slug=slug):
                pilot = next(rule for rule in config["packageRules"] if rule.get("groupSlug") == slug)
                self.assertEqual(pilot["matchManagers"], ["npm", "bun"])
                self.assertEqual(pilot["matchFileNames"], ["packages/callstack-diff/package.json"])
                self.assertEqual(pilot["matchDepNames"], [dependency])
                self.assertEqual(pilot["matchDepTypes"], ["devDependencies"])
                self.assertEqual(pilot["matchUpdateTypes"], updates)
                self.assertEqual(pilot["labels"], ["dependencies", "javascript", label])
                self.assertEqual(pilot["prConcurrentLimit"], 0)
                self.assertEqual(pilot["branchConcurrentLimit"], 0)
        self.assertEqual(config["prConcurrentLimit"], 4)

        digest_rule = next(
            rule
            for rule in config["packageRules"]
            if rule.get("matchDatasources") == ["git-refs"]
            and rule.get("matchUpdateTypes") == ["digest"]
        )
        self.assertFalse(digest_rule["enabled"])

        nix_groups = [
            rule
            for rule in config["packageRules"]
            if rule.get("matchManagers") == ["nix"] and "groupName" in rule
        ]
        self.assertTrue(nix_groups)
        for rule in nix_groups:
            self.assertNotIn(
                "lockFileMaintenance",
                rule.get("matchUpdateTypes", []),
                "lockFileMaintenance must stay off grouped flake-input PRs",
            )

        majors = next(rule for rule in config["packageRules"] if rule.get("matchUpdateTypes") == ["major"])
        self.assertTrue(majors["dependencyDashboardApproval"])
        self.assertFalse(majors["automerge"])
        self.assertTrue(config["separateMajorMinor"])
        self.assertFalse(config["separateMultipleMajor"])

    def test_renovate_regex_managers_cover_release_packages_and_skip_commit_pins(self):
        config = json.loads((ROOT / "renovate.json").read_text())
        matched = {}
        for nix_file in sorted(
            list((ROOT / "packages").glob("*.nix"))
            + list((ROOT / "packages").glob("*/*.nix"))
        ):
            if nix_file.name == "bun.nix":
                continue
            rel = nix_file.relative_to(ROOT).as_posix()
            text = nix_file.read_text()
            for manager in config["customManagers"]:
                patterns = manager["managerFilePatterns"]
                positives = [p[1:-1] for p in patterns if not p.startswith("!")]
                negatives = [p[2:-1] for p in patterns if p.startswith("!")]
                if not any(re.search(p, rel) for p in positives):
                    continue
                if any(re.search(p, rel) for p in negatives):
                    continue
                for raw in manager["matchStrings"]:
                    for hit in re.finditer(raw.replace("(?<", "(?P<"), text, flags=re.M):
                        matched.setdefault(rel, []).append(
                            (manager["datasourceTemplate"], hit.groupdict()["currentValue"])
                        )

        for expected_file, expected_ds in (
            ("packages/bend/default.nix", "github-tags"),
            ("packages/druk/default.nix", "github-releases"),
            ("packages/vale/default.nix", "github-releases"),
            ("packages/vale-ls/default.nix", "github-releases"),
            ("packages/audio-priority-bar/default.nix", "github-releases"),
            ("packages/chip-ota-provider-app/default.nix", "github-releases"),
            ("packages/hex/default.nix", "github-tags"),
            ("packages/jj-hunk/default.nix", "github-tags"),
            ("packages/buzz/default.nix", "github-tags"),
            ("packages/nf-core.nix", "github-tags"),
            ("packages/ntn/default.nix", "npm"),
            ("packages/opencode-browse/default.nix", "npm"),
        ):
            with self.subTest(expected_file=expected_file):
                self.assertEqual(
                    [ds for ds, _ in matched.get(expected_file, [])],
                    [expected_ds],
                )

        # Commit-pinned, unexposed, and custom-lockfile packages must not get broken bumps.
        for excluded_file in (
            "packages/openwiki/default.nix",
            "packages/pistack/default.nix",
            "packages/critique/default.nix",
            "packages/zele/default.nix",
            "packages/zsh-bench/default.nix",
            "packages/acpx/default.nix",
            "packages/vercel/default.nix",
            "packages/inspect.nix",
        ):
            with self.subTest(excluded_file=excluded_file):
                self.assertNotIn(excluded_file, matched)

    def test_tag_tracked_package_harnesses_match_default_nix_versions(self):
        for harness_path in sorted((ROOT / "packages").glob("*/package-harness.json")):
            definition = harness_path.with_name("default.nix")
            if not definition.is_file():
                continue
            ref = json.loads(harness_path.read_text())["ref"]
            if re.fullmatch(r"[0-9a-f]{40}", ref):
                continue
            text = definition.read_text()
            version_match = re.search(r'\bversion\s*=\s*"([^"]+)";', text)
            self.assertIsNotNone(version_match, f"Missing version in {definition}")
            version = version_match[1]
            self.assertIn(ref, {version, f"v{version}"}, f"{harness_path} ref {ref} != {version}")

    def test_renovate_nix_hash_refresh_handles_urls_locks_bun_and_darwin_packages(self):
        from scripts import renovate_update_nix_hashes as refresh

        with TemporaryDirectory() as temporary:
            repo = Path(temporary)

            # 1. Multi-platform SHA-512 URL package (including swapped hashes to test single-pass sub)
            url_pkg = repo / "packages/browse"
            url_pkg.mkdir(parents=True)
            url_def = url_pkg / "default.nix"
            url_def.write_text(
                '{\n  version = "0.0.15";\n  src = fetchurl {\n'
                '    url = "https://example.test/${version}";\n'
                '    linux = "sha512-oldlinux";\n'
                '    darwin = "sha512-olddarwin";\n  };\n}\n'
            )

            # 2. Nested npm lockfile (tinytype/engine/package-lock.json -> tinytype/default.nix)
            npm_pkg = repo / "packages/tinytype"
            (npm_pkg / "engine").mkdir(parents=True)
            (npm_pkg / "default.nix").write_text(
                '{\n  npmDepsHash = "sha256-oldnpm";\n  npmDepsFetcherVersion = 2;\n}\n'
            )
            (npm_pkg / "engine/package-lock.json").write_text('{"lockfileVersion": 3}\n')

            # 3. Bun lockfile package with bun.nix
            bun_pkg = repo / "packages/csd"
            bun_pkg.mkdir(parents=True)
            (bun_pkg / "bun.lock").write_text("old-bun-lock\n")
            (bun_pkg / "bun.nix").write_text("# old bun.nix\n")

            # 4. Darwin-only fetchFromGitHub package with tag-tracked harness (and decoy string matching old ref)
            darwin_pkg = repo / "packages/darwin-tool"
            darwin_pkg.mkdir(parents=True)
            (darwin_pkg / "default.nix").write_text(
                '{\n  version = "1.0.0";\n  src = fetchFromGitHub {\n'
                '    owner = "o";\n    repo = "r";\n    rev = "v${version}";\n'
                '    hash = "sha256-oldsrc";\n  };\n}\n'
            )
            (darwin_pkg / "package-harness.json").write_text(
                '{\n  "note": "v1.0.0",\n  "source": "https://github.com/o/r.git",\n  "ref": "v1.0.0"\n}\n'
            )

            # Simulate Renovate edits across all four targets.
            url_bumped = url_def.read_text().replace('"0.0.15"', '"0.0.16"')
            url_def.write_text(url_bumped)
            (npm_pkg / "engine/package-lock.json").write_text('{"lockfileVersion": 3, "updated": true}\n')
            (bun_pkg / "bun.lock").write_text("new-bun-lock\n")
            (darwin_pkg / "default.nix").write_text(
                (darwin_pkg / "default.nix").read_text().replace('"1.0.0"', '"1.1.0"')
            )

            recorded = []
            fail_darwin_prefetch = True

            def fake_eval_specs(_root, rel_path, _probe="x86_64-linux"):
                self.assertEqual(rel_path, "packages/browse/default.nix")
                return [
                    {
                        "system": "x86_64-linux",
                        "url": "https://example.test/linux-0.0.16.tgz",
                        "oldHash": "sha512-oldlinux",
                        "algo": "sha256",
                        "mode": "flat",
                    },
                    {
                        "system": "aarch64-darwin",
                        "url": "https://example.test/darwin-0.0.16.tgz",
                        "oldHash": "sha512-olddarwin",
                        "algo": "sha256",
                        "mode": "flat",
                    },
                ]

            def fake_system(_root, attr):
                if attr == "unexposed":
                    return None
                return "aarch64-darwin" if attr == "darwin-tool" else "x86_64-linux"

            def fake_subprocess_run(args, *, cwd=None, env=None, text=None, stdout=None, stderr=None, check=False):
                cmd = [str(a) for a in args]
                if cmd[:2] == ["git", "diff"]:
                    return subprocess.CompletedProcess(
                        args,
                        0,
                        stdout=(
                            "packages/browse/default.nix\n"
                            "packages/tinytype/engine/package-lock.json\n"
                            "packages/csd/bun.lock\n"
                            "packages/darwin-tool/default.nix\n"
                        ),
                    )
                recorded.append((cmd, (env or {}).get("NPM_FETCHER_VERSION")))
                if cmd[:3] == ["nix", "store", "prefetch-file"]:
                    if "--unpack" in cmd:
                        self.assertEqual(cmd[-1], "https://github.com/o/r/archive/v1.1.0.tar.gz")
                        return subprocess.CompletedProcess(
                            args, 0, stdout=json.dumps({"hash": "sha256-newdarwinsrc"})
                        )
                    self.assertIn("sha512", cmd)
                    if fail_darwin_prefetch and cmd[-1].endswith("darwin-0.0.16.tgz"):
                        raise subprocess.CalledProcessError(1, cmd)
                    # Linux new hash deliberately equals Darwin's old hash to verify single-pass substitution.
                    new_hash = "sha512-olddarwin" if "linux" in cmd[-1] else "sha512-newdarwin"
                    return subprocess.CompletedProcess(args, 0, stdout=json.dumps({"hash": new_hash}))
                if cmd[:4] == ["nix", "--accept-flake-config", "eval", "--json"]:
                    return subprocess.CompletedProcess(
                        args,
                        0,
                        stdout=json.dumps({
                            "owner": "o",
                            "repo": "r",
                            "rev": "v1.1.0",
                            "oldHash": "sha256-oldsrc",
                        }),
                    )
                if cmd[:4] == ["nix", "--accept-flake-config", "eval", "--raw"]:
                    return subprocess.CompletedProcess(args, 0, stdout="v1.1.0\n")
                if cmd[0] == "prefetch-npm-deps":
                    return subprocess.CompletedProcess(args, 0, stdout="sha256-newnpm\n")
                if cmd[0] == "bun2nix":
                    out_file = Path(cmd[cmd.index("-o") + 1])
                    out_file.write_text("# generated bun.nix\n")
                    return subprocess.CompletedProcess(args, 0, stdout="")
                if cmd[0] in ("deadnix", "nixfmt"):
                    return subprocess.CompletedProcess(args, 0, stdout="")
                raise AssertionError(f"Unexpected command: {cmd}")

            with (
                patch.object(refresh, "eval_url_package_specs", side_effect=fake_eval_specs),
                patch.object(refresh, "flake_package_system", side_effect=fake_system),
                patch("scripts.renovate_update_nix_hashes.subprocess.run", side_effect=fake_subprocess_run),
            ):
                # Partial URL failure must leave browse/default.nix untouched.
                with self.assertRaises(subprocess.CalledProcessError):
                    refresh.main(repo)
                self.assertEqual(url_def.read_text(), url_bumped)

                recorded.clear()
                fail_darwin_prefetch = False
                self.assertEqual(refresh.main(repo), 0)

                # Unexposed flake package changes must fail closed instead of silently skipping.
                unexposed = repo / "packages/unexposed/default.nix"
                unexposed.parent.mkdir(parents=True)
                unexposed.write_text('{ version = "1.0"; }\n')
                with self.assertRaisesRegex(RuntimeError, "not exposed"):
                    refresh.refresh_nix_package(repo, "packages/unexposed/default.nix")

                # Darwin-only packages with dependency FODs and no update.py must fail closed on Linux.
                (darwin_pkg / "default.nix").write_text(
                    '{\n  version = "1.1.0";\n  cargoHash = "sha256-x";\n}\n'
                )
                with self.assertRaisesRegex(RuntimeError, "dependency FODs"):
                    refresh.refresh_nix_package(repo, "packages/darwin-tool/default.nix")

            self.assertIn('linux = "sha512-olddarwin";', url_def.read_text())
            self.assertIn('darwin = "sha512-newdarwin";', url_def.read_text())
            self.assertIn('npmDepsHash = "sha256-newnpm";', (npm_pkg / "default.nix").read_text())
            self.assertEqual((bun_pkg / "bun.nix").read_text(), "# generated bun.nix\n")
            harness_after = json.loads((darwin_pkg / "package-harness.json").read_text())
            self.assertEqual(harness_after["note"], "v1.0.0")
            self.assertEqual(harness_after["ref"], "v1.1.0")
            # Darwin-only package used pure archive prefetch, never nix-update --system aarch64-darwin.
            self.assertFalse(any(cmd[0] == "nix-update" for cmd, _ in recorded))
            npm_calls = [ver for cmd, ver in recorded if cmd[0] == "prefetch-npm-deps"]
            self.assertEqual(npm_calls, ["2"])


if __name__ == "__main__":
    unittest.main()
