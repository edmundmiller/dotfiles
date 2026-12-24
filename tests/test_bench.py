"""Exercise the benchmark CLI with real child processes and disposable baselines."""

import json
import os
import platform
import pty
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
        shutil.copy2(ROOT / "scripts/rex_status.py", self.runner.parent)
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

    def test_rex_tab_runs_once_and_reports_samples_off_stdout(self):
        self.configure()
        rex = self.root / "rex"
        rex.write_text(
            f"#!{sys.executable}\nimport os, sys\n"
            "assert sys.argv[1:9] == ['window', 'new', 'bench', '--focus=false', "
            "'--keep-open', '--cwd', os.getcwd(), '--']\n"
            "assert '--rex' not in sys.argv[9:]\n"
            "os.execv(sys.argv[9], sys.argv[9:])\n"
        )
        rex.chmod(0o755)
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        result = subprocess.run(
            [sys.executable, self.runner, "run", "--rex", "--config", self.config,
             "--runs", "1", "--warmups", "0", "--output", "with spaces.json"],
            cwd=self.root, stdout=subprocess.PIPE, stderr=slave, timeout=10,
            env=os.environ | {"REX_SESSION": "test", "PATH": f"{self.root}:{os.environ['PATH']}"},
        )
        os.set_blocking(master, False)
        status = os.read(master, 4096)
        self.assertEqual(result.returncode, 0, status)
        self.assertTrue((self.root / "with spaces.json").exists())
        self.assertEqual(result.stdout.count(b"example:"), 1)
        self.assertNotIn(b"7501", result.stdout)
        self.assertIn(b"\033]7501;state=working:app=bench:", status)
        self.assertIn(b":progress=50\033\\", status)
        self.assertIn(b"state=done:app=bench:", status)
        self.assertTrue(status.endswith(b":progress=100\033\\"))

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
        case["fixture"] = "rex-open"
        self.baseline.write_text(json.dumps(baseline))
        self.assertIn("command/fixture", self.run_bench("check").stderr)
        del case["fixture"]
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
        self.configure(extra='fixture = "typo"\n')
        self.assertIn("unknown fixture", self.run_bench("run").stderr)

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

    def test_memory_metrics_gate_budget_and_regression_with_wall_clock(self):
        extra = "[cases.example.metric_budgets_mib]\npeak_mib = 100\n"
        for value, expected in [(100, 0), (101, 1)]:
            self.configure(f"print('peak_mib={value}')", extra)
            result = self.run_bench("check")
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
            self.assertIn("peak_mib: ", result.stdout)
        self.configure("print('peak_mib=50')", extra)
        self.assertEqual(self.run_bench("save").returncode, 0)
        baseline = json.loads(self.baseline.read_text())
        case = baseline["cases"]["example"]
        self.assertEqual(case["metrics_mib"]["peak_mib"]["samples_mib"], [50] * 3)
        self.assertEqual(case["metrics_ms"], {})
        # Memory growth fails even when wall-clock time is unchanged.
        case["metrics_mib"]["peak_mib"]["median_mib"] = 25
        self.baseline.write_text(json.dumps(baseline))
        result = self.run_bench("check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("peak_mib: regression", result.stdout)
        # Wall-clock is still compared: memory metrics are not a latency report.
        case["metrics_mib"]["peak_mib"]["median_mib"] = 50
        case["median_ms"] = 0.000001
        self.baseline.write_text(json.dumps(baseline))
        result = self.run_bench("check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("wall-clock: regression", result.stdout)
        self.configure(
            "print('x=1')",
            "[cases.example.metric_budgets_ms]\nx = 1\n[cases.example.metric_budgets_mib]\nx = 1\n",
        )
        self.assertIn("exactly one unit", self.run_bench("run").stderr)
    def test_exclusive_cases_refuse_competing_work_outside_their_ancestry(self):
        token = f"bench-competitor-{os.getpid()}"
        env = os.environ | {"BENCH_COMPETING_WORK": token}
        self.configure(extra="exclusive = true\n")
        command = [
            sys.executable, str(self.runner), "save", "--config", str(self.config),
            "--baseline", str(self.baseline), "--runs", "1", "--warmups", "0",
        ]
        # The benchmark's own ancestors may match (for example `hey bench`).
        result = subprocess.run(
            ["bash", "-c", '"$@"; exit $?', token, *command],
            env=env, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.baseline.unlink()
        competitor = subprocess.Popen(
            # A trailing command stops bash from exec-ing sleep and dropping the token.
            ["bash", "-c", "sleep 30; true", token], env=env
        )
        self.addCleanup(competitor.wait)
        self.addCleanup(competitor.kill)
        result = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("exclusive benchmark refused", result.stderr)
        self.assertIn(str(competitor.pid), result.stderr)
        self.assertFalse(self.baseline.exists())
        # Cases without the flag ignore other work.
        self.configure()
        result = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.configure(extra='exclusive = "yes"\n')
        self.assertIn("exclusive must be a boolean", self.run_bench("run").stderr)

@unittest.skipUnless(shutil.which("rex") and shutil.which("jj"), "requires Rex and jj")
class RexBenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.baseline = self.root / "baseline.json"
        self.output = self.root / "report.json"

    def run_bench(self, *args):
        return subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/bench.py"),
                *args,
                "--baseline",
                str(self.baseline),
                "--output",
                str(self.output),
                "--runs",
                "2",
                "--warmups",
                "0",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )

    def test_reopen_and_create_validate_real_workflows_without_latency_gates(self):
        result = self.run_bench("run", "rex-open", "rex-new")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(self.output.read_text())
        self.assertEqual(set(report["cases"]), {"rex-open", "rex-new"})
        for name, case in report["cases"].items():
            self.assertEqual(case["fixture"], name)
            self.assertEqual(len(case["samples_ms"]), 2)
            self.assertGreater(case["median_ms"], 0)

    def test_zero_exit_is_not_enough_to_save_a_workspace_baseline(self):
        # These commands exit zero but violate session reuse or terminal readiness.
        code = f"""
import json, os, pathlib, subprocess, sys, time
operation, path = sys.argv[1:]
if operation == 'rex-open':
    state = json.loads((pathlib.Path(path) / '.jj/rex-session.json').read_text())
    state['reused'] = False
else:
    state = json.loads(subprocess.check_output([
        sys.executable, {str(ROOT / "config/rex/jj-workspace.py")!r},
        'new', 'bench-task', '--repo', path, '--base', 'main',
    ], stderr=subprocess.PIPE))
    ready = pathlib.Path(os.environ['AGENT']).parent / 'ready.json'
    while not ready.exists():
        time.sleep(0.005)
    ready.unlink()
print(json.dumps(state))
"""
        for fixture, path, error in [
            ("rex-open", "{workspace}", "ValueError"),
            ("rex-new", "{repo}", "TimeoutExpired"),
        ]:
            with self.subTest(fixture=fixture):
                config = self.root / "cases.toml"
                config.write_text(
                    '[cases.broken]\ndescription = "false readiness"\n'
                    f"command = {json.dumps([sys.executable, '-c', code, fixture, path])}\n"
                    f'fixture = "{fixture}"\ntimeout_s = 3\n'
                )
                self.baseline.write_text("keep the reviewed baseline")
                result = self.run_bench("save", "--config", str(config))
                self.assertEqual(result.returncode, 1, result.stderr)
                report = json.loads(self.output.read_text())
                self.assertEqual(report["cases"]["broken"]["error"], error)
                self.assertEqual(
                    self.baseline.read_text(), "keep the reviewed baseline"
                )


if __name__ == "__main__":
    unittest.main()
