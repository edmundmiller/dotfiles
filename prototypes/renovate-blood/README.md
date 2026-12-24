# Renovate admission in Blood

This is a **side-by-side policy replay candidate**, not a production entrypoint.
The workflow still runs `scripts/renovate_admission.py`. The Blood `replay`
command reads one UTF-8 fixture and prints its verdict without a process
provider. The separate `observe-fixture-land` command runs only fixed,
read-only Git commands in disposable fixture repos. Neither command can
invoke GitHub, Bun, Nix, or a registry, modify a repository, or publish. A
fixture verdict is not evidence about a real candidate and must not be used
to authorize one.

## Run offline

From this directory, with the installed Blood 0.0.19 and the locked `verify`
test dependency already cached (the same lock as `prototypes/hey-blood`):

```sh
blood test
blood check
blood lint
mkdir -p build
blood build -o build/renovate-admission
python3 -B compare_admission.py
python3 -B git_fixture_admission.py
```

`compare_admission.py` runs the compiled CLI and the unchanged Python controller
against disposable observations with independent expected verdicts. The Python
side substitutes the clock, subprocess/network boundaries, and the generator;
its candidate publication code can only write an inert in-memory receipt.
`git_fixture_admission.py` is a separate end-to-end fixture runner. It makes
private SHA-1 Git repositories under `build/`, derives candidate and base IDs,
ancestry, modes, changed paths and refs with Git, and takes artifact and file
bytes from disk. It checks the dry-run pipeline against the unchanged Python
controller running in a different repo. Both paths use an inert network, clock,
generator and publication sink; fixture commits are setup data, not effects
of a replay verdict. The run verifies real commit identity and tests corrupted
manifest/lock bytes, swapped generator and publisher bytes, wrong parent,
extra paths and executable modes, a stale CI attempt, and main moving during
CI inspection. It also checks that reformatting an already copied lock is
rejected by Blood's exact artifact-byte check. Git hooks, transports, ambient
configuration, and package execution are disabled.

For landing, the harness passes only fake network and clock inputs to
`observe-fixture-land`. Blood itself reads HEAD and refs, parent and message,
changed paths, committed blob bytes and modes, checkout status, and the
publisher record from disk. Assertions for those fields in `network.json`
are ignored; the harness explicitly forges them against real negative fixtures.
The observer uses `/usr/bin/git` with a cleared environment, denied transports,
no optional locks or hooks, an exact fixture config, and no alternates. It is
intended only for the harness-owned, private, quiescent directory layout; the
marker is not a sandbox for someone else's or concurrently writable repo.

The existing `tests/test_renovate_admission.py` and `tests/test_candidate_ci.py`
remain independent Python integration suites with disposable local Git repos.

To produce a sample fixture and inspect a verdict:

```sh
python3 -B -c 'import compare_admission as c, json; print(json.dumps(c.fixtures()))' > build/example.json
build/renovate-admission replay select build/example.json
build/renovate-admission replay land build/example.json
```

## Evidence and outputs

All commands require the fixture discriminator `renovate-admission-fixture-v1`.
The example generator in `compare_admission.py` shows the logical format. The
manifest and parsed JSONC lock can be supplied as JSON values keyed by Git SHA.
The Git fixture runner instead supplies `manifest_bytes` and `lock_bytes`
from Git blobs and `utf8_bytes` from files on disk. Blood parses those bytes and
compares stage artifact bytes before normalization; raw evidence takes precedence
and cannot fall back to a logical value if invalid.
GitHub responses are keyed by exact endpoints; registry time maps are keyed by
encoded package name. CI observations distinguish initial and repeated reads
for both preflight and publication. Candidate refs, main refs at each gate,
parent identity, file kind and mode, and pinned generator output are separate
observations. Missing, malformed, or contradictory required observations hold.

| Replay            | Result                                                                   |
| ----------------- | ------------------------------------------------------------------------ |
| `select`          | A selection record or `selected: false`.                                 |
| `prepare`         | The expected logical bundle on stdout; no manifest or lock writes.       |
| `stage`           | The publisher record using the fixture's reported commit SHA; no commit. |
| `submit`          | A plan with `wouldPublish`, not `publishedRef`.                          |
| `land`            | A plan with `wouldPublish`, or `selected: false` for an unrelated event. |
| `check-generated` | No output on a byte match for the UTF-8 Nix fixture.                     |

Policy holds return status 1 and a `Renovate admission held:` diagnostic.
The bounded exact-CI model covers 64 states and 112 edges: all combinations
of wrong SHA, unsuccessful run, missing job, duplicate job, and a changed
attempt on reread. Conformance invokes the Blood decision function; mutations
that accept stale attempts or omit required jobs fail conformance.

## Parity limits

The local Git path tests the manual Bun types lane with UTF-8 files and the
strict-JSON subset of a Bun lock. The independent observation comparison
also tests both scheduled lanes. No live adapter is shipped: API, registry,
workflow artifacts, and the tools that generate lock/Nix output are still
fixtures. Blood collects local landing evidence; Python still constructs the fixture
repos and acquires observations for replayed preparation, staging, and
submission. The deterministic mid-CI main-move case still uses replayed
observations on the Blood side; the native observer rereads main and rejects
an already moved real fixture ref even when JSON claims it is current. The
Blood binary does not serialize bundles or Git commits in production. Full Bun JSONC parsing, real isolated tool execution, hosted
artifact transport, and the non-force push/post-push receipt and policy bypass
handling stay with Python. Network failures and races at an actual remote
write have not been exercised. The replay accepts RFC 3339 clock data,
compares JSON numbers by spelling, and rejects duplicate keys and invalid
identity types rather than mimicking Python coercions. Its CLI usage,
malformed-evidence diagnostics, and simulated write results intentionally differ.
