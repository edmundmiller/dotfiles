# TinyType correction regressions

Run from this directory with Rust (edition 2024), Node and npm:

```sh
npm ci --prefix ../engine
npm --prefix ../engine run models
cargo test --locked
```

Use `cargo test --locked resume` to run one case. The four Tear properties
(`preview`, `resume`, `opener`, `window`) each run a passing control and the
original failing example. Tear stops at the first failure and explores generated
variants only once both examples pass. Cargo reports the known failures as
ordinary test failures until the app is fixed.

Each example runs the Rust host loop with the real Node/TinyFix worker.
The test build substitutes a scripted clock, focused field and UI for macOS.
One tick samples the insertion; four more ticks give one second of idle time.
The tests inspect replacement requests without applying edits to a real field.
