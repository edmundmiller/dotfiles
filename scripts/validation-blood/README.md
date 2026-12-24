# Blood validation candidate

`../validation.py` remains the production runner and independent
oracle for `hey check`, CI, and package publication. This package is opt-in and
is not a required check or a source of production validation receipts.

Build and compare with the installed Blood 0.0.19 compiler, from the repository
root. `verify` is a test-only dependency pinned in `package.lock`.

```sh
(cd scripts/validation-blood && mkdir -p build && \
  TMPDIR="$PWD/build" ~/.local/bin/blood test && \
  ~/.local/bin/blood check && ~/.local/bin/blood lint && \
  ~/.local/bin/blood build -o build/validation && python3 -B compare.py)
scripts/validation-blood/build/validation --plan scripts/validation-blood
```

Run the binary from inside the source repository. The candidate finds the root
from the current Git checkout; the Python entrypoint instead locates its own
source file. Without `--plan`, the candidate actually runs the selected tools
in a temporary snapshot. `--hygiene` is a source-read-only advisory path and
never runs blocking validation. Use `compare.py` for a no-publication, local
execution trial: it runs both programs against the same temporary repository
histories and fixture toolchain, compares arguments, diagnostics (other than
elapsed times), and exit codes, and checks the real repository's plan against
Python. The independent repository suites remain unchanged.

## Evidence and remaining limits

- Selection covers branch changes, staged/unstaged/untracked files, renames,
  scoped paths, shared inputs, reverse package dependencies, CI fallbacks, and
  separate platform checks. `verify` checks 17 selection states / 16 edges and
  detects dropped deferred checks, promoted CI fallback builds, and host docs
  scheduling a VM. The snapshot/run/final-source gate checks 9 states / 8
  edges and detects unmatched-copy, premature-publication, and masked-failure
  mutations. These are bounded decision checks, not proofs of OS effects.
- The execution fixtures compare batched Nix argv, hook and package cwd,
  cache record routing, Git hook environment cleanup, failure aggregation,
  dependency short-circuiting, missing tools, and source/snapshot mutations.
  One intentional ordering difference: Blood does not report `PASS` or call
  the optional cache writer until the final source fingerprint matches. Python
  can report a stale result after both side effects have already happened.
- Observed on Apple Silicon macOS: native build and tests, differential fixture
  execution (including Darwin argv), and matching scoped runs of `hey check`
  and the Blood binary with real hooks. The two direct validators also returned
  matching plans and passed the real `checks.aarch64-darwin.hex-words` Nix check
  for `--base-ref 3afc3a840ae57854f8dac447a0350cbc00815a0a tests/test_hex_words.py`,
  with offline Nix, local builds, and no cache writer. Linux/VM execution, full
  native package builds, and live CI/cache publication were not validated.
- Do not switch the entrypoint on this evidence. Blood 0.0.19's process API
  returns lossy text by default. The candidate captures raw Git path output
  and decodes it strictly: a literal U+FFFD is supported, while malformed path
  bytes or arguments are rejected instead of being rewritten. JSON plan comparison
  is semantic, not byte-for-byte. The parser does not promise every argparse
  error/repr corner case; malformed JSON diagnostics and rare filesystem errors
  differ. Snapshots preserve regular-file permissions (without special mode
  bits) and modification time, but do not claim full `copy2` metadata parity
  (access times and extended attributes).
