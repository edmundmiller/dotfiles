#!/usr/bin/env python3
"""Find the coding agents that Rex panes lost in a restart, and resume picked ones.

The survey is read-only. For every terminal pane it reports the agent session the
pane last ran, taken from Rex's block snapshots when an older generation still
records the agent command, or else from the transcript whose start falls just
after the block's UUIDv7 creation time in the same directory. `--resume` relaunches
only the named panes, and only while their foreground process is a bare shell.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

SHELLS = {"zsh", "bash", "fish", "sh", "dash", "nu", "tcsh", "csh", "ksh", "login"}
AGENTS = {"pi", "claude", "codex"}
MATCH_WINDOW_SECONDS = 180
CLOCK_SKEW_SECONDS = 5
JSON_TEXT_LIMIT = 400
TABLE_TEXT_LIMIT = 60
# Cues in a final assistant message that the agent stopped with work outstanding.
PENDING_CUES = re.compile(
    r"NOT READY|\[\[(?:In progress|Pending|Blocked|Needs you|Decision|Partial)\]\]"
    r"|\bwill continue\b|\bcontinu(?:e|ing) automatically\b|\bstill running\b"
    r"|\bwaiting (?:on|for)\b|^\s*\**Left:\**",
    re.IGNORECASE | re.MULTILINE,
)


# --- identifiers and paths -------------------------------------------------


def bare_uuid(value):
    """Strip Rex's `block:` / `session:` prefixes."""
    return value.split(":", 1)[1] if ":" in value else value


def uuid7_time(value):
    """Creation time of a UUIDv7 as an aware datetime, or None for other UUIDs."""
    digits = bare_uuid(value).replace("-", "").lower()
    if len(digits) != 32 or not re.fullmatch(r"[0-9a-f]{32}", digits) or digits[12] != "7":
        return None
    return datetime.fromtimestamp(int(digits[:12], 16) / 1000, tz=timezone.utc)


def parse_time(value):
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 1e11 else value
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def iso(moment):
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if moment else None


def pi_session_dir(root, cwd):
    """Pi stores sessions under `--<cwd with / as ->--`."""
    return root / ("--" + cwd.strip("/").replace("/", "-") + "--")


def claude_project_dir(root, cwd):
    """Claude replaces every non-alphanumeric character of the cwd with `-`."""
    return root / re.sub(r"[^A-Za-z0-9]", "-", cwd)


def default_rex_state():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/rex"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "rex"


# --- Rex snapshots -----------------------------------------------------------


def parse_agent_command(argv):
    """Return (kind, session_id) for a recorded agent command, else None."""
    if not argv:
        return None
    kind = Path(argv[0]).name
    if kind not in AGENTS:
        return None
    flags = {"pi": ("--session",), "claude": ("--resume", "-r")}.get(kind, ())
    for index, arg in enumerate(argv[1:], start=1):
        for flag in flags:
            if arg == flag and index + 1 < len(argv):
                return kind, argv[index + 1]
            if arg.startswith(flag + "="):
                return kind, arg.split("=", 1)[1]
        if kind == "codex" and arg == "resume" and index + 1 < len(argv):
            return kind, argv[index + 1]
    return None


def snapshot_record(state_root, block_id):
    """Newest snapshot generation that still names an agent session.

    Rex rewrites the block state after a restart without the resume record, so
    newer generations can be emptier than older ones. Every server directory is
    searched because the server ID changes when Rex is reinstalled.
    """
    generations = []
    for block_dir in state_root.glob(f"servers/*/snapshot/blocks/{bare_uuid(block_id)}"):
        for gen_dir in block_dir.iterdir():
            if gen_dir.name.isdigit() and (gen_dir / "state.json").is_file():
                generations.append((int(gen_dir.name), gen_dir / "state.json"))
    cwd = None
    for generation, path in sorted(generations, reverse=True):
        try:
            state = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        cwd = cwd or state.get("process_cwd")
        resume = state.get("resume") or {}
        parsed = parse_agent_command(resume.get("command") or [])
        if parsed:
            return {
                "kind": parsed[0],
                "session_id": parsed[1],
                "command": resume["command"],
                "env": resume.get("env") or [],
                "cwd": resume.get("dir") or state.get("process_cwd"),
                "generation": generation,
                "time": iso(parse_time(resume.get("time"))),
            }, cwd
    return None, cwd


