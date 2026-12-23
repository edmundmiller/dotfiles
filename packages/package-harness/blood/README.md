# Opt-in Blood package harness

This is a side-by-side candidate. Production `pkg-list` and `pkg-check` remain
provided by `packages/package-harness/default.nix` and are not switched here.

The Nix output is `package-harness-blood`. It is compiled with the Blood
0.0.19 toolchain pinned in `prototypes/hey-blood/default.nix` and installs
`pkg-list-blood` and `pkg-check-blood` wrappers:

```sh
nix build .#package-harness-blood
./result/bin/pkg-list-blood
./result/bin/pkg-check-blood <unit>
```

All harness execution in the parity suite is against disposable local fixture
repositories. The actual wrapper differential suite is runnable with:

```sh
nix build .#checks.aarch64-darwin.package-harness-blood-tests
```

The source-level Blood tests can also be run from this directory:

```sh
blood check
blood test --show-output
blood lint
blood build -o /tmp/pkg-list-blood
```

## Current coverage and gaps

- `pkg-list-blood` is compared byte-for-byte with the Python oracle.
- Wrapper checks cover local-source clone/checkout, patch application under a
  declared directory, child stdout/stderr, child nonzero exit, missing,
  ambiguous and undeclared units, invalid JSON/schema/paths, and a missing
  check executable.
- Unit discovery, metadata validation and local fixture process behavior have
  native Blood tests. No real package metadata or external upstream is checked.
- Missing, ambiguous and undeclared unit diagnostics match the Python oracle.
  Fixed-schema errors (unknown keys or missing required keys) also match.
- Malformed JSON and invalid field/path-value diagnostics still differ from
  Python's detailed decoder/validation messages. Missing-executable diagnostics
  preserve exit status and command/cwd context but omit Python's operating-system
  error text.
- The Blood wrappers are opt-in and independently packaged. The production
  wrappers and default development shell still use the Python implementation.

The Nix wrapper parity test compares actual built wrappers on disposable local
repositories. It asserts exact parity where implemented and explicitly checks
status plus the remaining expected diagnostic differences elsewhere.
