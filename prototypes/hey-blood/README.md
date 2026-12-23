# Blood CLI candidate

In this worktree, `#hey` selects Blood. The unchanged shell entrypoints build
that package and mise still discovers tasks and aliases. Use help only for
trials: other invocations can perform real host operations. Nothing here
requires installation, activation or changing the shell's PATH.

```sh
out=$(nix build --no-link --print-out-paths .#hey)
"$out/bin/hey-task" search --help
"$out/bin/hey-task-prepare" agents:prepare --help
HEY_FRESHNESS=0 bin/hey help search
bin/hey-task search --help
nix build --no-link .#checks.aarch64-darwin.{hey-native,hey-mise-tests}
```

The dispatcher still runs the existing isolated Python freshness advisory;
agent-run and other external workers keep their original interpreters. Bend
is not required to build or run the candidate. Its original derivation and
Python regression suite remain a separate `hey-bend-reference` check.

The standalone expression reads the checkout's locked nixpkgs input. It pins
Blood 0.0.19 and its matching standard library from the same release archive.
The compiler is a build dependency only. Use a disposable project or help
commands for trials: the dispatcher runs real tasks with normal privileges.

## Run the Blood tests

The Nix build runs both suites. For local iteration with Blood 0.0.19, Clang
Git, Python and GNU coreutils, from the dotfiles root:

```sh
(cd prototypes/hey-blood && blood pkg fetch && blood test)
out=$(mktemp -d)
bash prototypes/hey-blood/build "$out/bin" /unused/mise all
```

The first command checks policies and bounded models. The second builds the
controllers, then runs the separate `acceptance/` package against those binaries
with temporary directories, fake host tools and local-only Git remotes. Keep the Python suites
as comparison tests until each scenario has equivalent Blood coverage.
Neither a model verdict nor a passing fixture proves real host effects.

## Compare against Bend

With Blood 0.0.19, Bend 2.0.40, Clang and Python on PATH:

```sh
# With a prior Bend package and a candidate output, compare exit status,
# complete help output and exact argv against a PATH containing only fixtures.
bash prototypes/hey-blood/compare-arguments "$bend_out/libexec/hey" "$out/libexec/hey"
python3 -B packages/hey/test_hey.py
HEY_TEST_DISPATCH_BUILD="$PWD/prototypes/hey-blood/build" python3 -B packages/hey/test_hey.py
```

Both commands build against temporary mise fixtures, including executables with
unusual path bytes. The Blood build runs `blood test`, `check` and `lint` in a
fresh directory before emitting a static library and its C header.

A standalone Blood `main` lost inherited ignored SIGBUS and SIGSEGV dispositions
in the signal probes. With a C entry point and a Blood export the probes pass on
Apple Silicon. Blood writes an index for each output word; C checks the indices,
uses the original argv bytes, runs the advisory and calls `execv` on the pinned
path. No PATH lookup or environment reconstruction is involved.

## Evidence and limits

The routing model requires `Proved` for seven laws over 145 states and 144
edges (nine first-word cases, lengths 0–16, opaque tail indices). It rejects
mutations to listing, help insertion and operand order. The activation model
requires exploration and controller conformance over 20 reachable states and
25 edges including confirmed release and cleanup failure, and detects bypassing the resolved-output check. These are finite
proofs, not symbolic results for unbounded inputs or proofs of syscall effects.
The OS tests use disposable fixtures; no real activation is exercised.
Apple Silicon macOS was exercised. Linux, including the 1 GiB limit test,
still needs execution on a Linux builder.

## Controller measurements

Run `bash prototypes/hey-blood/compare` on macOS with the tools above plus
Perl and hyperfine. It copies the sources, compiles the Bend task controller
and the Blood shared controller library plus one task link, changes one help
string, recompiles, verifies both outputs and times a search against fake Nix.
Dependencies are already fetched. The fresh directory is not a cold machine
cache. This excludes proofs, Nix evaluation, testing and other executable links.

| Apple Silicon, one build per case |        Bend 2.0.40 |     Blood 0.0.19 |
| --------------------------------- | -----------------: | ---------------: |
| Fresh directory, wall / peak RSS  | 18.72 s / 1421 MiB | 1.36 s / 577 MiB |
| Edited help, wall / peak RSS      | 18.56 s / 1405 MiB | 1.27 s / 245 MiB |
| Linked task bytes                 |          2,060,648 |        1,137,384 |
| Search mean ± SD, 35 runs         |       6.1 ± 0.9 ms |     5.5 ± 0.7 ms |

Compilation was substantially cheaper in this sample. The invocation timings
overlap; don't assume a runtime speedup. An earlier dispatcher-only sample
favored Bend (0.99 vs 2.10 s build). Blood shares about 1,884 controller and
routing lines across six binaries, plus 491 lines of C and shared headers.
The 5,396 baseline Bend lines include proof code, so these are not comparable
production-only counts. Maintaining explicit argument parsing and FFI boundaries
is a tradeoff against the Bend CLI schema and generated runtime.
