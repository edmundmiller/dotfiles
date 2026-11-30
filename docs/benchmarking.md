---
purpose: Measure dotfiles command latency and enforce explicit speed expectations.
applies_to: Opt-in local command benchmarks on Linux and macOS.
entrypoint: hey bench list
verification: python3 -m unittest tests/test_bench.py tests/test_mise_tasks.py
update_when: Benchmark commands, measurement boundaries, or baseline policy change.
---

# Dotfiles benchmarks

Use `hey bench` for command wall-clock latency. Keep `hey zbench` for first
prompt, input lag, and other interactive Zsh measurements. A process startup
timer cannot replace those measurements.

If the installed `hey` predates the mise dispatcher, use `mise run bench`
in place of `hey bench`. No host rebuild is needed to run these tasks.

```sh
hey bench list
hey bench run
hey bench save
hey bench check
hey bench run git-status --runs 30 --warmups 3
hey bench run nix-shell
```

`save` records a baseline under `benchmarks/baselines/<hostname>.json`.
Review it before committing it. `check` rejects a median increase over 20% by
default. Use `--max-regression 10` for a tighter comparison. Compare runs on the
same machine, with similar background load and checkout contents. A baseline
from a different host, OS, architecture, or command is rejected.

Add cases in `benchmarks/cases.toml`. Each command is an argument array, runs
from the checkout root, and must exit zero. There is no implicit shell. For
shell syntax, explicitly use an interpreter such as `["bash", "-c", "..."]`.
Commands inherit your environment and permissions. Never put credentials in
arguments. This runner is not a sandbox.

```toml
[cases.my-command]
description = "Describe the operation and what counts as ready"
command = ["my-command", "--some-option"]
budget_ms = 100
timeout_s = 30
default = false
```

The 100 ms budget above is an example, not a dotfiles target. Set `budget_ms`
when you have decided what latency is acceptable. Budgets constrain the median,
not every sample. `check` can enforce a budget without a baseline, and enforces
both when a matching baseline exists. `run` reports violations without failing;
`check` fails on violations. `save` refuses to replace a baseline when any case
fails or exceeds its budget. Command errors and timeouts always fail.

Only Git status and mise discovery run by default. jj requires a jj checkout.
Nix shell entry is explicit because it may download or build dependencies and
execute the dev shell's hooks. Benchmarks do not run during ordinary CI.
The runner's correctness tests do.

## Read the measurements

Each case runs sequentially. The runner records the first observation, performs
two additional warmups, then collects ten samples. Reports retain every measured
sample, the median, and the range. Timings include process startup and waiting
for exit, but exclude the runner's own startup and metadata collection.
They measure commands, not sub-millisecond functions inside them.

Existing caches remain intact. The first observation is not a cold start.
Machine details, load, revision, and dirty state accompany the samples. Command
output is discarded, but reports contain the configured argument arrays. Use
`--output PATH` to retain a run report or `--baseline PATH` for a disposable
comparison. No reports are written by a plain `run`.

For a new optimization, define equivalent readiness first. A command returning
zero is necessary but may not prove that a workspace or app is usable. Include
a representative readiness assertion in the measured command when appropriate.
Keep fixture creation and cleanup explicit. Do not add workspace creation,
dependency installs, or destructive commands to the default cases.

Run baseline and candidate under comparable conditions. Alternate their order
when caches or load may bias results. The runner does not orchestrate paired
experiments or clear caches. Do not treat a component sum as a directly measured
end-to-end duration, and do not accept a one-run improvement as evidence.
