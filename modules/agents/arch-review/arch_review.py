"""Weekly architecture review: run headless Pi, keep the report, file beads.

The agent works in a throwaway worktree of origin/main and writes the report to
~/.local/state/arch-review/<date>/. This runner validates the report, renders
PNGs, files one bead per proposal (or comments on an open duplicate), pushes
only .beads/issues.jsonl to main, and notifies Edmund. Any failure notifies and
exits non-zero; nothing is pushed until the report is valid.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

# The Nix wrapper sets ARCH_REVIEW_PROMPT; the store copy of this file has no siblings.
PROMPT = Path(os.environ.get("ARCH_REVIEW_PROMPT", Path(__file__).with_name("prompt.md")))
ISSUES = Path(".beads/issues.jsonl")
LABEL = "architecture"
MIN_PROPOSALS, MAX_PROPOSALS = 3, 5
MIN_EVIDENCE = 2
P2_THRESHOLD = 6
PUSH_ATTEMPTS = 3
FILED = "filed.json"


class ReviewError(RuntimeError):
    pass


def priority_for(prevents: int) -> int:
    """P2 when a proposal would have prevented six or more fixes, else P3."""
    return 2 if prevents >= P2_THRESHOLD else 3


def normalize(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", title.lower()))


def open_architecture_beads(issues_jsonl: Path) -> dict[str, dict]:
    beads = {}
    for line in issues_jsonl.read_text().splitlines():
        if not line.strip():
            continue
        issue = json.loads(line)
        if issue.get("status") in ("closed", "tombstone") or issue.get("deleted_at"):
            continue
        if LABEL in (issue.get("labels") or []):
            beads[issue["id"]] = issue
    return beads


def display_path(path: Path) -> str:
    home = Path.home()
    try:
        return "~/" + str(path.relative_to(home))
    except ValueError:
        return str(path)


def plan_beads(proposals: list[dict], open_beads: dict[str, dict], report: Path, date: str) -> list[dict]:
    """Return one create or comment action per proposal.

    A proposal duplicates an open architecture bead when the agent says so
    (duplicate_of) or when the normalized titles match.
    """
    by_title = {normalize(bead["title"]): bead_id for bead_id, bead in open_beads.items()}
    where = display_path(report)
    actions = []
    for proposal in proposals:
        number = f"{proposal['number']:02d}"
        diagrams = f"{where}/{number}-{proposal['slug']}-before.svg / -after.svg"
        duplicate = proposal.get("duplicate_of") or by_title.get(normalize(proposal["title"]))
        evidence = ", ".join(f"`{sha}`" for sha in proposal["evidence"])
        if duplicate:
            actions.append({
                "action": "comment",
                "id": duplicate,
                "number": proposal["number"],
                "text": (
                    f"Weekly architecture review {date} proposed this again as #{number} "
                    f"\"{proposal['title']}\" (prevents ~{proposal['prevents']}).\n\n"
                    f"Evidence: {evidence}\n\nReport: {where}/index.html\nDiagrams: {diagrams}"
                ),
            })
            continue
        labels = [LABEL] + [label for label in proposal.get("labels", []) if label != LABEL]
        actions.append({
            "action": "create",
            "number": proposal["number"],
            "title": proposal["title"],
            "priority": priority_for(proposal["prevents"]),
            "labels": labels,
            "description": (
                f"{proposal['description'].rstrip()}\n\n"
                f"Report: {where}/index.html\n"
                f"Diagrams: {diagrams} (weekly architecture review, {date})."
            ),
        })
    return actions


def validate_report(out: Path, window: set[str], open_beads: dict[str, dict]) -> list[dict]:
    """Check the agent's report and return its proposals; raise on any gap."""
    for name in ("index.html", "README.md", "proposals.json"):
        if not (out / name).is_file():
            raise ReviewError(f"agent did not write {name}")
    try:
        proposals = json.loads((out / "proposals.json").read_text())
    except json.JSONDecodeError as error:
        raise ReviewError(f"proposals.json is not JSON: {error}") from error
    if not isinstance(proposals, list) or not MIN_PROPOSALS <= len(proposals) <= MAX_PROPOSALS:
        raise ReviewError(f"expected {MIN_PROPOSALS} to {MAX_PROPOSALS} proposals")
    for index, proposal in enumerate(proposals, 1):
        where = f"proposal {index}"
        for key, kind in (("number", int), ("slug", str), ("title", str), ("prevents", int),
                          ("evidence", list), ("description", str)):
            if not isinstance(proposal.get(key), kind) or isinstance(proposal.get(key), bool):
                raise ReviewError(f"{where}: {key} must be {kind.__name__}")
        if proposal["number"] != index:
            raise ReviewError(f"{where}: number must be {index}")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", proposal["slug"]):
            raise ReviewError(f"{where}: slug must be kebab-case")
        labels = proposal.setdefault("labels", [])
        if not all(isinstance(label, str) and re.fullmatch(r"[a-z0-9-]+", label) for label in labels):
            raise ReviewError(f"{where}: labels must be lowercase words")
        cited = [sha for sha in proposal["evidence"] if isinstance(sha, str)]
        matched = {sha for sha in cited if len(sha) >= 7 and any(full.startswith(sha) for full in window)}
        if len(matched) < MIN_EVIDENCE or len(matched) != len(cited):
            unknown = sorted(set(cited) - matched) or ["(too few)"]
            raise ReviewError(f"{where}: evidence must be {MIN_EVIDENCE}+ window commits; bad: {', '.join(unknown)}")
        duplicate = proposal.get("duplicate_of")
        if duplicate is not None and duplicate not in open_beads:
            raise ReviewError(f"{where}: duplicate_of {duplicate} is not an open {LABEL} bead")
        for side in ("before", "after"):
            svg = out / f"{index:02d}-{proposal['slug']}-{side}.svg"
            try:
                root = ElementTree.parse(svg).getroot()
            except (OSError, ElementTree.ParseError) as error:
                raise ReviewError(f"{where}: unreadable {svg.name}: {error}") from error
            if not root.tag.endswith("svg"):
                raise ReviewError(f"{where}: {svg.name} is not SVG")
    return proposals


