import unittest
from unittest.mock import patch
from pathlib import Path

from scripts.nuc_repair import BAD, GOOD, HEALTH, WORKFLOW, candidate, restore_source, release, replay


class RepairTest(unittest.TestCase):
    def setUp(self):
        self.before = (Path(__file__).resolve().parents[1] / WORKFLOW).read_text()
        self.assertEqual(self.before.count(GOOD), 1)
        self.sha = "a" * 40
        self.proposal = dict(fix="zsh-probe-rc", run=42, attempt=2, base=self.sha)
        self.run_data = dict(id=42, run_attempt=2, head_branch="main", head_sha=self.sha,
                             head_repository={"full_name": "edmundmiller/dotfiles"}, path=WORKFLOW,
                             display_title=f"Deploy NUC {self.sha}", event="workflow_dispatch",
                             conclusion="failure", status="completed")
        self.inputs = dict(enabled="probe-only", run=self.run_data, failed_steps=[HEALTH], main=self.sha,
                           source=self.before.replace(GOOD, BAD))

    def test_failed_readback_reverts_only_the_published_probe(self):
        original = self.inputs["source"]
        replay(self.before, original)
        repair, rollback = "b" * 40, "c" * 40
        with (patch("scripts.nuc_repair.check_host", side_effect=[None, ValueError("unhealthy")]),
              patch("scripts.nuc_repair.api", return_value=self.run_data),
              patch("scripts.nuc_repair.publish", side_effect=[repair, rollback]) as publish,
              patch("scripts.nuc_repair.head", side_effect=[repair, rollback]),
              patch("scripts.nuc_repair.source_at", side_effect=[self.before, original])):
            with self.assertRaisesRegex(ValueError, "unhealthy"):
                release(self.sha, original, self.before, self.run_data)
            self.assertEqual([c.args[:2] for c in publish.call_args_list], [(self.sha, self.before), (repair, original)])

    def test_no_write_when_generation_is_stale(self):
        with (patch("scripts.nuc_repair.check_host", side_effect=ValueError("stale")),
              patch("scripts.nuc_repair.publish") as publish):
            with self.assertRaisesRegex(ValueError, "stale"):
                release(self.sha, self.inputs["source"], self.before, self.run_data)
            publish.assert_not_called()

    def test_only_exact_regression_and_exact_restore(self):
        fixed = candidate(self.proposal, **self.inputs)
        self.assertEqual(fixed, self.before)
        receipt = dict(enabled="probe-only", main="b" * 40, repair="b" * 40,
                       parent=self.inputs["source"], current=fixed)
        self.assertEqual(restore_source(**receipt), self.inputs["source"])
        for drift in [dict(main="c" * 40), dict(current=fixed + "# drift"), dict(enabled="paused")]:
            with self.assertRaises(ValueError):
                restore_source(**(receipt | drift))

    def test_no_instructions_from_pi_or_stale_releases(self):
        for extra in [dict(attempt=1), dict(base="b" * 40), dict(patch="anything"), dict(fix="deploy")]:
            with self.assertRaises(ValueError):
                candidate(self.proposal | extra, **self.inputs)
        for drift in [dict(main="b" * 40), dict(source=self.before), dict(enabled=""),
                      dict(failed_steps=[HEALTH, "other"]), dict(run=self.run_data | dict(head_branch="test"))]:
            with self.assertRaises(ValueError):
                candidate(self.proposal, **(self.inputs | drift))