# --- transcripts -------------------------------------------------------------


def message_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def is_human_prompt(text):
    stripped = text.lstrip()
    return bool(stripped) and not stripped.startswith(("<", "Caveat:", "[Request interrupted"))


def read_jsonl(path):
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return
    with handle:
        for line in handle:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                yield entry


def pi_turns(path):
    """Yield (role, text, stop_reason, timestamp) for Pi message entries."""
    for entry in read_jsonl(path):
        if entry.get("type") != "message":
            continue
        message = entry.get("message") or {}
        role = message.get("role")
        if role in ("user", "assistant", "toolResult"):
            yield role, message_text(message.get("content")), message.get("stopReason"), entry.get("timestamp")


def claude_turns(path):
    """Yield (role, text, stop_reason, timestamp) for Claude's main conversation."""
    for entry in read_jsonl(path):
        if entry.get("type") not in ("user", "assistant") or entry.get("isSidechain") or entry.get("isMeta"):
            continue
        message = entry.get("message") or {}
        content = message.get("content")
        if entry["type"] == "user" and isinstance(content, list) and any(
            isinstance(part, dict) and part.get("type") == "tool_result" for part in content
        ):
            yield "toolResult", "", None, entry.get("timestamp")
        else:
            yield entry["type"], message_text(content), message.get("stop_reason"), entry.get("timestamp")


def unfinished(turns):
    """Decide from the final turn whether the agent stopped with work outstanding."""
    if not turns:
        return True, "transcript has no messages"
    role, text, stop, _ = turns[-1]
    if role == "toolResult":
        return True, "ended after a tool result, mid-turn"
    if role == "user":
        return True, "last prompt never got a reply"
    if stop not in (None, "stop", "end_turn"):
        return True, f"final assistant turn stopped with {stop}"
    final = text.strip()
    if final.splitlines() and final.splitlines()[-1].startswith("READY "):
        return False, "final line reports READY"
    if PENDING_CUES.search(final):
        return True, "final message reports pending work"
    if final.endswith("?"):
        return True, "final message asks a question"
    return False, "final message reads as complete"


def summarize(kind, path):
    turns = list(pi_turns(path) if kind == "pi" else claude_turns(path))
    first = next((text for role, text, _, _ in turns if role == "user" and is_human_prompt(text)), "")
    last = next((text for role, text, _, _ in reversed(turns) if role == "assistant" and text.strip()), "")
    stamps = [parse_time(stamp) for *_, stamp in turns]
    stamps = [stamp for stamp in stamps if stamp]
    activity = max(stamps) if stamps else datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    pending, reason = unfinished(turns)
    return {
        "transcript": str(path),
        "last_activity": iso(activity),
        "first_prompt": first.strip(),
        "last_assistant": last.strip(),
        "unfinished": pending,
        "unfinished_reason": reason,
    }


def find_transcript(kind, session_id, roots, cwd_hint):
    if kind == "pi":
        if cwd_hint:
            hits = sorted(pi_session_dir(roots["pi"], cwd_hint).glob(f"*_{session_id}.jsonl"))
            if hits:
                return hits[0]
        return next(iter(sorted(roots["pi"].glob(f"*/*_{session_id}.jsonl"))), None)
    if kind == "claude":
        if cwd_hint:
            hit = claude_project_dir(roots["claude"], cwd_hint) / f"{session_id}.jsonl"
            if hit.is_file():
                return hit
        return next(iter(sorted(roots["claude"].glob(f"*/{session_id}.jsonl"))), None)
    return None


def session_start(kind, path):
    """(session_id, start time, cwd) from a transcript's first entries."""
    if kind == "pi":
        for entry in read_jsonl(path):
            if entry.get("type") == "session":
                sid = entry.get("id") or path.stem.split("_")[-1]
                return sid, uuid7_time(sid) or parse_time(entry.get("timestamp")), entry.get("cwd")
            break
        return None
    for entry in read_jsonl(path):
        stamp = parse_time(entry.get("timestamp"))
        if stamp:
            return entry.get("sessionId") or path.stem, stamp, entry.get("cwd")
    return None