def run(command: list[str], cwd: Path | None = None, env: dict | None = None, check: bool = True) -> str:
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()[-5:]
        raise ReviewError(f"{' '.join(command[:3])} failed: {' / '.join(detail)}")
    return result.stdout.strip()


def git(worktree: Path, *args: str, check: bool = True) -> str:
    return run(["git", *args], cwd=worktree, check=check)


def format_open_beads(open_beads: dict[str, dict]) -> str:
    if not open_beads:
        return "(none)"
    return "\n".join(f"- {bead_id}: {bead['title']}" for bead_id, bead in sorted(open_beads.items()))


def run_agent(args, worktree: Path, out: Path, since: str, head: str, window: set[str], open_beads) -> None:
    prompt = PROMPT.read_text().format(
        head=head[:12], since=since, date=args.date, commit_count=len(window),
        out=out, open_beads=format_open_beads(open_beads),
    )
    transcript = args.state_dir / ".runs" / f"{args.date}.jsonl"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ | {
        "ARCH_REVIEW_OUT": str(out),
        # The agent has no reason to reach the remote; the runner pushes.
        "GIT_SSH_COMMAND": "false",
        "GIT_TERMINAL_PROMPT": "0",
    }
    command = [
        args.pi, "--print", "--mode", "json", "--no-session", "--no-approve",
        "--provider", args.provider, "--model", args.model, "--thinking", args.thinking,
        "--no-extensions", "--no-skills", "--no-prompt-templates", "--no-mcp", "--no-themes",
        "--tools", "read,bash,write,edit", prompt,
    ]
    print(f"agent: {args.provider}/{args.model}, transcript {transcript}", flush=True)
    with transcript.open("w") as log:
        try:
            result = subprocess.run(command, cwd=worktree, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=args.timeout)
        except subprocess.TimeoutExpired as error:
            raise ReviewError(f"agent timed out after {args.timeout}s; transcript {transcript}") from error
    if result.returncode != 0:
        raise ReviewError(f"agent exited {result.returncode}; transcript {transcript}")


def render_pngs(rsvg: str, out: Path) -> None:
    for svg in sorted(out.glob("[0-9][0-9]-*-*.svg")):
        run([rsvg, "--width", "1600", "--keep-aspect-ratio", "--output", str(svg.with_suffix(".png")), str(svg)])


