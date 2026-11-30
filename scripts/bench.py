#!/usr/bin/env python3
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
from datetime import datetime, timezone
from pathlib import Path

import tomllib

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
    return cases


def measure(command, timeout):
    start = time.perf_counter_ns()
    # Do not retain command output: it can contain private paths or secrets.
    subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=True,
    )
    return (time.perf_counter_ns() - start) / 1_000_000


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["list", "run", "save", "check"])
    parser.add_argument("cases", nargs="*", help="case names; otherwise default cases")
    parser.add_argument("--config", type=Path, default=ROOT / "benchmarks/cases.toml")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--warmups", type=int, default=2)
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
    if args.runs < 1 or args.warmups < 0:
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
            print(f"{name}{suffix}: {case['description']}")
        return 0

    host = platform.node().split(".")[0]
    baseline_path = args.baseline or ROOT / "benchmarks/baselines" / f"{host}.json"
    if args.output and args.output.resolve() == baseline_path.resolve():
        parser.error("--output must not overwrite the baseline")
    machine = {"host": host, "system": platform.system(), "machine": platform.machine()}
    baseline = None
    if args.mode == "check":
        # A budget-only case does not need a saved baseline.
        if baseline_path.exists():
            baseline = json.loads(baseline_path.read_text())
            if baseline["machine"] != machine:
                parser.error(
                    "baseline belongs to a different host, OS, or architecture"
                )
        for name in selected:
            if baseline is not None:
                old = baseline["cases"].get(name)
                if old is None or old["command"] != cases[name]["command"]:
                    parser.error(
                        f"{name}: missing or changed command; save a new baseline"
                    )
            elif "budget_ms" not in cases[name]:
                parser.error(f"{name}: no budget or baseline; run hey bench save first")

    report = {
        "schema_version": 1,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "machine": machine,
        "release": platform.release(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "load_average": list(os.getloadavg()),
        "git_rev": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
        "warmups": args.warmups,
        "runs": args.runs,
        "cache_policy": "existing caches retained; first sample is not a cold start",
        "cases": {},
    }
    failed = False
    for name in selected:
        case = cases[name]
        result = {"command": case["command"]}
        report["cases"][name] = result
        try:
            # Keep the first observation separate from warmups and repeated samples.
            result["first_ms"] = measure(case["command"], case.get("timeout_s", 30))
            for _ in range(args.warmups):
                measure(case["command"], case.get("timeout_s", 30))
            samples = [
                measure(case["command"], case.get("timeout_s", 30))
                for _ in range(args.runs)
            ]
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
            comparison = ""
            if baseline is not None:
                old_median = positive(baseline["cases"][name]["median_ms"])
                delta = (median / old_median - 1) * 100
                result["change_percent"] = delta
                comparison = f", {delta:+.1f}% vs baseline"
                if delta > args.max_regression:
                    violations.append(f"regression exceeds {args.max_regression:g}%")
            result["violations"] = violations
            print(
                f"{name}: {median:.2f} ms median "
                f"[{min(samples):.2f}, {max(samples):.2f}]{comparison}"
            )
            for violation in violations:
                print(f"  {violation}")
            if args.mode in ("check", "save") and violations:
                failed = True
        except (OSError, subprocess.SubprocessError) as error:
            # Do not serialize exception text: subprocess errors include argv.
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