def window_candidates(block_time, cwds, roots):
    """Agent sessions started in `cwds` within the window after block creation."""
    low = block_time.timestamp() - CLOCK_SKEW_SECONDS
    high = block_time.timestamp() + MATCH_WINDOW_SECONDS
    found = {}
    for cwd in cwds:
        for kind, directory in (("pi", pi_session_dir(roots["pi"], cwd)), ("claude", claude_project_dir(roots["claude"], cwd))):
            if not directory.is_dir():
                continue
            for path in directory.glob("*.jsonl"):
                try:
                    if path.stat().st_mtime < low:
                        continue
                except OSError:
                    continue
                start = session_start(kind, path)
                if not start or not start[1] or not (low <= start[1].timestamp() <= high):
                    continue
                if start[2] and os.path.realpath(start[2]) != os.path.realpath(cwd):
                    continue
                found[start[0]] = {"kind": kind, "session_id": start[0], "path": path, "started": iso(start[1])}
    return sorted(found.values(), key=lambda item: item["started"])


# --- Rex CLI -----------------------------------------------------------------


def rex(*args):
    result = subprocess.run([os.environ.get("REX", "rex"), *args], text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"rex {' '.join(args)} exited {result.returncode}")
    return result.stdout


def rex_json(*args):
    return json.loads(rex(*args))


def foreground(session_id, block_id):
    try:
        info = rex_json("block", "call", "-s", session_id, "-b", bare_uuid(block_id), "process")
    except (RuntimeError, ValueError) as error:
        return {"name": None, "cwd": None, "error": str(error)}
    fg = info.get("foreground") or info.get("child") or {}
    return {"name": fg.get("name"), "argv0": fg.get("argv0"), "cwd": fg.get("cwd")}


def is_bare_shell(fg):
    name = (fg.get("name") or "").lstrip("-")
    return name in SHELLS


def list_panes():
    panes = []
    for session in rex_json("ls", "--json").get("sessions", []):
        sid = session["session_id"]
        blocks = rex_json("block", "ls", "-s", sid, "--json", "--short=false").get("blocks", [])
        for block in blocks:
            if not str(block.get("flavor", "")).startswith("com.superlogical.terminal"):
                continue
            panes.append(
                {
                    "session": session.get("label") or sid,
                    "session_id": sid,
                    "block": block["block_id"],
                    "block_label": block.get("label"),
                    "foreground": foreground(sid, block["block_id"]),
                }
            )
    return panes


# --- survey ------------------------------------------------------------------


def truncate(text, limit):
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def survey(roots, state_root):
    panes = list_panes()
    for pane in panes:
        record, snapshot_cwd = snapshot_record(state_root, pane["block"])
        pane["snapshot"] = record
        pane["cwd"] = (record or {}).get("cwd") or snapshot_cwd or pane["foreground"].get("cwd")
        pane["state"] = "bare-shell" if is_bare_shell(pane["foreground"]) else (
            "agent" if (pane["foreground"].get("name") or "") in AGENTS else "busy"
        )
    # Sessions already attached to a live agent pane are never offered again.
    claimed = {p["snapshot"]["session_id"] for p in panes if p["state"] == "agent" and p["snapshot"]}
    for pane in panes:
        pane["match"] = None
        if pane["state"] != "bare-shell":
            continue
        record = pane["snapshot"]
        if record and record["session_id"] not in claimed:
            match = {"source": "snapshot", "kind": record["kind"], "session_id": record["session_id"]}
            path = find_transcript(record["kind"], record["session_id"], roots, pane["cwd"])
        else:
            block_time = uuid7_time(pane["block"])
            cwds = list(dict.fromkeys(c for c in (pane["cwd"], pane["foreground"].get("cwd")) if c))
            candidates = [c for c in window_candidates(block_time, cwds, roots) if c["session_id"] not in claimed] if block_time else []
            if not candidates:
                pane["match"] = {"source": "none"}
                continue
            if len(candidates) > 1:
                pane["match"] = {
                    "source": "ambiguous",
                    "candidates": [
                        {"kind": c["kind"], "session_id": c["session_id"], "started": c["started"], **summarize(c["kind"], c["path"])}
                        for c in candidates
                    ],
                }
                continue
            match = {"source": "uuidv7", "kind": candidates[0]["kind"], "session_id": candidates[0]["session_id"]}
            path = candidates[0]["path"]
        if path:
            match.update(summarize(match["kind"], path))
        else:
            match["transcript"] = None
        pane["match"] = match
    return panes


