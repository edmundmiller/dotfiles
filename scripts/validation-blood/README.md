# Blood validation

`hey check` and `bin/qa-changed` build the native runner from the local
checkout (including unstaged source and recipe edits). The launcher binds the
checkout explicitly, does not discover it from the caller's directory, and
never falls back after a failed build. `scripts/validation.py` remains the
independent oracle and the required CI gate. CI only shadows portable plans
on Linux; it does not run or publish results from Blood.

One-line local rollback for both commands:

```sh
export HEY_VALIDATION_RUNNER=python
```

Build the runner or run its independent parity checks:

```sh
nix build --no-link .#validation-blood
nix build --no-link .#checks.aarch64-darwin.validation-blood
# On an x86_64-linux builder:
nix build --no-link .#checks.x86_64-linux.validation-blood
```

The Nix check runs Blood's native tests, the Python differential suite, and
existing planner scenarios and launcher fixtures against the packaged binary. For direct invocation
of the store binary, set `DOTFILES_VALIDATION_ROOT` to an absolute Git root.
For a local `scripts/validation-blood/build/validation` binary, the build
location identifies the checkout. `--plan` only reads source and Git state;
`--hygiene` is advisory. Other modes actually run checks on a snapshot.

## Parity and safety boundaries

- Native argument parsing targets nixpkgs' Python 3.14.6. For example,
  `--help --pack=2` prints help; Python 3.11 instead rejects the ambiguity.
  `compare.py` runs these mixed-invalid precedence cases only on Python 3.14;
  well-formed invocations are compared on either version. JSON comparison is
  semantic. Exact wording of unusual OS/manifest errors is not guaranteed.
- A literal U+FFFD survives Git selection and snapshot copying. Non-UTF-8 Git
  paths or CLI arguments are rejected with a diagnostic before checks run;
  Python can represent these via surrogate escapes.
- The snapshot copies ordinary permissions and nanosecond times, Darwin file
  flags, and Linux xattrs under CPython's ignored-errno rules. Darwin CPython
  has no `os.listxattr`; Darwin xattrs are not copied. These operations use a
  C shim, not Python. Safe relative and dangling links are retained, and
  absolute or escaping links are rejected, as in Python.
- Selected symlink loops, non-directory parents, and special files fail with
  a path in the diagnostic; unrelated odd entries are omitted from the
  snapshot. Special permission bits are stripped with one stderr note. The
  source index, source bytes, and source mode are not edited.
- Success and optional cache saving happen only after the final source
  fingerprint matches. The existing cache writer protocol is retained when
  `CI_CHECK_CACHE_DIR` is explicitly set. Ordinary Blood planning and snapshot
  execution do not require Python; selected tools may still require it.
- The check inventory test compares Python and Blood rules, including order
  and patterns. Bounded verification checks selection (17 states, 16 edges)
  and copy/check/final-source decisions (9 states, 8 edges); it detects six
  planted faults but does not prove OS effects.

## Darwin startup

Measured end to end with `hey check --plan --base-ref HEAD __validation_benchmark_no_change__`
with offline, local-only Nix. Both runners returned the same empty plan.

| Scenario                                   |          Python |           Blood |
| ------------------------------------------ | --------------: | --------------: |
| First invocation, package already built    |          0.48 s |          0.94 s |
| Warm (15 runs, mean ± standard deviation)  | 0.207 ± 0.028 s | 0.676 ± 0.279 s |
| First invocation requiring a local rebuild |        No build |         41.65 s |

The cold build used a temporary comment to make the runner source new without
changing behavior. The warm result includes the Nix lookup; this cutover does
not improve startup latency. The 100-commit replay compares portable, Darwin,
hosts-VM and services-VM plans, not live Linux/VM effects. A real scoped
`checks.aarch64-darwin.hex-words` run passed with the native snapshot on Darwin.
