"""Verify native `hey sup` package version diffing, host selection and lock safety."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parent


class NativeSupTaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        existing = os.environ.get("HEY_TEST_PREPARE_BINARY")
        if existing:
            cls.binary = Path(existing)
            return
        cls.build = tempfile.TemporaryDirectory(prefix="hey sup build ")
        cls.addClassCleanup(cls.build.cleanup)
        cls.binary = Path(cls.build.name) / "hey-prepare"
        subprocess.run(
            ["bash", str(SOURCE / "build"), str(cls.binary), "/unused/mise", "prepare-main.bend"],
            check=True,
        )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hey sup project ")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = self.base / "repo"
        self.root.mkdir()
        self.tmp = self.base / "tmp"
        self.tmp.mkdir()
        self.tools = self.base / "tools"
        self.tools.mkdir()
        self.log = self.base / "nix-calls.jsonl"
        subprocess.run(["git", "-C", str(self.root), "init", "--quiet"], check=True)
        (self.root / "flake.nix").write_text("{}\n")
        lock = {
            "root": "root",
            "nodes": {
                "root": {
                    "inputs": {
                        "agents-workspace": "agents-workspace",
                        "nixpkgs": "nixpkgs",
                        "nixpkgs-anti-slop": "nixpkgs-anti-slop",
                        "nixpkgs-unstable": "nixpkgs-unstable",
                    }
                }
            },
        }
        self.original_lock = json.dumps(lock, indent=2) + "\n"
        (self.root / "flake.lock").write_text(self.original_lock)

        gh = self.tools / "gh"
        gh.write_text(
            f"#!{sys.executable}\nimport os, sys\n"
            "tok = os.environ.get('FAKE_GH_TOKEN', '')\n"
            "if not tok:\n    raise SystemExit(1)\n"
            "print(tok)\n"
        )
        gh.chmod(0o755)

        nix = self.tools / "nix"
        nix.write_text(
            f"#!{sys.executable}\n"
            "import json, os, pathlib, sys\n"
            "args = sys.argv[1:]\n"
            "with open(os.environ['SUP_LOG'], 'a') as fh:\n"
            "    fh.write(json.dumps({'args': args, 'nix_config': os.environ.get('NIX_CONFIG', '')}) + '\\n')\n"
            "if args[:2] == ['eval', '--json']:\n"
            "    if os.environ.get('SUP_EVAL_ERROR'):\n"
            "        sys.stderr.write(os.environ['SUP_EVAL_ERROR'] + '\\n')\n"
            "        raise SystemExit(1)\n"
            "    target = args[4]\n"
            "    if target.endswith('#darwinConfigurations'):\n"
            "        if os.environ.get('SUP_NO_DARWIN') == '1':\n"
            "            sys.stderr.write(\"error: flake does not provide attribute 'darwinConfigurations'\\n\")\n"
            "            raise SystemExit(1)\n"
            "        print(os.environ.get('SUP_DARWIN_HOSTS', '[\"MacTraitor-Pro\", \"Seqeratop\"]'))\n"
            "    elif target.endswith('#nixosConfigurations'):\n"
            "        print(os.environ.get('SUP_NIXOS_HOSTS', '[\"nuc\", \"unas\"]'))\n"
            "    else:\n"
            "        raise SystemExit(91)\n"
            "    raise SystemExit(0)\n"
            "if args[:2] == ['flake', 'update']:\n"
            "    if os.environ.get('SUP_FAIL_UPDATE') == '1':\n"
            "        sys.stderr.write('simulated flake update failure\\n')\n"
            "        raise SystemExit(29)\n"
            "    idx = args.index('--output-lock-file')\n"
            "    out_lock = pathlib.Path(args[idx + 1])\n"
            "    out_lock.write_text('updated-temp-lock\\n')\n"
            "    raise SystemExit(0)\n"
            "if args[:2] == ['eval', '--raw']:\n"
            "    if '--reference-lock-file' in args:\n"
            "        ref = pathlib.Path(args[args.index('--reference-lock-file') + 1])\n"
            "        assert ref.read_text() == 'updated-temp-lock\\n', 'reference lock not written'\n"
            "        sys.stdout.write(os.environ['SUP_UPSTREAM_TSV'])\n"
            "    else:\n"
            "        sys.stdout.write(os.environ['SUP_HAVE_TSV'])\n"
            "    raise SystemExit(0)\n"
            "raise SystemExit(92)\n"
        )
        nix.chmod(0o755)

        self.env = os.environ | {
            "PATH": f"{self.tools}{os.pathsep}{os.environ['PATH']}",
            "MISE_PROJECT_ROOT": str(self.root),
            "FLAKE_HOST": "MacTraitor-Pro",
            "TMPDIR": str(self.tmp),
            "SUP_LOG": str(self.log),
            "SUP_HAVE_TSV": (
                "niri\tunstable-2026-10-25-75db0a3\n"
                "claude-code\t2.1.310\n"
                "git\t2.56.0\n"
                "aspell-env\t\n"
                "mpvc\t1.4\n"
            ),
            "SUP_UPSTREAM_TSV": (
                "niri\tunstable-2026-10-26-abc1234\n"
                "claude-code\t2.1.310\n"
                "git\t2.57.0\n"
                "aspell-env\t\n"
            ),
        }
        self.env.pop("NIX_CONFIG", None)

    def run_sup(self, *args):
        return subprocess.run(
            [self.binary, "sup", *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_reports_moved_and_dropped_packages_without_mutating_flake_lock(self):
        result = self.run_sup()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "git   2.56.0 -> 2.57.0\n"
            "mpvc  1.4 -> gone upstream\n"
            "niri  unstable-2026-10-25-75db0a3 -> unstable-2026-10-26-abc1234\n"
            "\n"
            "3 of 4 behind. `hey update` to catch up.\n",
        )
        self.assertEqual((self.root / "flake.lock").read_text(), self.original_lock)
        self.assertEqual(list(self.tmp.iterdir()), [], "temporary sup directory leaked")

    def test_all_flag_lists_every_package_sorted_and_versionless_wrappers_stay_quiet_by_default(self):
        all_result = self.run_sup("-a")
        self.assertEqual(all_result.returncode, 0, all_result.stderr)
        self.assertEqual(
            all_result.stdout,
            "aspell-env   \n"
            "claude-code  2.1.310\n"
            "git          2.56.0 -> 2.57.0\n"
            "mpvc         1.4 -> gone upstream\n"
            "niri         unstable-2026-10-25-75db0a3 -> unstable-2026-10-26-abc1234\n",
        )

        self.env["SUP_HAVE_TSV"] = "aspell-env\t\nclaude-code\t2.1.310\n"
        self.env["SUP_UPSTREAM_TSV"] = "claude-code\t2.1.310\n"
        quiet = self.run_sup()
        self.assertEqual(quiet.returncode, 0, quiet.stderr)
        self.assertEqual(quiet.stdout, "Nothing has moved on without you.\n")

    def test_selects_nixos_host_filters_glob_inputs_and_cleans_up_after_failure(self):
        self.env["FAKE_GH_TOKEN"] = "sup-secret-token"
        result = self.run_sup("-H", "nuc", "nixpkgs*", "!*anti*")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        eval_targets = [c["args"][4] for c in calls if c["args"][:2] == ["eval", "--raw"]]
        self.assertEqual(eval_targets[0], f"{self.root}#nixosConfigurations.nuc")
        update_call = next(c for c in calls if c["args"][:2] == ["flake", "update"])
        self.assertEqual(
            update_call["args"][:5],
            [
                "flake",
                "update",
                "--refresh",
                "--reference-lock-file",
                f"{self.root}/flake.lock",
            ],
        )
        self.assertEqual(update_call["args"][5], "--output-lock-file")
        self.assertEqual(
            update_call["args"][7:],
            ["nixpkgs", "nixpkgs-unstable", "--flake", str(self.root)],
        )
        self.assertIn("access-tokens = github.com=sup-secret-token", update_call["nix_config"])
        self.assertNotIn("sup-secret-token", result.stdout + result.stderr)

        # Failed upstream updates must still remove the temporary lock directory.
        self.env["SUP_FAIL_UPDATE"] = "1"
        failed = self.run_sup("--host=mactraitorpro")
        self.assertEqual(failed.returncode, 29)
        self.assertEqual((self.root / "flake.lock").read_text(), self.original_lock)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_unknown_host_and_invalid_options_fail_cleanly(self):
        unknown = self.run_sup("-H", "mars")
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("unknown host configuration: mars", unknown.stderr)
        self.assertIn("MacTraitor-Pro, Seqeratop, nuc, unas", unknown.stderr)

        # Missing darwinConfigurations on a NixOS-only flake still resolves NixOS hosts.
        self.env["SUP_NO_DARWIN"] = "1"
        nixos_only = self.run_sup("-H", "nuc")
        self.assertEqual(nixos_only.returncode, 0, nixos_only.stderr)
        self.env.pop("SUP_NO_DARWIN")

        # Real Nix evaluation failures must surface instead of claiming available: none.
        self.env["SUP_EVAL_ERROR"] = "error: syntax error, unexpected '}'"
        eval_failed = self.run_sup()
        self.assertEqual(eval_failed.returncode, 1)
        self.assertIn("syntax error", eval_failed.stderr)
        self.assertNotIn("available: none", eval_failed.stderr)
        self.env.pop("SUP_EVAL_ERROR")

        for bad in (("-H",), ("--host=",), ("--bad-flag",), ("!",), ("--", "!")):
            with self.subTest(bad=bad):
                res = self.run_sup(*bad)
                self.assertEqual(res.returncode, 2)


if __name__ == "__main__":
    unittest.main()
