---
name: reporting-script-progress
description: Adds opt-in Rex tab progress when writing or extending long-running CLI scripts, including batch conversions, scans, benchmarks and test runners. Use even when the request omits Rex. Skip quick commands, daemons and CI-only jobs.
---

# Report long-running script progress in Rex

Give finite jobs people run from a terminal a `--rex` flag. Keep the default synchronous. Document that the launching shell gets the tab launch result, so automation that needs the job's exit code must omit the flag.

For Python scripts beside `scripts/rex_status.py` in dotfiles, read its example and use `sys.exit(run_cli(parser, "scan", run))` instead of parsing arguments twice. Have `run(args, progress)` return the exit code. See `scripts/run_validation_tests.py` for parallel work. In other projects, follow the same behavior in the project's language without depending on a dotfiles checkout at runtime.

- Launch only with `--rex`, a nonempty `REX_SESSION` or `REX_BLOCK`, and `rex` on PATH. Otherwise run inline. Pass `rex window new NAME --focus=false --keep-open --cwd DIR -- COMMAND ...` as an argument vector. Preserve the interpreter, script path and arguments. Replace the launch flag with a private status flag so the child runs once. Surface launch failures without retrying the job inline.
- Only the child writes [OSC 7501](https://www.superlogical.com/rex/docs/build/program-status) to terminal stderr. Flush `ESC ]7501;state=working:app=scan:msg=BASE64:progress=40 ST` with actual escape and terminator bytes. Use a fixed app name and base64-encode a short UTF-8 message without secrets or raw command lines.
- Count completed items, not queued work. Omit percentages when the total is unknown or zero. Report `done` on success, `error` on nonzero exit or exception, and `idle` on Ctrl+C. Preserve the original exit or interrupt.

Exercise the normal and missing-Rex paths with captured output. Use a stub `rex` and a pseudo-terminal to check one launch, arguments with spaces, intermediate progress, failure and interruption. Keep escape sequences out of stdout and redirected logs.
