# NUC shipping and repair — Blood fixture candidate

This is a side-by-side candidate, **not** a deployment entrypoint. The existing
Python CLIs and Actions workflows remain unchanged. The Blood executable reads
JSON from stdin and emits a decision on stdout. Its only subprocess is the fixed
`nix-instantiate --store dummy:// --parse -` command on disposable source. It
cannot read a real receipt, contact GitHub, notify Incident Pi, or access a host. The
Python fixture driver supplies only local evidence and writes only to a fresh
throwaway directory under `build/`. A recorded `POST` or repair write is a line
in a fixture trace, not an external operation.

## Run the checks

```sh
cd prototypes/nuc-shipping-blood
~/.local/bin/blood check
~/.local/bin/blood test --engine native
~/.local/bin/blood lint *.blood
mkdir -p build
~/.local/bin/blood build -o build/nuc-shipping-fixture
PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/build" python3 -m unittest discover -v -p 'test_*fixture*.py'
```

The native tests exhaust bounded dispatch and repair state spaces and require
counterexamples for mutations that bypass a sync, reopen a dispatch after
restart, ignore a moved tip, assume rollback, restore early, or remember an
unverified repair. The fixture tests compare selected Python and Blood outputs,
including payloads and refusal text. They also cover the real local receipt and
journal boundary: process exit after a fake send, concurrent deliveries, and
failure syncing the receipt directory.

## Fixture CLI

`python3 fixture_cli.py shipping --receipt fixture request --sha SHA --thread THREAD`
uses the original request flags and consumes `{"receipt": {...}, "responses": {...}}`
from stdin. `--receipt fixture` is a required literal, never a path. `reconcile`
is read-only with respect to the transport. Transport replies can include
`latency` in virtual seconds keyed by `actor`, `main`, `dispatch`, or `pages`;
a 30 s timeout before the write is retryable, whereas a timed-out POST leaves
an uncertain claim for reconciliation only.

`python3 fixture_cli.py repair [--trace] propose|release|escalate|replay` consumes
a command-specific disposable JSON document. `propose` takes a trusted failed
`run`, matching `event`, and observation evidence; `notifications` supplies
scripted receipts. `release` takes the admitted proposal and a list of scripted
`events`; host proof must come through polling, not a directly supplied proof
event. `escalate` accepts only a scripted 202. `replay` models the historical
allowlisted probe's control flow without running shell or workflow code. A
notice retries only the exact unclaimed 503 response (15 virtual seconds, at
most eight retries); a lost response retains an unknown claim. Examples and
expected diagnostics are in `test_nuc_fixture_cli.py`.

## Try an offline skip

```sh
python3 fixture_driver.py <<'JSON'
{
  "receipt": {"schemaVersion": 2, "status": "active"},
  "deliveries": [
    {"command": "request", "request": {
      "sha": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "owner": "disposable-fixture", "no_deploy": true
    }}
  ]
}
JSON
```

`shipping.blood` and `shipping_fixture.blood` own authority, exact-SHA preflight,
claim and payload creation, replay, and paginated reconciliation. The adapter
holds an exclusive receipt lock and syncs the new file and directory before
recording the sole fake send. Reconciliation reads even when a request has
already been accepted but its run ID is not yet known. It never sends again.

`repair.blood`, `repair_evidence.blood`, and `service_admission.blood` independently
admit the allowlisted edits and interpret the observed job evidence.
`repair_release.blood` claims each fake operation once. Host readback has to
match the accepted child run ID and exact SHA. Failed service activation must
have rollback evidence for every job that could have activated before a source
restore can be claimed. Publishing a named repair requires verified activation
and unchanged source tip. See `test_fixture_driver.py` for full release fixture
transcripts, including lost responses and a subsequent exact readback.

For a scripted host check, send `DispatchAccepted` with a virtual `accepted_at`
(second count, not wall-clock time) and the child ID and expected SHA. Then
send `Poll` with `now` and an ordered list of `reads` (`read-run` and, on a
terminal run, `read-jobs`). An optional `seconds` per response simulates API
latency, while `interrupt_after` stops after a pending poll and its 10 s wait.
An accepted child keeps its original 660 s probe or 1,440 s service deadline
across deliveries. `ReconcileHost` can read a known child once after expiry;
it never resubmits. See `test_repair_poll_fixture.py` for the clock, timeout,
and incomplete evidence cases.

## Parity limits

- The fixture CLI is not a drop-in production replacement: it cannot take a
  live receipt path or write GitHub Actions environment or output files.
  Authenticated GitHub and OIDC/Incident Pi calls, workflow integration, and
  real host polling are not qualified. There is no historical network fetch;
  replay models fixed synthetic results from caller-supplied evidence. Public
  invocations use fresh temp roots; restart tests use the same disposable journal
  in separate processes.
- Service admission compares Nix parse output only after binding the proposal
  to the failed deployment and reconstructing the allowlisted edit. It returns
  the owner's bytes, not the parser's representation or the proposed text.
  The parser must be available on `PATH`; diagnostics suppress its output.
  Only synthetic source is exercised; no NUC configuration is evaluated.
  Some original-source formats remain stricter (for example, non-ASCII service
  names and unconventional timeout service declarations); parser equivalence
  applies to the proposal, not to source selection or authorization.
- The repair journal requires explicit activation or skip evidence, accepted
  child identity, and positive exact-source/commit readback. Missing or
  ambiguous evidence holds the transaction; no retry or automatic fallback.
  The fixture checks do not qualify real GitHub or host response shapes.