def clip_survey(panes, limit):
    def clip(item):
        for key in ("first_prompt", "last_assistant"):
            if item.get(key):
                item[key] = truncate(item[key], limit)

    for pane in panes:
        match = pane.get("match") or {}
        clip(match)
        for candidate in match.get("candidates", []):
            clip(candidate)
    return panes


def short(block):
    return bare_uuid(block)[-6:]


def render_table(panes):
    header = ("SESSION", "BLOCK", "STATE", "AGENT", "SESSION ID", "MATCH", "LAST ACTIVE", "TODO", "CWD")
    rows, details = [], []
    for pane in panes:
        match = pane.get("match") or {}
        source = match.get("source", "-")
        agent = match.get("kind") or (pane["foreground"].get("name") if pane["state"] != "bare-shell" else "-")
        live = pane.get("snapshot") if pane["state"] == "agent" else None
        sid = match.get("session_id") or (live or {}).get("session_id") or (
            "%d candidates" % len(match["candidates"]) if source == "ambiguous" else "-"
        )
        todo = "-" if "unfinished" not in match else ("yes" if match["unfinished"] else "no")
        last = (match.get("last_activity") or "-")[:16].replace("T", " ")
        cwd = (pane.get("cwd") or "-").replace(str(Path.home()), "~")
        rows.append((pane["session"], short(pane["block"]), pane["state"], agent or "-", sid, source, last, todo, cwd))
        items = match.get("candidates") or ([match] if match.get("session_id") else [])
        for item in items:
            details.append(f"{short(pane['block'])} {item['kind']} {item['session_id']}")
            details.append(f"    first: {truncate(item.get('first_prompt') or '-', TABLE_TEXT_LIMIT * 2)}")
            details.append(f"    last:  {truncate(item.get('last_assistant') or '-', TABLE_TEXT_LIMIT * 2)}")
            if "unfinished" in item:
                details.append(f"    todo:  {'yes' if item['unfinished'] else 'no'} ({item['unfinished_reason']})")
    widths = [max(len(str(row[i])) for row in (header, *rows)) for i in range(len(header))]
    lines = ["  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(row)).rstrip() for row in (header, *rows)]
    if details:
        lines += ["", *details]
    lines += ["", "Resume picked panes with: rex-resume-agents --resume BLOCK [BLOCK=SESSION_ID ...]"]
    return "\n".join(lines)


# --- resume ------------------------------------------------------------------


def resolve_block(token, panes):
    key = bare_uuid(token).lower()
    hits = [p for p in panes if bare_uuid(p["block"]).lower() == key]
    if not hits and len(key) >= 6:
        hits = [p for p in panes if bare_uuid(p["block"]).lower().endswith(key) or bare_uuid(p["block"]).lower().startswith(key)]
    if len(hits) != 1:
        raise RuntimeError(f"{token}: {'no pane' if not hits else 'several panes'} match this block")
    return hits[0]


def resume_command(pane, kind, session_id):
    record = pane.get("snapshot")
    if record and record["session_id"] == session_id:
        argv, env = record["command"], record["env"]
    else:
        argv = {"pi": ["pi", "--session", session_id], "claude": ["claude", "--resume", session_id]}[kind]
        env = []
    command = shlex.join([*env, *argv]) if env else shlex.join(argv)
    cwd = pane.get("cwd")
    return f"cd {shlex.quote(cwd)} && {command}" if cwd else command


def plan_resume(picks, panes):
    plans = []
    for pick in picks:
        token, _, chosen = pick.partition("=")
        pane = resolve_block(token, panes)
        match = pane.get("match") or {}
        if pane["state"] != "bare-shell":
            raise RuntimeError(f"{token}: foreground is {pane['foreground'].get('name')}, not a bare shell")
        if chosen:
            options = match.get("candidates") or ([match] if match.get("session_id") else [])
            picked = [o for o in options if o["session_id"] == chosen]
            if not picked:
                raise RuntimeError(f"{token}: {chosen} is not a candidate for this pane")
            kind, session_id = picked[0]["kind"], chosen
        elif match.get("source") == "ambiguous":
            ids = ", ".join(c["session_id"] for c in match["candidates"])
            raise RuntimeError(f"{token}: ambiguous ({ids}); pick one with {token}=SESSION_ID")
        elif match.get("session_id"):
            kind, session_id = match["kind"], match["session_id"]
        else:
            raise RuntimeError(f"{token}: no agent session matched this pane")
        if kind not in ("pi", "claude") and not (pane.get("snapshot") or {}).get("session_id") == session_id:
            raise RuntimeError(f"{token}: no resume command known for {kind}")
        plans.append({"pane": pane, "kind": kind, "session_id": session_id, "command": resume_command(pane, kind, session_id)})
    return plans


def run_resume(plans, dry_run):
    results = []
    for plan in plans:
        pane = plan["pane"]
        result = {"session": pane["session"], "block": pane["block"], "kind": plan["kind"], "session_id": plan["session_id"], "command": plan["command"]}
        if not dry_run:
            # Re-check right before typing: the pane may have started something.
            if not is_bare_shell(foreground(pane["session_id"], pane["block"])):
                result["status"] = "skipped: pane is no longer a bare shell"
                results.append(result)
                continue
            rex("send", "-s", pane["session_id"], "-b", bare_uuid(pane["block"]), plan["command"])
            rex("send-key", "-s", pane["session_id"], "-b", bare_uuid(pane["block"]), "enter")
        result["status"] = "dry-run" if dry_run else "sent"
        results.append(result)
    return results


# --- entry point -------------------------------------------------------------


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="rex-resume-agents",
        description="Survey Rex panes for coding agents lost in a restart; resume only picked panes.",
    )
    parser.add_argument("--resume", nargs="+", metavar="BLOCK[=SESSION_ID]", help="relaunch these panes' agents (full ID or 6+ char prefix/suffix)")
    parser.add_argument("--dry-run", action="store_true", help="with --resume, print the commands without sending them")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", dest="fmt", action="store_const", const="json", help="JSON output (default when stdout is not a terminal)")
    output.add_argument("--table", dest="fmt", action="store_const", const="table", help="table output (default on a terminal)")
    parser.add_argument("--bare-only", action="store_true", help="list only panes whose foreground is a bare shell")
    parser.add_argument("--rex-state", type=Path, default=default_rex_state(), help="Rex state directory holding servers/*/snapshot")
    parser.add_argument("--pi-sessions", type=Path, default=Path(os.environ.get("PI_CODING_AGENT_DIR", Path.home() / ".pi/agent")) / "sessions")
    parser.add_argument("--claude-projects", type=Path, default=Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects")
    args = parser.parse_args(argv)
    fmt = args.fmt or ("table" if sys.stdout.isatty() else "json")
    roots = {"pi": args.pi_sessions, "claude": args.claude_projects}
    try:
        panes = survey(roots, args.rex_state)
        if args.resume:
            results = run_resume(plan_resume(args.resume, panes), args.dry_run)
            if fmt == "json":
                print(json.dumps({"resumed": results}, indent=2))
            else:
                for r in results:
                    print(f"{r['status']:<8} {r['session']} {short(r['block'])}: {r['command']}")
            return 0 if all(r["status"] in ("sent", "dry-run") for r in results) else 1
    except RuntimeError as error:
        print(f"rex-resume-agents: {error}", file=sys.stderr)
        return 1
    if args.bare_only:
        panes = [p for p in panes if p["state"] == "bare-shell"]
    if fmt == "json":
        print(json.dumps({"panes": clip_survey(panes, JSON_TEXT_LIMIT)}, indent=2, default=str))
    else:
        print(render_table(panes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
