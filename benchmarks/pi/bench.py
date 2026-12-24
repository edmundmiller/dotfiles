#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["tiktoken==0.14.0"]
# ///
"""Measure Meshify's Pi at first paint, RPC readiness and first model context."""

import argparse
import errno
import json
import math
import os
import platform
import pty
import select
import shutil
import statistics
import subprocess
import tempfile
import termios
import time
from datetime import UTC, datetime
from pathlib import Path

import tiktoken

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AGENT = Path.home() / ".pi/agent"
MODEL = "gpt-6.1-sol"
ENCODING = tiktoken.get_encoding("o200k_base")


def prepare(folder, source):
    agent = folder / "agent"
    agent.mkdir(parents=True)
    for name in ("extensions", "themes", "skills", "prompts", "packages"):
        shutil.copytree(AGENT / name, agent / name, symlinks=True)
    for name in ("AGENTS.md", "keybindings.json", "models-store.json"):
        shutil.copy2(AGENT / name, agent / name)
    if (source / "pi-tool-display").exists():
        shutil.copytree(
            source / "pi-tool-display", agent / "extensions/pi-tool-display"
        )
    settings = json.loads((source / "settings.json").read_text())
    if (
        settings["defaultModel"] != MODEL
        or settings["defaultProvider"] != "openai-codex"
    ):
        raise ValueError("Expected the Meshify Codex model and terminal footer")
    discovery = agent / "extensions/selective-discovery.ts"
    discovery.unlink(missing_ok=True)
    if folder.name == "selective":
        discovery.symlink_to(ROOT / "config/pi/extensions" / discovery.name)
    elif folder.name == "only":
        settings["codemode"] = {"mode": "only", "inlineBudget": 0}
    (agent / "settings.json").write_text(json.dumps(settings))
    return len(settings["packages"])


def pi_command(folder, capture):
    command = [
        "bwrap",
        "--die-with-parent",
        "--unshare-net",
        "--unshare-pid",
        "--ro-bind",
        "/",
        "/",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--bind",
        folder / "tmp",
        "/tmp",
        "--bind",
        folder / "agent",
        AGENT,
        "--setenv",
        "PI_EMPHASIS_GUIDANCE",
        "1" if folder.name == "before" else "0",
        "--setenv",
        "TERM",
        "xterm-256color",
        "--setenv",
        "TMPDIR",
        "/tmp",
    ]
    # Codex model selection needs Pi's existing login even in offline mode.
    for resource in ("git", "npm", "auth.json"):
        command += ["--ro-bind", AGENT / resource, AGENT / resource]
    if capture:
        command += ["--setenv", "PI_BENCH_CAPTURE", "/tmp/context.json"]
    return command + ["pi", "--offline", "--no-session", "--no-approve"]


def probe_provider(folder, *options):
    command = pi_command(folder, True) + [
        *options,
        "-e",
        HERE / "discovery.ts",
        "--provider",
        "bench",
        "--model",
        "discovery",
        "-p",
        "Probe",
    ]
    subprocess.run(
        command,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=20,
    )
    output = folder / "tmp/context.json"
    probe = json.loads(output.read_text())
    output.unlink()
    return probe


def check_discovery(folder, expected, direct):
    probe = probe_provider(folder)
    if (
        len(probe["declarations"]) != expected
        or "codemode" not in probe["declarations"]
    ):
        raise RuntimeError(f"{folder.name}: provider received a different tool loadout")
    result = json.loads(probe["text"].split("Output:\n", 1)[1])
    if not result["goalRead"] or not all(result["ranks"].values()):
        raise RuntimeError(f"{folder.name}: discovery or nested execution failed")
    names = set(result.pop("names"))
    result["callable"] = len(names)
    if folder.name == "direct":
        direct.update(probe["declarations"])
    if folder.name == "selective":
        visible = set(probe["declarations"])
        required = {
            "read",
            "bash",
            "edit",
            "write",
            "codemode",
            "ask",
            "jj_vcs",
            "web_search",
            "web_fetch",
            "batch_web_fetch",
            "xurl",
        }
        hidden = direct - visible
        if not required <= visible <= direct or len(hidden) != 24:
            raise RuntimeError("Unexpected selective tool declarations")
        if not hidden <= names or not all(n in probe["description"] for n in hidden):
            raise RuntimeError("Codemode lost a hidden tool or its discovery hint")
        fallback = probe_provider(folder, "--exclude-tools", "codemode")
        if set(fallback["declarations"]) != direct - {"codemode"}:
            raise RuntimeError("Disabling codemode failed to restore direct tools")
    return result