def file_beads(args, worktree: Path, out: Path, proposals: list[dict]) -> dict:
    """File the plan on a fresh origin/main and push only issues.jsonl."""
    git(worktree, "fetch", "--quiet", "origin", "main")
    git(worktree, "reset", "--quiet", "--hard", "origin/main")
    git(worktree, "clean", "-fdxq")
    open_beads = open_architecture_beads(worktree / ISSUES)
    actions = plan_beads(proposals, open_beads, out, args.date)
    # Without BEADS_DB, br follows the worktree back to the shared checkout's database.
    env = os.environ | {"BEADS_DB": str(worktree / ".beads" / "beads.db")}
    results = []
    with tempfile.TemporaryDirectory(prefix="arch-review-bead-") as scratch:
        for action in actions:
            text = Path(scratch) / f"{action['number']:02d}.md"
            if action["action"] == "create":
                text.write_text(action["description"])
                bead_id = run([
                    args.br, "create", action["title"], "--type", "task",
                    "--priority", str(action["priority"]), "--labels", ",".join(action["labels"]),
                    "--description-file", str(text), "--silent",
                ], cwd=worktree, env=env).splitlines()[-1].strip()
                results.append({**action, "id": bead_id})
            else:
                text.write_text(action["text"])
                run([args.br, "comments", "add", action["id"], "--file", str(text)], cwd=worktree, env=env)
                results.append(action)
        run([args.br, "sync", "--flush-only"], cwd=worktree, env=env)
    changed = set(git(worktree, "diff", "--name-only", "HEAD").splitlines())
    if changed - {str(ISSUES)}:
        raise ReviewError(f"unexpected tracked changes before commit: {sorted(changed)}")
    git(worktree, "add", "--", str(ISSUES))
    created = [item["id"] for item in results if item["action"] == "create"]
    commented = [item["id"] for item in results if item["action"] == "comment"]
    git(worktree, "commit", "--quiet", "-m",
        f"chore(beads): file weekly architecture review proposals ({args.date})",
        "-m", f"Report: {display_path(out)}/index.html\nCreated: {', '.join(created) or 'none'}\n"
              f"Commented: {', '.join(commented) or 'none'}")
    for attempt in range(1, PUSH_ATTEMPTS + 1):
        if args.no_push:
            break
        try:
            git(worktree, "push", "--quiet", "origin", "HEAD:main")
            break
        except ReviewError:
            if attempt == PUSH_ATTEMPTS:
                raise
            git(worktree, "fetch", "--quiet", "origin", "main")
            try:
                git(worktree, "rebase", "--quiet", "origin/main")
            except ReviewError as error:
                git(worktree, "rebase", "--abort", check=False)
                raise ReviewError(f"rebase onto origin/main failed: {error}") from error
    return {"date": args.date, "commit": git(worktree, "rev-parse", "HEAD"), "pushed": not args.no_push,
            "created": created, "commented": commented, "actions": results}


def notify(args, title: str, message: str) -> None:
    print(f"{title}: {message}", flush=True)
    script = ["-e", "on run argv", "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
              "-e", "end run"]
    subprocess.run([args.notify, *script, message, title], check=False)


def review(args) -> str:
    out = args.state_dir / args.date
    if (out / FILED).exists():
        print(f"{out / FILED} exists; this week's review was already filed", flush=True)
        return ""
    repo = args.repo
    git(repo, "fetch", "--quiet", "origin", "main")
    worktree = Path(tempfile.mkdtemp(prefix="arch-review-"))
    git(repo, "worktree", "add", "--quiet", "--detach", str(worktree), "origin/main")
    try:
        head = git(worktree, "rev-parse", "HEAD")
        # A bare date makes git fill in the current time of day; start at midnight.
        since = f"{dt.date.fromisoformat(args.date) - dt.timedelta(days=args.days)} 00:00"
        window = set(git(worktree, "rev-list", f"--since={since}", head).split())
        if not window:
            raise ReviewError(f"no commits since {since}")
        open_beads = open_architecture_beads(worktree / ISSUES)
        if not args.file_only:
            if out.exists():
                shutil.rmtree(out)
            out.mkdir(parents=True)
            run_agent(args, worktree, out, since, head, window, open_beads)
        proposals = validate_report(out, window, open_beads)
        render_pngs(args.rsvg, out)
        filed = file_beads(args, worktree, out, proposals)
        (out / FILED).write_text(json.dumps(filed, indent=2) + "\n")
        summary = (f"{len(proposals)} proposals: {len(filed['created'])} new beads, "
                   f"{len(filed['commented'])} comments. {out / 'index.html'}")
        notify(args, "Architecture review ready", summary)
        return summary
    finally:
        git(repo, "worktree", "remove", "--force", str(worktree), check=False)
        shutil.rmtree(worktree, ignore_errors=True)
        git(repo, "worktree", "prune", check=False)


def parse_args(argv: list[str] | None = None):
    state_home = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=Path.home() / ".config" / "dotfiles")
    parser.add_argument("--state-dir", type=Path, default=state_home / "arch-review")
    parser.add_argument("--date", default=dt.date.today().isoformat())
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--thinking", default="high")
    parser.add_argument("--timeout", type=int, default=2 * 60 * 60)
    parser.add_argument("--file-only", action="store_true",
                        help="reuse an existing report for --date and only file beads")
    parser.add_argument("--no-push", action="store_true", help="commit beads locally in the throwaway worktree only")
    parser.add_argument("--pi", default=os.environ.get("ARCH_REVIEW_PI", "pi"))
    parser.add_argument("--br", default=os.environ.get("ARCH_REVIEW_BR", "br"))
    parser.add_argument("--rsvg", default=os.environ.get("ARCH_REVIEW_RSVG", "rsvg-convert"))
    parser.add_argument("--notify", default=os.environ.get("ARCH_REVIEW_NOTIFY", "/usr/bin/osascript"))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        review(args)
    except Exception as error:  # noqa: BLE001 - every failure must reach Edmund.
        log = Path.home() / "Library" / "Logs" / "arch-review.err.log"
        notify(args, "Architecture review FAILED", f"{error} (see {display_path(log)})")
        print(f"arch-review failed: {error}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
