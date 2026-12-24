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
import re
import statistics
import subprocess
import sys
import time
import tomllib
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path

from rex_status import run_cli

ROOT = Path(__file__).resolve().parents[1]
# Named stdout metrics: latency in milliseconds, peak memory in MiB.
UNITS = ("ms", "mib")


# Heavy work that invalidates an exclusive benchmark: other agent sessions running
# hey, Bend compiles, Nix builds or evaluations, host rebuilds, Xcode or Gradle.
# BENCH_COMPETING_WORK replaces the pattern, for tests or a narrower local policy.
COMPETING_WORK = re.compile(
    os.environ.get("BENCH_COMPETING_WORK")
    or r"/libexec/bend\b|/libexec/hey/|\bhey-task|\bnix(-build)? (build|eval|flake|develop)\b"
    r"|darwin-rebuild|nixos-rebuild|\bxcodebuild\b|GradleDaemon|\bgradlew\b"
)


def competing_work():
    """Return heavy processes outside this benchmark's own ancestry."""
    rows = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    parents, commands = {}, {}
    for row in rows:
        pid, ppid, command = (row.split(None, 2) + [""])[:3]
        parents[int(pid)], commands[int(pid)] = int(ppid), command
    own, pid = set(), os.getpid()
    while pid > 1 and pid not in own:
        own.add(pid)
        pid = parents.get(pid, 1)
    return [
        f"{pid} {command[:100]}"
        for pid, command in sorted(commands.items())
        if pid not in own and COMPETING_WORK.search(command)
    ]


def require_quiet_host(name):
    busy = competing_work()
    if busy:
        print(
            f"{name}: exclusive benchmark refused; other heavy work is running:\n  "
            + "\n  ".join(busy[:10]),
            file=sys.stderr,
        )
        raise ValueError("host is busy")


def case_metrics(case):
    return {
        metric: (budget, unit)
        for unit in UNITS
        for metric, budget in case.get(f"metric_budgets_{unit}", {}).items()
    }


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
        for unit in UNITS:
            for metric, budget in case.get(f"metric_budgets_{unit}", {}).items():
                case[f"metric_budgets_{unit}"][metric] = positive(budget)
        if set(case.get("metric_budgets_ms", {})) & set(case.get("metric_budgets_mib", {})):
            raise ValueError(f"{name}: a metric must have exactly one unit")
        if type(case.get("exclusive", False)) is not bool:
            raise ValueError(f"{name}: exclusive must be a boolean")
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
    return run_cli(parser, "bench", lambda args, progress: run(parser, args, progress))


def run(parser, args, progress):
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
            budgets = case_metrics(case)
            if "budget_ms" in case:
                budgets["wall-clock"] = (case["budget_ms"], "ms")
            targets = ", ".join(
                f"{key} <= {value:g} {unit}" for key, (value, unit) in budgets.items()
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
                if any(
                    set(old.get(f"metrics_{unit}", {}))
                    != set(cases[name].get(f"metric_budgets_{unit}", {}))
                    for unit in UNITS
                ):
                    parser.error(f"{name}: changed metrics; save a new baseline")
            elif "budget_ms" not in cases[name] and not case_metrics(cases[name]):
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
    for index, name in enumerate(selected):
        case = cases[name]
        runs = args.runs if args.runs is not None else case.get("runs", 10)
        warmups = args.warmups if args.warmups is not None else case.get("warmups", 2)
        samples_per_case = 1 + warmups + runs
        metric_budgets = case_metrics(case)
        result = {"command": case["command"], "runs": runs, "warmups": warmups}
        if "fixture" in case:
            result["fixture"] = case["fixture"]
        report["cases"][name] = result
        if case.get("exclusive"):
            result["exclusive"] = True

        def observe(completed):
            # Each case gets an equal slice, even with different sample counts.
            progress(
                index * samples_per_case + completed,
                len(selected) * samples_per_case,
                f"{name}: sample {completed + 1}/{samples_per_case}",
            )
            # Recheck before every sample: another session may start mid-run.
            if case.get("exclusive"):
                require_quiet_host(name)
            return measure(
                case["command"],
                case.get("timeout_s", 30),
                metric_budgets,
                case.get("fixture"),
            )

        try:
            result["first_ms"], first_metrics = observe(0)
            for i in range(warmups):
                observe(1 + i)
            observations = [observe(1 + warmups + i) for i in range(runs)]
            for unit in UNITS:
                result[f"first_metrics_{unit}"] = {
                    metric: value
                    for metric, value in first_metrics.items()
                    if metric_budgets[metric][1] == unit
                }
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
            for unit in UNITS:
                result[f"metrics_{unit}"] = {}
            for metric, (budget, unit) in metric_budgets.items():
                metric_samples = [values[metric] for _, values in observations]
                metric_median = statistics.median(metric_samples)
                result[f"metrics_{unit}"][metric] = {
                    f"samples_{unit}": metric_samples,
                    f"median_{unit}": metric_median,
                    f"budget_{unit}": budget,
                }
                print(f"  {metric}: {metric_median:.2f} {unit} (budget {budget:g} {unit})")
                if metric_median > budget:
                    violations.append(f"{metric}: budget {budget:g} {unit} exceeded")
            comparison = ""
            if baseline is not None:
                old = baseline["cases"][name]
                # Latency metrics report user latency; their total runtime is not readiness.
                # Memory metrics are compared alongside wall-clock time.
                comparisons = [
                    (metric, value[f"median_{unit}"], old[f"metrics_{unit}"][metric][f"median_{unit}"])
                    for unit in UNITS
                    for metric, value in result[f"metrics_{unit}"].items()
                ]
                if not result["metrics_ms"]:
                    comparisons.insert(0, ("wall-clock", median, old["median_ms"]))
                for metric, current, previous in comparisons:
                    previous = float(previous)
                    if not math.isfinite(previous) or previous < 0:
                        raise ValueError(f"invalid baseline median: {metric}")
                    delta = (
                        (current / previous - 1) * 100
                        if previous > 0
                        else (math.inf if current > 0 else 0)
                    )
                    if metric == "wall-clock":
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
