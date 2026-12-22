# Blood CLI candidate

This builds the dispatcher and six task controllers without replacing `bin/hey`.
The dispatcher still discovers the checkout's mise tasks, which can invoke the
installed controllers. Test the candidate binaries directly for now. The
freshness advisory remains Python. From the dotfiles root:

```sh
out=$(nix build --impure --no-link --print-out-paths -f prototypes/hey-blood)
"$out/bin/hey-task" search --help
"$out/bin/hey-task-prepare" agents:prepare --help
```

The standalone expression reads the checkout's locked nixpkgs input. It pins
Blood 0.0.19 and its matching standard library from the same release archive.
The compiler is a build dependency only. Use a disposable project or help
commands for trials: the dispatcher runs real tasks with normal privileges.

## Run the Blood tests

The Nix build runs both suites. For local iteration with Blood 0.0.19, Clang
and GNU coreutils, from the dotfiles root:

```sh
(cd prototypes/hey-blood && blood pkg fetch && blood test)
out=$(mktemp -d)
bash prototypes/hey-blood/build "$out/bin" /unused/mise all
```

The first command checks policies and bounded models. The second builds the
controllers, then runs the separate `acceptance/` package against those binaries
with temporary directories and a fixture-only PATH. Keep the Python suites
as comparison tests until each scenario has equivalent Blood coverage.
Neither a model verdict nor a passing fixture proves real host effects.

## Compare against Bend

With Blood 0.0.19, Bend 2.0.40, Clang and Python on PATH:

```sh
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

## Decision

Keep Bend as the default. The prototype passes the macOS dispatcher corpus but
still needs C, does not replace the Bend routing proofs, and has not run the
Linux-only address-space test. The small dispatcher does not exercise the large
Bend task modules that motivated the compile-cost investigation. Measure those
separately before extrapolating any speed or memory claim.
