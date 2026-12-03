#!/usr/bin/env -S uv run --script
# /// script
# dependencies = []
# ///
"""Opt-in wall-clock benchmarks for dotfiles commands. Python 3.11+, no dependencies."""

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
import tomllib
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("expected a finite positive number")
    return number


def load_cases(path):
    cases = tomllib.loads(path.read_text())["cases"]
    for name, case in cases.items():
        command = case["command"]
        if (
            not command
            or not isinstance(command, list)
            or not all(isinstance(arg, str) for arg in command)
        ):
            raise ValueError(f"{name}: command must be a nonempty array of strings")
        for field in ("budget_ms", "timeout_s"):
            if field in case:
                case[field] = positive(case[field])
        for field, minimum in (("runs", 1), ("warmups", 0)):
            if field in case and (
                type(case[field]) is not int or case[field] < minimum
            ):
                raise ValueError(f"{name}: {field} must be an integer >= {minimum}")
        for metric, budget in case.get("metric_budgets_ms", {}).items():
            case["metric_budgets_ms"][metric] = positive(budget)
        if case.get("fixture") not in (None, "rex-open", "rex-new"):
            raise ValueError(f"{name}: unknown fixture")
    return cases


def measure(command, timeout, metrics, fixture=None):
    context = nullcontext(None)
    if fixture:
        from bench_rex import rex_sample

        context = rex_sample(fixture, command)
    with context as sample:
        start = time.perf_counter_ns()
        # Do not retain command output: it can contain private paths or secrets.
        process = subprocess.run(
            sample.command if sample else command,
            cwd=ROOT,
            env=sample.env if sample else None,
            capture_output=True,
            timeout=timeout,
            check=True,
        )
        if sample:
            remaining = max(
                0, timeout - (time.perf_counter_ns() - start) / 1_000_000_000
            )
            sample.wait_ready(process.stdout, remaining)
        elapsed = (time.perf_counter_ns() - start) / 1_000_000
        if sample:
            sample.validate(process.stdout)
    values = {}
    for line in process.stdout.decode(errors="replace").splitlines():
        key, separator, value = line.partition("=")
        if separator and key in metrics:
            if key in values:
                raise ValueError(f"duplicate benchmark metric: {key}")
            number = float(value)
            if not math.isfinite(number) or number < 0:
                raise ValueError(f"invalid benchmark metric: {key}")
            values[key] = number
    if values.keys() != metrics.keys():
        raise ValueError(
            "missing benchmark metrics: " + ", ".join(metrics.keys() - values.keys())
        )
    return elapsed, values


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["list", "run", "save", "check"])
    parser.add_argument("cases", nargs="*", help="case names; otherwise default cases")
    parser.add_argument("--config", type=Path, default=ROOT / "benchmarks/cases.toml")
    parser.add_argument(
        "--runs", type=int, help="override case sample count, otherwise 10"
    )
    parser.add_argument(
        "--warmups", type=int, help="override case warmups, otherwise 2"
    )
    parser.add_argument("--baseline", type=Path)
    parser.add_argument(
        "--output", type=Path, help="write a machine-readable run report"
    )
    parser.add_argument(
        "--max-regression",
        type=positive,
        default=20,
        help="allowed median increase in percent, default 20",
    )
    args = parser.parse_args()
    if (args.runs is not None and args.runs < 1) or (
        args.warmups is not None and args.warmups < 0
    ):
        parser.error("runs must be positive and warmups nonnegative")
    cases = load_cases(args.config)
    selected = list(dict.fromkeys(args.cases)) or [
        name for name, case in cases.items() if case.get("default", True)
    ]
    unknown = set(selected) - cases.keys()
    if unknown:
        parser.error("unknown cases: " + ", ".join(sorted(unknown)))
    if args.mode == "list":
        for name, case in cases.items():
            suffix = "" if case.get("default", True) else " [explicit only]"
            budgets = dict(case.get("metric_budgets_ms", {}))
            if "budget_ms" in case:
                budgets["wall-clock"] = case["budget_ms"]
            targets = ", ".join(
                f"{key} <= {value:g} ms" for key, value in budgets.items()
            )
            print(
                f"{name}{suffix}: {case['description']}"
                + (f" ({targets})" if targets else "")
            )
        return 0

    host = platform.node().split(".")[0]
    baseline_path = args.baseline or ROOT / "benchmarks/baselines" / f"{host}.json"
    if args.output and args.output.resolve() == baseline_path.resolve():
        parser.error("--output must not overwrite the baseline")
    machine = {"host": host, "system": platform.system(), "machine": platform.machine()}
    baseline = None
    if args.mode == "check":
        if baseline_path.exists():
            baseline = json.loads(baseline_path.read_text())
            if baseline["machine"] != machine:
                parser.error(
                    "baseline belongs to a different host, OS, or architecture"
                )
        for name in selected:
            if baseline is not None:
                old = baseline["cases"].get(name)
                if (
                    old is None
                    or old["command"] != cases[name]["command"]
                    or old.get("fixture") != cases[name].get("fixture")
                ):
                    parser.error(
                        f"{name}: missing or changed command/fixture; save a new baseline"
                    )
                if set(old.get("metrics_ms", {})) != set(
                    cases[name].get("metric_budgets_ms", {})
                ):
                    parser.error(f"{name}: changed metrics; save a new baseline")
            elif "budget_ms" not in cases[name] and not cases[name].get(
                "metric_budgets_ms"
            ):
                parser.error(f"{name}: no budget or baseline; run hey bench save first")

    report = {
        "schema_version": 1,
        "timestamp": datetime.now(UTC).isoformat(),
        "machine": machine,
        "release": platform.release(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "load_average": list(os.getloadavg()),
        "git_rev": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
        "cache_policy": "existing caches retained; first sample is not a cold start",
        "cases": {},
    }
    failed = False
    for name in selected:
        case = cases[name]
        runs = args.runs if args.runs is not None else case.get("runs", 10)
        warmups = args.warmups if args.warmups is not None else case.get("warmups", 2)
        metric_budgets = case.get("metric_budgets_ms", {})
        result = {"command": case["command"], "runs": runs, "warmups": warmups}
        if "fixture" in case:
            result["fixture"] = case["fixture"]
        report["cases"][name] = result
        try:
            result["first_ms"], result["first_metrics_ms"] = measure(
                case["command"],
                case.get("timeout_s", 30),
                metric_budgets,
                case.get("fixture"),
            )
            for _ in range(warmups):
                measure(
                    case["command"],
                    case.get("timeout_s", 30),
                    metric_budgets,
                    case.get("fixture"),
                )
            observations = [
                measure(
                    case["command"],
                    case.get("timeout_s", 30),
                    metric_budgets,
                    case.get("fixture"),
                )
                for _ in range(runs)
            ]
            samples = [elapsed for elapsed, _ in observations]
            median = statistics.median(samples)
            result.update(
                samples_ms=samples,
                median_ms=median,
                min_ms=min(samples),
                max_ms=max(samples),
            )
            violations = []
            if "budget_ms" in case:
                result["budget_ms"] = case["budget_ms"]
                if median > case["budget_ms"]:
                    violations.append(f"budget {case['budget_ms']:.2f} ms exceeded")
            result["metrics_ms"] = {}
            for metric, budget in metric_budgets.items():
                metric_samples = [values[metric] for _, values in observations]
                metric_median = statistics.median(metric_samples)
                result["metrics_ms"][metric] = {
                    "samples_ms": metric_samples,
                    "median_ms": metric_median,
                    "budget_ms": budget,
                }
                print(f"  {metric}: {metric_median:.2f} ms (budget {budget:g} ms)")
                if metric_median > budget:
                    violations.append(f"{metric}: budget {budget:g} ms exceeded")
            comparison = ""
            if baseline is not None:
                # Metric-producing tools report user latency; their total runtime is not readiness.
                comparisons = (
                    [
                        (
                            metric,
                            value["median_ms"],
                            baseline["cases"][name]["metrics_ms"][metric]["median_ms"],
                        )
                        for metric, value in result["metrics_ms"].items()
                    ]
                    if metric_budgets
                    else [("wall-clock", median, baseline["cases"][name]["median_ms"])]
                )
                for metric, current, previous in comparisons:
                    previous = float(previous)
                    if not math.isfinite(previous) or previous < 0:
                        raise ValueError(f"invalid baseline median: {metric}")
                    delta = (
                        (current / previous - 1) * 100
                        if previous > 0
                        else (math.inf if current > 0 else 0)
                    )
                    if not metric_budgets:
                        result["change_percent"] = delta
                    comparison += f", {metric} {delta:+.1f}% vs baseline"
                    if delta > args.max_regression:
                        violations.append(
                            f"{metric}: regression exceeds {args.max_regression:g}%"
                        )
            result["violations"] = violations
            print(
                f"{name}: {median:.2f} ms median [{min(samples):.2f}, {max(samples):.2f}]{comparison}"
            )
            for violation in violations:
                print(f"  {violation}")
            if args.mode in ("check", "save") and violations:
                failed = True
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            TypeError,
            KeyError,
        ) as error:
            result["error"] = type(error).__name__
            print(
                f"{name}: FAILED ({type(error).__name__}); check the command manually",
                file=sys.stderr,
            )
            failed = True

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    if args.mode == "save" and not failed:
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        baseline_path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Saved baseline: {baseline_path}")
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError) as error:
        print(f"bench: {error}", file=sys.stderr)
        sys.exit(2)
