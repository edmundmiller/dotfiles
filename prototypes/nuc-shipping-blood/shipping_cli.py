#!/usr/bin/env python3
"""Unswitched Blood shipping adapter; accepts the legacy receipt and CLI flags."""
import argparse
import json
from pathlib import Path
import sys

from fixture_driver import run_shipping_receipt
from github_transport import GitHubTransport


def shipping_parser(parser):
    """Install the common legacy request and reconcile argument contract."""
    commands = parser.add_subparsers(dest="command", required=True)
    request = commands.add_parser("request", help="Submit one authorized exact-SHA request")
    request.add_argument("--sha", required=True)
    request.add_argument("--thread", required=True)
    request.add_argument("--deployment-authority", default="")
    for flag in ("orb-pilot", "recover-orb-pilot", "ha-monitor", "ha-reload", "preserve-ha", "no-deploy"):
        request.add_argument("--" + flag, action="store_true")
    commands.add_parser("reconcile", help="Identify a dispatch without submitting another")


def shipping_request(args):
    if args.command == "reconcile":
        return {}
    return {"sha": args.sha, "owner": args.thread, "authority": args.deployment_authority, "no_deploy": args.no_deploy,
            "options": {"orb": args.orb_pilot, "recover": args.recover_orb_pilot, "monitor": args.ha_monitor,
                        "reload": args.ha_reload, "preserve": args.preserve_ha}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", required=True, type=Path)
    shipping_parser(parser)
    args = parser.parse_args()
    try:
        path = args.receipt.expanduser().resolve(strict=True)
        code, output, diagnostic = run_shipping_receipt(path, args.command, shipping_request(args), GitHubTransport())
    except (OSError, ValueError) as error:
        print(f"NUC shipping stopped: {error}", file=sys.stderr)
        return 1
    if diagnostic:
        print(diagnostic, file=sys.stderr)
    if output is not None:
        print(json.dumps(output, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
