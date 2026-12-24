#!/usr/bin/env python3
"""Offline CLI semantics backed by the Blood decision process and fixture-only I/O."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from fixture_driver import (
    FIXTURE_BINARY, RecordedTransport, blood_fixture_turn, run_repair_release_fixture,
    run_shipping_fixture, sync_fixture_receipt,
)
from repair_notice_fixture import run_notice_fixture


def fixture_cli_parser():
    parser = argparse.ArgumentParser(description="NUC candidate; consumes disposable JSON on stdin. No live transport.")
    groups = parser.add_subparsers(dest="group", required=True)
    shipping = groups.add_parser("shipping", help="Record or reconcile a fixture shipping request")
    shipping.add_argument("--receipt", required=True, choices=["fixture"], help="Use the disposable receipt from stdin; never a path")
    shipping_commands = shipping.add_subparsers(dest="command", required=True)
    request = shipping_commands.add_parser("request", help="Submit one exact-SHA request to the scripted transport")
    request.add_argument("--sha", required=True)
    request.add_argument("--thread", required=True)
    request.add_argument("--deployment-authority", default="")
    request.add_argument("--orb-pilot", action="store_true")
    request.add_argument("--recover-orb-pilot", action="store_true")
    request.add_argument("--ha-monitor", action="store_true")
    request.add_argument("--ha-reload", action="store_true", help="Retired; will be refused")
    request.add_argument("--preserve-ha", action="store_true")
    request.add_argument("--no-deploy", action="store_true")
    shipping_commands.add_parser("reconcile", help="Inspect one existing dispatch without another write")
    repair = groups.add_parser("repair", help="Use a scripted deployment failure and virtual clock")
    repair.add_argument("--trace", action="store_true", help="Emit structured fixture traces even on a continued hold")
    repair_commands = repair.add_subparsers(dest="command", required=True)
    for name, help_text in {
        "propose": "Classify, request and independently admit a fixture proposal",
        "release": "Drive a disposable release journal from scripted replies",
        "escalate": "Record one scripted escalation attempt",
        "replay": "Model only the allowlisted historical probe, without executing it",
    }.items():
        repair_commands.add_parser(name, help=help_text)
    return parser


def fixture_shipping_cli(root, args, fixture):
    request = {}
    if args.command == "request":
        request = {"sha": args.sha, "owner": args.thread, "authority": args.deployment_authority, "no_deploy": args.no_deploy,
                   "options": {"orb": args.orb_pilot, "recover": args.recover_orb_pilot, "monitor": args.ha_monitor,
                               "reload": args.ha_reload, "preserve": args.preserve_ha}}
    responses = fixture.get("responses", {})
    if responses.get("dispatch") == "exit-after-send":
        raise ValueError("Use the disposable crash test for exit-after-send")
    sync_fixture_receipt(root / "receipt.json", fixture["receipt"])
    return run_shipping_fixture(root, args.command, request, RecordedTransport(root, responses))


def fixture_repair_cli(root, command, fixture):
    request = fixture | {"command": command}
    plan = blood_fixture_turn("repair-command", request)
    action = plan["action"]
    if action == "refuse":
        return 1, {"signature": plan["signature"]}, plan["diagnostic"]
    if action == "dismiss":
        return 0, {"status": "dismissed", "diagnostic": plan["diagnostic"]}, ""
    if action == "release":
        events = fixture.get("events", [])
        allowed = {"Drive", "DispatchAccepted", "CommitReadback", "Poll", "ReconcileHost", "RecordReadback", "RestoreReadback"}
        if any(event.get("event") not in allowed for event in events):
            raise ValueError("Release CLI requires scripted polling for host proof")
        result = run_repair_release_fixture(root, {"admission": request | {"command": plan["admission"]}, "events": events})
        journal = result.get("journal", {})
        if journal.get("phase") == "Finished":
            if any(write["write"] == "RestoreSource" for write in result["writes"]):
                return 1, result, "Unverified generation or health; restored exact previous source"
            return 0, result, ""
        diagnostic = result.get("diagnostic") or next(
            (step["diagnostic"] for step in reversed(result.get("results", [])) if step["diagnostic"]),
            "Repair is pending; do not replay an ambiguous write",
        )
        return 1, result, diagnostic

    payload = {"action": action, "run": plan["run_id"], "attempt": plan["attempt"], "base": plan["sha"]}
    if action == "escalate" and plan["signature"]:
        payload["signature"] = plan["signature"]
    if action == "sandbox":
        payload["scope"] = {key: plan[key] for key in ("path", "source", "observation")}
    proposal, trace = run_notice_fixture(root, payload, fixture.get("notifications", []), fixture.get("now", 0))
    if action == "escalate":
        return 0, {"status": "escalation-accepted", "notice_trace": trace}, ""
    admitted = request | {"command": plan["admission"], "proposal": proposal}
    if action == "replay":
        replay = blood_fixture_turn("replay-probe-fixture", admitted | {"main": plan["sha"]})
        return (0 if replay["action"] == "replayed" else 1), replay | {"notice_trace": trace}, replay["diagnostic"]
    result = blood_fixture_turn("repair-fixture", admitted)
    if result["action"] != "admit":
        return 1, {"signature": plan["signature"], "notice_trace": trace}, result["diagnostic"]
    sync_fixture_receipt(root / "proposal.json", proposal)
    return 0, {"fix": proposal["fix"], "proposal": proposal, "notice_trace": trace, "signature": plan["signature"]}, ""


def main(argv=None):
    args = fixture_cli_parser().parse_args(argv)
    try:
        fixture = json.load(sys.stdin)
        if not isinstance(fixture, dict):
            raise ValueError("Expected a disposable JSON object on stdin")
        with tempfile.TemporaryDirectory(prefix="nuc-cli-", dir=FIXTURE_BINARY.parent) as temporary:
            root = Path(temporary)
            if args.group == "shipping":
                status, output, diagnostic = fixture_shipping_cli(root, args, fixture)
            else:
                status, output, diagnostic = fixture_repair_cli(root, args.command, fixture)
        if output is not None and (not status or getattr(args, "trace", False)):
            print(json.dumps(output, sort_keys=True))
        if diagnostic:
            print(diagnostic, file=sys.stderr)
        return status
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        prefix = "NUC shipping stopped" if args.group == "shipping" else "NUC repair stopped"
        print(f"{prefix}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
