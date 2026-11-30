"""Exercise the benchmark CLI with real child processes and disposable baselines."""

import json
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class BenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / "cases.toml"
        self.baseline = self.root / "baseline.json"
        self.output = self.root / "report.json"
        (self.root / "scripts").mkdir()
        self.runner = self.root / "scripts/bench.py"
        shutil.copy2(ROOT / "scripts/bench.py", self.runner)
        subprocess.run(["git", "init", "--quiet", str(self.root)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(self.root),
                "-c",
                "user.name=Benchmark test",
                "-c",
                "user.email=bench@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=/dev/null",
                "commit",
                "--quiet",
                "--allow-empty",
                "-m",
                "fixture",
            ],
            check=True,
        )

    def configure(self, code="pass", extra=""):
        command = [sys.executable, "-c", code]
        self.config.write_text(
            '[cases.example]\ndescription = "fixture"\n'
            f"command = {json.dumps(command)}\n{extra}"
        )
        return command

    def run_bench(self, mode, *args):
        return subprocess.run(
            [
                sys.executable,
                str(self.runner),
                mode,
                "--config",
                str(self.config),
                "--baseline",
                str(self.baseline),
                "--output",
                str(self.output),
                "--runs",
                "3",
                "--warmups",
                "1",
                *args,
            ],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_save_raw_samples_and_check_both_sides_of_regression_limit(self):
        self.configure()
        result = self.run_bench("save")
        self.assertEqual(result.returncode, 0, result.stderr)
        baseline = json.loads(self.baseline.read_text())
        case = baseline["cases"]["example"]
        self.assertEqual(len(case["samples_ms"]), 3)
        self.assertGreater(case["first_ms"], 0)
        self.assertEqual(case["median_ms"], sorted(case["samples_ms"])[1])
        for old_median, expected in [(1_000_000, 0), (0.000001, 1)]:
            case["median_ms"] = old_median
            self.baseline.write_text(json.dumps(baseline))
            result = self.run_bench("check")
            self.assertEqual(result.returncode, expected, result.stderr)
        case["command"] = ["different-command"]
        self.baseline.write_text(json.dumps(baseline))
        self.assertIn("changed command", self.run_bench("check").stderr)
        case["command"] = [sys.executable, "-c", "pass"]
        baseline["machine"]["host"] = platform.node() + "-other"
        self.baseline.write_text(json.dumps(baseline))
        self.assertIn("different host", self.run_bench("check").stderr)

    def test_budget_without_baseline_and_failed_save_preserves_baseline(self):
        for budget, expected in [(1_000_000, 0), (0.000001, 1)]:
            self.configure(extra=f"budget_ms = {budget}\n")
            result = self.run_bench("check")
            self.assertEqual(result.returncode, expected, result.stderr)
        self.baseline.write_text("keep this baseline")
        result = self.run_bench("save")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.baseline.read_text(), "keep this baseline")

    def test_command_errors_and_timeouts_fail_without_saving_output(self):
        for code, extra, error in [
            ("print('private-output'); raise SystemExit(7)", "", "CalledProcessError"),
            ("import time; time.sleep(10)", "timeout_s = 0.02\n", "TimeoutExpired"),
        ]:
            with self.subTest(error=error):
                self.configure(code, extra)
                result = self.run_bench("save")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertFalse(self.baseline.exists())
                report = json.loads(self.output.read_text())
                self.assertEqual(report["cases"]["example"]["error"], error)
                self.assertNotIn("private-output", result.stdout + result.stderr)

    def test_explicit_only_cases_and_invalid_selection(self):
        self.configure()
        self.config.write_text(
            self.config.read_text() + '\n[cases.opt-in]\ndescription = "not default"\n'
            'command = ["does-not-exist"]\ndefault = false\n'
        )
        self.assertEqual(self.run_bench("run").returncode, 0)
        self.assertEqual(self.run_bench("run", "opt-in").returncode, 1)
        self.assertEqual(self.run_bench("run", "typo").returncode, 2)
        self.assertEqual(self.run_bench("check").returncode, 2)

    def test_metric_budgets_use_reported_latency_not_process_duration(self):
        for value, expected in [(9, 0), (10, 0), (11, 1)]:
            self.configure(
                f"print('input_lag_ms={value}'); print('first_prompt_lag_ms=40')",
                extra="[cases.example.metric_budgets_ms]\ninput_lag_ms = 10\nfirst_prompt_lag_ms = 50\n",
            )
            result = self.run_bench("check")
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            metrics = json.loads(self.output.read_text())["cases"]["example"][
                "metrics_ms"
            ]
            self.assertEqual(metrics["input_lag_ms"]["samples_ms"], [value] * 3)
            self.assertEqual(metrics["first_prompt_lag_ms"]["median_ms"], 40)
        # A missing/invalid metric must never turn into a zero-latency success.
        for output in (
            "unrelated=1",
            "input_lag_ms=nan",
            "input_lag_ms=-1",
            "input_lag_ms=2\ninput_lag_ms=3",
        ):
            self.configure(
                f"print({output!r})",
                extra="[cases.example.metric_budgets_ms]\ninput_lag_ms = 10\n",
            )
            result = self.run_bench("save")
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse(self.baseline.exists())

    def test_metric_regressions_and_case_sampling(self):
        self.configure(
            "from pathlib import Path; p=Path('calls'); p.write_text(p.read_text()+'x' if p.exists() else 'x'); print('input_lag_ms=9')",
            extra="runs = 2\nwarmups = 0\n[cases.example.metric_budgets_ms]\ninput_lag_ms = 10\n",
        )
        # Invoke without overrides: first observation plus exactly two measured calls.
        result = subprocess.run(
            [
                sys.executable,
                str(self.runner),
                "save",
                "--config",
                str(self.config),
                "--baseline",
                str(self.baseline),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "calls").read_text(), "xxx")
        baseline = json.loads(self.baseline.read_text())
        baseline["cases"]["example"]["median_ms"] = 0.000001
        for previous, expected in [(10, 0), (5, 1), (0, 1)]:
            baseline["cases"]["example"]["metrics_ms"]["input_lag_ms"]["median_ms"] = (
                previous
            )
            self.baseline.write_text(json.dumps(baseline))
            result = self.run_bench("check")
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

        self.configure(
            "print('input_lag_ms=0')",
            extra="[cases.example.metric_budgets_ms]\ninput_lag_ms = 10\n",
        )
        self.assertEqual(self.run_bench("save").returncode, 0)
        self.assertEqual(self.run_bench("check").returncode, 0)


if __name__ == "__main__":
    unittest.main()
