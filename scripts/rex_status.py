"""Opt-in Rex tabs for argparse scripts (https://rednafi.com/misc/script-status-rex/).

    def run(args, progress):
        for i, item in enumerate(args.items, 1):
            process(item)
            progress(i, len(args.items), f"Processed {i} items")
        return 0

    sys.exit(run_cli(parser, "my-script", run))

Use a fixed app name and short, non-sensitive messages. Only the tab reports
progress; the launching shell gets the Rex CLI's exit code.
"""

import argparse
import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run_cli(parser, app, run):
    parser.add_argument("--rex", action="store_true", help="run in a background Rex tab with progress")
    parser.add_argument("--rex-status", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    in_rex = os.getenv("REX_SESSION") or os.getenv("REX_BLOCK")
    if args.rex and not args.rex_status and in_rex and shutil.which("rex"):
        argv = sys.argv[1:]
        end = argv.index("--") if "--" in argv else len(argv)
        argv[:end] = [arg for arg in argv[:end] if arg != "--rex"]
        return subprocess.call([
            "rex", "window", "new", app, "--focus=false", "--keep-open", "--cwd", os.getcwd(),
            "--", sys.executable, str(Path(sys.argv[0]).resolve()), "--rex-status", *argv,
        ])

    if not (args.rex_status and in_rex and sys.stderr.isatty()):
        return run(args, lambda completed, total, message: None)

    def report(state, message, percent=None):
        text = base64.b64encode(message.encode()).decode()
        fields = f"state={state}:app={app}:msg={text}"
        if percent is not None:
            fields += f":progress={percent}"
        print(f"\033]7501;{fields}\033\\", end="", file=sys.stderr, flush=True)

    def progress(completed, total, message):
        report("working", message, 100 * completed // total)

    try:
        report("working", "Starting", 0)
        code = run(args, progress)
    except KeyboardInterrupt:
        report("idle", "Interrupted")
        raise
    except (Exception, SystemExit) as error:
        report("error", type(error).__name__)
        raise
    if code:
        report("error", f"Failed with exit {code}")
    else:
        report("done", "Finished", 100)
    return code