def launch(folder, mode, *, cold=False, capture=False):
    cache = folder / "tmp"
    if cold and cache.exists():
        shutil.rmtree(cache)
    cache.mkdir(exist_ok=True)
    output = cache / "context.json"
    command = pi_command(folder, capture)
    if capture:
        command += ["-e", HERE / "context.ts"]
    terminal = mode == "tui"
    if not terminal:
        command += ["--mode", "rpc"]
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (40, 160))
    stream = slave if terminal else subprocess.PIPE
    start = time.monotonic()
    proc = subprocess.Popen(
        command, cwd=ROOT, stdin=stream, stdout=stream, stderr=subprocess.STDOUT
    )
    os.close(slave)
    reader = master if terminal else proc.stdout.fileno()
    writer = master if terminal else proc.stdin.fileno()
    try:
        if not terminal:
            os.write(writer, b'{"type":"get_state"}\n')
        data = bytearray()
        ready = None
        while time.monotonic() - start < 20:
            if not select.select([reader], [], [], 0.2)[0]:
                continue
            try:
                chunk = os.read(reader, 65536)
            except OSError as error:
                if error.errno != errno.EIO:
                    raise
                break
            if not chunk:
                break
            data.extend(chunk)
            if ready is not None:
                continue
            if terminal:
                if MODEL.encode() not in data or b"500k" not in data:
                    continue
            else:
                if b'"command":"get_state"' not in data:
                    continue
                replies = [
                    json.loads(line)
                    for line in data.split(b"\n")[:-1]
                    if b'"command":"get_state"' in line
                ]
                if not replies:
                    continue
                if replies[0]["data"]["model"]["id"] != MODEL:
                    raise RuntimeError("Unexpected RPC model")
            ready = round((time.monotonic() - start) * 1000, 1)
            if not capture:
                return ready
            if terminal:
                # Let Pi finish initializing the editor after first paint.
                time.sleep(0.25)
            os.write(
                writer,
                b"Reply OK.\r"
                if terminal
                else b'{"type":"prompt","message":"Reply OK."}\n',
            )
        if ready is None or not output.exists():
            raise RuntimeError(
                f"{folder.name}/{mode}: Pi did not reach the expected benchmark boundary"
            )
        context = json.loads(output.read_text())
        output.unlink()
        if context["mode"] != mode or context["model"] != MODEL:
            raise RuntimeError("Unexpected context mode or model")
        return measure(context)
    finally:
        os.close(master)
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)


def measure(context):
    def count(value):
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        return len(ENCODING.encode_ordinary(value))

    parts = {key: count(context[key]) for key in ("instructions", "input", "tools")}
    return {
        "tokens": parts,
        "total": sum(parts.values()),
        "declarations": len(context["tools"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--before",
        type=Path,
        help="Pre-audit backup containing settings.json and pi-tool-display/",
    )
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--cold", type=int, default=4)
    parser.add_argument(
        "--discovery",
        action="store_true",
        help="Compare direct, selective and codemode-only profiles",
    )
    args = parser.parse_args()
    if min(args.runs, args.cold) < 1:
        parser.error("Both sample counts must be positive")
    sources = {"direct": AGENT}
    if args.before:
        sources["before"] = args.before
    if args.discovery:
        sources.update(selective=AGENT, only=AGENT)
    report = {
        "timestamp": datetime.now(UTC).isoformat(),
        "host": platform.node(),
        "pi": subprocess.check_output(["pi", "--version"], text=True).strip(),
        "model": MODEL,
        "encoding": ENCODING.name,
        "profiles": {},
    }
    scratch = ROOT / ".amp/in"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        profiles = report["profiles"]
        for name, source in sources.items():
            packages = prepare(Path(tmp) / name, source)
            profiles[name] = {"packages": packages, "context": {}, "startup": {}}
        for mode in ("tui", "rpc"):
            for name, result in profiles.items():
                result["context"][mode] = launch(Path(tmp) / name, mode, capture=True)
            for cold, runs in [(True, args.cold), (False, args.runs)]:
                case = f"{mode}-{'cold' if cold else 'warm'}"
                samples = {name: [] for name in profiles}
                for i in range(runs):
                    names = list(profiles)
                    offset = i % len(names)
                    for name in names[offset:] + names[:offset]:
                        samples[name].append(launch(Path(tmp) / name, mode, cold=cold))
                for name, values in samples.items():
                    summary = {
                        "samples_ms": values,
                        "median_ms": round(statistics.median(values), 2),
                    }
                    if runs >= 20:
                        summary["p95_ms"] = sorted(values)[math.ceil(0.95 * runs) - 1]
                    profiles[name]["startup"][case] = summary
        if args.discovery:
            direct = set()
            for name, result in profiles.items():
                result["discovery"] = check_discovery(
                    Path(tmp) / name, result["context"]["rpc"]["declarations"], direct
                )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
