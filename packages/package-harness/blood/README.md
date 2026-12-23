# Blood package harness

The production `pkg-list`, `pkg-check`, and `pkg-audit` wrappers are now backed
by the Blood implementation in `packages/package-harness/default.nix`. The
Python implementation remains the independent parity oracle and the original
unit-test target. A side-by-side Nix output is retained as `package-harness-blood`.

The pinned Blood 0.0.19 toolchain comes from `prototypes/hey-blood/default.nix`.
The side-by-side output installs `pkg-list-blood`, `pkg-check-blood`, and
`pkg-audit-blood`:

```sh
nix build .#package-harness-blood
./result/bin/pkg-list-blood
./result/bin/pkg-check-blood <unit>
./result/bin/pkg-audit-blood --help
```

Production wrappers retain the established `pkg-list`, `pkg-check`, and
`pkg-audit` names and are `writeShellApplication` programs. `pkg-list` and
`pkg-audit` do not need Python at runtime. `pkg-check` keeps the existing
`bun`, `git`, and Python runtime tools for package-specific checks declared in
`package-harness.json`; Blood itself is compiled into the wrapper app.

All harness execution in the differential suite is against disposable local
fixture repositories. It compares the actual built wrappers with the Python
oracle:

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

## Coverage

- Exact `pkg-list` output, root/type discovery and stale `$PWD` behavior.
- `pkg-check` fixture clone/checkout, nested patch paths, applying patches under
  the declared directory, and running child commands with matching stdout,
  stderr, exit statuses, missing-command diagnostics, and pre-effect refusal
  of directory metadata/patch paths.
- Schema, malformed JSON, source/ref, patch list, check list, directory,
  traversal, missing patch, and patch containment diagnostics against Python.
- `pkg-audit` `--help`, options before and after the target, repeated
  `--expect-stable`, both legacy and current `nix derivation show` JSON shapes,
  stable/changed output paths, and failed Nix subprocess status/diagnostics.
- Native Blood tests cover discovery, metadata handling, and local fixture
  process behavior. No real package metadata, external upstream, or arbitrary
  harness is executed by the tests.
