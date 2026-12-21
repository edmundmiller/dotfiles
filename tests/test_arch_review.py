"""Weekly architecture review runner: dedupe, priority, report checks and filing.

The model is a stub; br, rsvg-convert and osascript are stubs too. Git is real,
with a bare origin, so push isolation and rebase-on-fetch are exercised.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "modules" / "agents" / "arch-review" / "arch_review.py"
SPEC = importlib.util.spec_from_file_location("arch_review", SCRIPT)
arch_review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(arch_review)

OPEN = {"id": "dotfiles-k0fm", "title": "One tailnet listener registry", "status": "open",
        "labels": ["architecture", "tailscale"]}
CLOSED = {"id": "dotfiles-old1", "title": "Retired drift watch", "status": "closed", "labels": ["architecture"]}
OTHER = {"id": "dotfiles-bug1", "title": "Unrelated bug", "status": "open", "labels": ["nuc"]}

STUB_PI = r'''
import json, os, subprocess, sys
from pathlib import Path
out = Path(os.environ["ARCH_REVIEW_OUT"])
Path(os.environ["STUB_PI_LOG"]).write_text(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}))
shas = subprocess.run(["git", "rev-list", "HEAD"], text=True, capture_output=True, check=True).stdout.split()
evidence = [sha[:9] for sha in shas[:2]]
proposals = json.loads(os.environ["STUB_PROPOSALS"])
for proposal in proposals:
    proposal.setdefault("evidence", evidence)
    for side in ("before", "after"):
        (out / f"{proposal['number']:02d}-{proposal['slug']}-{side}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>')
(out / "index.html").write_text("<html></html>")
(out / "README.md").write_text("# review\n")
(out / "proposals.json").write_text(json.dumps(proposals))
'''

STUB_BR = r'''
import json, os, subprocess, sys
from pathlib import Path
db = Path(os.environ["BEADS_DB"])
with open(os.environ["STUB_BR_LOG"], "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "db": str(db)}) + "\n")
issues = db.parent / "issues.jsonl"
if sys.argv[1] == "create":
    count = sum(1 for _ in open(os.environ["STUB_BR_LOG"]))
    bead_id = f"dotfiles-new{count}"
    with issues.open("a") as handle:
        handle.write(json.dumps({"id": bead_id, "title": sys.argv[2], "status": "open"}) + "\n")
    print(bead_id)
    concurrent = os.environ.get("STUB_CONCURRENT")
    if concurrent and not Path(concurrent).exists():
        Path(concurrent).mkdir()
        subprocess.run(["git", "clone", "-q", os.environ["STUB_ORIGIN"], concurrent], check=True)
        Path(concurrent, "README.md").write_text("concurrent\n")
        subprocess.run(["git", "-C", concurrent, "commit", "-qam", "concurrent"], check=True)
        subprocess.run(["git", "-C", concurrent, "push", "-q", "origin", "HEAD:main"], check=True)
'''

STUB_LOG = r'''
import json, os, sys
with open(os.environ["STUB_TOOL_LOG"], "a") as log:
    log.write(json.dumps(sys.argv) + "\n")
if "--output" in sys.argv:
    open(sys.argv[sys.argv.index("--output") + 1], "w").write("png")
'''


def proposal(number, title, prevents, **extra):
    return {"number": number, "slug": f"p{number}", "title": title, "prevents": prevents,
            "description": f"## {number}. {title}", "labels": ["nuc"], "duplicate_of": None, **extra}


class PlanTests(unittest.TestCase):
    def test_priority_is_p2_from_six_prevented_fixes(self):
        self.assertEqual(arch_review.priority_for(5), 3)
        self.assertEqual(arch_review.priority_for(6), 2)
        self.assertEqual(arch_review.priority_for(11), 2)

    def test_open_architecture_beads_ignore_closed_and_unlabelled(self):
        with tempfile.TemporaryDirectory() as directory:
            issues = Path(directory) / "issues.jsonl"
            issues.write_text("".join(json.dumps(bead) + "\n" for bead in (OPEN, CLOSED, OTHER)))
            self.assertEqual(list(arch_review.open_architecture_beads(issues)), ["dotfiles-k0fm"])

    def test_duplicates_comment_on_open_bead_and_new_ones_are_filed(self):
        report = Path("/state/arch-review/2026-12-28")
        actions = arch_review.plan_beads(
            [
                proposal(1, "Meshify drift watch", 8, evidence=["abc1234"]),
                proposal(2, "One tailnet listener registry!", 4, evidence=["abc1234"]),
                proposal(3, "Listener ports in one place", 7, evidence=["abc1234"], duplicate_of="dotfiles-k0fm"),
                proposal(4, "Retired drift watch", 3, evidence=["abc1234"]),
            ],
            {OPEN["id"]: OPEN},
            report,
            "2026-12-28",
        )
        self.assertEqual([(a["action"], a.get("priority"), a.get("id")) for a in actions], [
            ("create", 2, None),
            ("comment", None, "dotfiles-k0fm"),
            ("comment", None, "dotfiles-k0fm"),
            ("create", 3, None),
        ])
        self.assertEqual(actions[0]["labels"], ["architecture", "nuc"])
        self.assertIn(f"Report: {report}/index.html", actions[0]["description"])
        self.assertIn(f"{report}/01-p1-before.svg / -after.svg", actions[0]["description"])
        self.assertIn(f"{report}/index.html", actions[1]["text"])


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="arch-review-test-"))
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)])
        self.env = os.environ | {
            "HOME": str(self.tmp / "home"),
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "false",
            "GIT_CONFIG_KEY_1": "init.defaultBranch", "GIT_CONFIG_VALUE_1": "main",
        }
        (self.tmp / "home").mkdir()
        self.origin = self.tmp / "origin.git"
        self.git("init", "-q", "--bare", str(self.origin))
        seed = self.tmp / "seed"
        self.git("init", "-q", str(seed))
        (seed / ".beads").mkdir()
        (seed / ".beads" / "issues.jsonl").write_text("".join(json.dumps(b) + "\n" for b in (OPEN, CLOSED)))
        (seed / "README.md").write_text("seed\n")
        self.git("-C", str(seed), "add", ".")
        self.git("-C", str(seed), "commit", "-qm", "seed")
        for number in range(3):
            (seed / f"fix{number}.txt").write_text(str(number))
            self.git("-C", str(seed), "add", ".")
            self.git("-C", str(seed), "commit", "-qm", f"fix: patch {number}")
        self.git("-C", str(seed), "remote", "add", "origin", str(self.origin))
        self.git("-C", str(seed), "push", "-q", "origin", "HEAD:main")
        self.shared = self.tmp / "shared"
        self.git("clone", "-q", str(self.origin), str(self.shared))
        self.stubs = {}
        for name, body in (("pi", STUB_PI), ("br", STUB_BR), ("tool", STUB_LOG)):
            path = self.tmp / f"stub-{name}"
            path.write_text(f"#!{sys.executable}\n{textwrap.dedent(body)}")
            path.chmod(0o755)
            self.stubs[name] = path
        self.logs = {name: self.tmp / f"{name}.log" for name in ("pi", "br", "tool")}

    def git(self, *args):
        return subprocess.run(["git", *args], env=self.env, text=True, capture_output=True, check=True).stdout

    def review(self, proposals, **extra_env):
        env = self.env | {
            "STUB_PROPOSALS": json.dumps(proposals),
            "STUB_PI_LOG": str(self.logs["pi"]),
            "STUB_BR_LOG": str(self.logs["br"]),
            "STUB_TOOL_LOG": str(self.logs["tool"]),
            "STUB_ORIGIN": str(self.origin),
            **extra_env,
        }
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.shared), "--state-dir", str(self.tmp / "state"),
             "--date", "2026-12-28", "--pi", str(self.stubs["pi"]), "--br", str(self.stubs["br"]),
             "--rsvg", str(self.stubs["tool"]), "--notify", str(self.stubs["tool"])],
            env=env, text=True, capture_output=True,
        )

    def notifications(self):
        return [json.loads(line)[-2:] for line in self.logs["tool"].read_text().splitlines()
                if "display notification" in line]

    def assert_shared_checkout_untouched(self, head):
        self.assertEqual(self.git("-C", str(self.shared), "rev-parse", "HEAD"), head)
        self.assertEqual(self.git("-C", str(self.shared), "status", "--porcelain"), "")
        self.assertEqual(len(self.git("-C", str(self.shared), "worktree", "list").splitlines()), 1)

    def test_files_beads_pushes_only_issues_and_notifies(self):
        head = self.git("-C", str(self.shared), "rev-parse", "HEAD")
        result = self.review(
            [proposal(1, "Meshify drift watch", 8), proposal(2, "One tailnet listener registry", 6),
             proposal(3, "HA household state", 3)],
            STUB_CONCURRENT=str(self.tmp / "concurrent"),
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

        pi = json.loads(self.logs["pi"].read_text())
        self.assertEqual(pi["argv"][pi["argv"].index("--model") + 1], "claude-opus-5-5")
        self.assertIn("--print", pi["argv"])
        self.assertNotEqual(Path(pi["cwd"]).resolve(), self.shared.resolve())

        calls = [json.loads(line) for line in self.logs["br"].read_text().splitlines()]
        creates = [call["argv"] for call in calls if call["argv"][0] == "create"]
        self.assertEqual([c[c.index("--priority") + 1] for c in creates], ["2", "3"])
        self.assertTrue(all(c[c.index("--labels") + 1] == "architecture,nuc" for c in creates))
        comments = [call["argv"] for call in calls if call["argv"][0] == "comments"]
        self.assertEqual([c[:3] for c in comments], [["comments", "add", "dotfiles-k0fm"]])
        self.assertTrue(all(not call["db"].startswith(str(self.shared)) for call in calls))

        # The concurrent push forced a rebase; both commits are on main and ours touches only beads.
        log = self.git("--git-dir", str(self.origin), "log", "--format=%s", "-2", "main").splitlines()
        self.assertEqual(log, ["chore(beads): file weekly architecture review proposals (2026-12-28)", "concurrent"])
        changed = self.git("--git-dir", str(self.origin), "show", "--name-only", "--format=", "main").split()
        self.assertEqual(changed, [".beads/issues.jsonl"])

        report = self.tmp / "state" / "2026-12-28"
        self.assertEqual(len(list(report.glob("*.png"))), 6)
        filed = json.loads((report / "filed.json").read_text())
        self.assertEqual(filed["commented"], ["dotfiles-k0fm"])
        self.assertEqual(len(filed["created"]), 2)
        [[message, title]] = self.notifications()
        self.assertEqual(title, "Architecture review ready")
        self.assertIn("3 proposals", message)
        self.assertIn(str(report / "index.html"), message)
        self.assert_shared_checkout_untouched(head)

        # A second run in the same week does not file again.
        self.assertEqual(self.review([]).returncode, 0)
        self.assertEqual(len(self.logs["br"].read_text().splitlines()), len(calls))

    def test_invalid_report_fails_loudly_without_filing(self):
        head = self.git("--git-dir", str(self.origin), "rev-parse", "main")
        cases = {
            "expected 3 to 5": [proposal(1, "A", 8), proposal(2, "B", 2)],
            "bad: deadbeef1": [proposal(1, "A", 8), proposal(2, "B", 2),
                               proposal(3, "C", 2, evidence=["deadbeef1", "deadbeef2"])],
            "not an open architecture bead": [proposal(1, "A", 8), proposal(2, "B", 2),
                                              proposal(3, "C", 2, duplicate_of="dotfiles-old1")],
        }
        for expected, proposals in cases.items():
            with self.subTest(expected):
                self.logs["tool"].unlink(missing_ok=True)
                result = self.review(proposals)
                self.assertEqual(result.returncode, 1)
                self.assertIn(expected, result.stderr)
                [[message, title]] = self.notifications()
                self.assertEqual(title, "Architecture review FAILED")
                self.assertIn(expected, message)
                self.assertFalse(self.logs["br"].exists())
                self.assertEqual(self.git("--git-dir", str(self.origin), "rev-parse", "main"), head)
                self.assert_shared_checkout_untouched(self.git("-C", str(self.shared), "rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()
