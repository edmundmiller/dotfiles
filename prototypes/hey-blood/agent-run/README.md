# Blood agent-run candidate

`agent-run-blood` handles `start`, `adopt`, `checkpoint`, `complete`, and
`sweep`. The package installs it beside `agent-run`; the latter and
[`bin/agent-run`](../../../bin/agent-run) still run the Python implementation.
No launcher, freshness, or bootstrap paths select the candidate.

The candidate uses the same state root and repository hash, and reads and
writes schema 1 and 2 receipts. A v1 checkpoint upgrades the schema; a v1
completion does not. Reported authority is retained as receipt provenance,
not used as permission to land or publish code. Like Python, the only VCS
mutation is an explicitly requested jj workspace; Git-only repositories and
Git worktrees refuse that option. Neither implementation fetches remotes.

The native writer atomically replaces a private receipt, preserving an
existing file's permission bits. Unknown JSON fields survive closeout. Sweep
counts malformed records, including wrong structural types, while continuing
past them. Receipt/evidence reads are limited to regular UTF-8 JSON files up to
16 MiB. Sweep does not traverse linked directories or follow linked JSON
entries; explicit receipt and evidence paths still resolve symlinks.

## Local checks

From the checkout root, with Blood 0.0.19, Git, jj, and Python on hand:

```sh
scratch="$PWD/prototypes/hey-blood/.blood/agent-run-dev"
mkdir -p "$scratch"
export TMPDIR="$scratch"
BLOOD="$HOME/.local/bin/blood" prototypes/hey-blood/build-agent-run "$scratch/agent-run-blood"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_agent_run
PYTHONDONTWRITEBYTECODE=1 python3 prototypes/hey-blood/verify-agent-run.py "$scratch/agent-run-blood"
```

The build runs the native tests (including the bounded receipt decision model
and three negative controls), check, lint, then builds only this executable.
With `HEY_VERIFY_SOURCE` set to the package's pinned verify source, the build
uses the vendored copy instead of resolving the lock through Git. The Python
comparison checks interoperability, return codes, diagnostics, malformed
record handling, and runs the unchanged receipt tests against the binary.

## Remaining compatibility gaps

The candidate is not the production entrypoint. The regression suite compares
all six default-width help screens, representative parser errors and read
failures, and stdout plus persisted bytes for closeout (excluding the clock).
The candidate does not reflow help for `COLUMNS` changes. It accepts ASCII
decimal options within signed 64-bit range, not Python’s arbitrary-size ints
or Unicode decimal digits. Sweep uses Blood’s RFC 3339 parser and nanosecond
clock range, a subset of Python’s `datetime.fromisoformat`.

Invalid root JSON shapes and invalid UTF-8 produce a clean refusal rather than
a Python traceback. Uncommon JSON/OS diagnostics can differ; nonstandard JSON
such as `NaN` is rejected and valid number lexemes are preserved rather than
rounded and reformatted as Python floats. Linux package/runtime parity has
not been verified.
