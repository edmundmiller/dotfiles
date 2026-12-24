---
purpose: Measure dotfiles command latency and enforce explicit speed expectations.
applies_to: Opt-in local command benchmarks on Linux and macOS.
entrypoint: hey bench list
verification: python3 -m unittest tests/test_bench.py tests/test_mise_tasks.py
update_when: Benchmark commands, measurement boundaries, or baseline policy change.
---

# Dotfiles benchmarks

Use `hey bench` for command wall-clock latency and named latency metrics.
Interactive shell readiness uses `zsh-bench`, never `time zsh -lic exit`.
The existing `hey zbench` commands and baselines remain independent.
If installed `hey` predates the mise dispatcher, use `mise run bench` instead.
No host rebuild is needed.

```sh
hey bench list
hey bench run
hey bench save
hey bench check
hey bench run git-status --runs 30 --warmups 3
hey bench check shell-readiness
hey bench run mise-env rex-list --runs 30
hey bench run rex-open rex-new --runs 30
hey bench run nix-shell
```

Use `hey bench run --rex` or `python3 scripts/run_validation_tests.py --rex tests/test_bench.py`
to follow progress in an unfocused Rex tab. The tab stays open with the result.
The shell reports whether Rex opened the tab, so omit `--rex` when gating other
commands on success. Outside Rex both commands run inline. For another Python
script, reuse [the argparse snippet](../scripts/rex_status.py).

## Cases and budgets

| Case              | Budget                                                                 | Measurement boundary                                                                                  |
| ----------------- | ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `git-status`      | 25 ms median                                                           | `git status --porcelain`, including untracked files in this checkout                                  |
| `mise-tasks`      | 50 ms median                                                           | Discovery of this checkout's task catalog                                                             |
| `shell-readiness` | Prompt 50 ms, first command 150 ms, command lag 10 ms, input lag 10 ms | Reported interactive latencies from `zsh-bench --iters 4`                                             |
| `jj-prompt`       | 100 ms median                                                          | Execute the repository's real `jj_status` function, excluding shell startup and configuration loading |
| `nix-shell`       | 2,000 ms median                                                        | Default dev-shell entry through successful `true` exit, with dependencies already realized            |
| `jj-status`       | Baseline comparison only                                               | Original standalone `jj status` case, requires a jj checkout                                          |
| `bend-hey-task`   | Peak 8,192 MiB, plus baseline wall-clock                               | Bend compiles `packages/hey/task-main.bend` to C; exclusive, three samples, no warmups                |

Only Git status and mise discovery run by default. These are initial targets,
not claims about current performance. The shell case preserves the existing
`zbench` prompt and command limits, which are stricter than the initially
proposed 100/250 ms limits. Its 10 ms input target is stricter than `zbench`'s
existing 20 ms threshold. No existing `zbench` policy changes.

Shell readiness runs once for the separate first observation and once for the
measured sample, each with four internal iterations. It has no additional
warmups. Its process duration is informational; budgets and baseline regressions
use the reported latency metrics, not the duration of the whole benchmark.
Missing, duplicate, negative, or nonfinite metrics fail the case.

Run `jj-prompt` only against an existing disposable, representative jj checkout.
The real function snapshots working-copy changes. Do not point it at valuable
uncommitted work. It does not initialize a repository. Keep the fixture path,
contents, and history the same across comparisons.

```sh
BENCH_JJ_REPO=/absolute/path/to/disposable-jj-checkout hey bench run jj-prompt
```

Nix shell entry is explicit because it may download or build dependencies and
execute shell hooks. Prepare dependencies before comparing cached entry times.
An unprepared first observation is not a valid cached-entry measurement.
Benchmarks never run during ordinary CI; the runner's correctness tests do.

## Recorded results on the NUC

These observations were collected on November 29, 2026, in America/Chicago.
The host was `nuc`, running Linux 6.12.95 on x86_64 with eight logical CPUs
and Python 3.14.6. The checkout was dirty at revision
`b50da35bd673aca285d31c09847fc5d2e1e8b48d`. Existing caches remained intact.
These are run results, not a saved NUC regression baseline or evidence of a
speedup. No latency optimization has been attempted.

| Case or metric         | Median      | Sample range         | Budget   | Result                   |
| ---------------------- | ----------- | -------------------- | -------- | ------------------------ |
| Git status             | 17.70 ms    | 17.41–18.06 ms       | 50 ms    | Pass                     |
| Mise task discovery    | 17.12 ms    | 16.43–19.44 ms       | 50 ms    | Pass                     |
| jj prompt refresh      | 60.00 ms    | 54.57–91.03 ms       | 100 ms   | Pass, smoke fixture only |
| Cached Nix shell entry | 1,422.69 ms | 1,167.14–1,600.68 ms | 2,000 ms | Pass                     |
| Shell first prompt     | 12.92 ms    | One reported value   | 50 ms    | Pass                     |
| Shell first command    | 393.34 ms   | One reported value   | 150 ms   | **Fail**                 |
| Shell command lag      | 29.07 ms    | One reported value   | 10 ms    | **Fail**                 |
| Shell input lag        | 9.35 ms     | One reported value   | 10 ms    | Pass                     |

Git status, mise discovery, jj prompt refresh, and Nix shell entry each used ten
measured samples after a separate first observation and two warmups. The jj
measurement used a small disposable repository, not a representative project.
It ran during integration builds, with a one-minute load average of 11.16 on
eight logical CPUs. Treat that result as a functional smoke check, not a
calibrated target for normal project work. Nix shell entry had a one-minute
load average of 5.81. Its cached samples exclude dependency preparation.
The standalone `jj-status` case has not been measured in this checkout.

The shell results came from the final repeat at 20:52 CST, without the package
harness running alongside it. That case used one measured `zsh-bench --iters 4`
invocation after a separate first observation. Each value is zsh-bench's
reported latency; there is no outer sample range. The one-minute host load
average was 1.89. The benchmark completed successfully, but the budget check
exited 1 because first-command latency and command lag exceeded their limits.
Their causes have not been investigated. The budgets remain unchanged.

The shell run used the locally rebuilt zsh-bench package. Removing the local
`0001-bsd-script-end-of-options.patch` restored upstream's Linux invocation;
the patch incorrectly combined util-linux `script -c` with `--`. The rebuilt
package passed a Linux build, a fresh-source `pkg-check zsh-bench`, and
`hey check packages/zsh-bench`. Darwin evaluation passed, but no Mac runtime
test was performed. The host installation was not activated.

If the installed zsh-bench still contains that patch, use the corrected package
without activating the host:

```sh
nix shell --no-write-lock-file .#zsh-bench --command mise run bench check shell-readiness
```

## Exclusive and memory-heavy cases

A case with `exclusive = true` refuses to start a sample while other heavy work
runs: hey tasks, Bend compiles, Nix builds or evaluations, host rebuilds, Xcode
or Gradle. The check runs before every sample, outside the timer, and ignores
the benchmark's own ancestors such as `hey bench`. It lists the competing
processes and fails the case. Pause other agent sessions first; parallel
sessions make heavy measurements meaningless, because samples then measure swap.
`BENCH_COMPETING_WORK` replaces the process pattern.

`metric_budgets_mib` gates named peak-memory metrics in MiB, reported as
`key=value` on stdout, like `metric_budgets_ms` does for latency. A metric
has exactly one unit. Memory metrics are compared with the baseline alongside
wall-clock time; latency metrics replace wall-clock comparison.

`bend-hey-task` reports the compiler's macOS peak memory footprint, which
counts compressed and swapped pages, from `/usr/bin/time -l`. On Linux it
reports peak RSS. It measures the real compiler behind the `bend` wrapper,
not the wrapper's lock. The 8 GiB budget is an initial ceiling above a 7.6 GiB
observation from December 9; save a quiet-host baseline before comparing.

```sh
hey bench check bend-hey-task
```

## Baselines and reports

`save` records `benchmarks/baselines/<hostname>.json`. Review before committing.
The recovered Meshify baseline is historical evidence, not a NUC measurement.
`check` rejects a median increase over 20% by default. Use `--max-regression 10`
for a tighter comparison. Compare the same machine, background load, checkout
contents, and environment. A different host, OS, architecture, command, or set
of named metrics is rejected. If adding cases, save a baseline containing all
cases you intend to compare; selecting cases replaces, rather than merges, it.

`budget_ms` constrains the wall-clock median. `metric_budgets_ms` constrains
named `key=value` metrics on stdout, each with its own median. Budgets can be
checked without a baseline; both budgets and regressions apply when one exists.
`run` reports budget violations without failing. `check` fails on violations.
`save` preserves the old baseline if any case fails or exceeds its budget.
Command errors, malformed metrics, and timeouts always fail.

Reports retain the first observation, measured samples, median, range, machine
details, load, revision, and dirty state. Normal cases have two warmups and ten
measured samples after the separate first observation. Case-level `runs` and
`warmups` change these defaults; CLI flags override both. Existing caches remain
intact. The first observation is not a cold start.

Use `--output PATH` to retain a run report or `--baseline PATH` for a disposable
comparison. A plain `run` writes no report. Commands run sequentially from the
checkout root, without an implicit shell, and inherit environment and permissions.
Command output is discarded except explicitly requested numeric metrics.
Reports retain argv, so never put credentials in arguments. This is not a sandbox.

## Add a case

```toml
[cases.my-command]
description = "Describe the operation and what counts as ready"
command = ["my-command", "--some-option"]
budget_ms = 100
timeout_s = 30
default = false
```

The example's 100 ms is not a universal target. Define equivalent readiness
before optimizing. Successful process exit may not mean a workspace is usable.
Keep fixture creation and cleanup outside the measured command. Alternate
baseline and candidate order when caches or load may bias results, and do not
accept a one-run improvement as evidence.

Environment execution is explicit because mise can execute configured
environment hooks. Rex discovery needs an already running server.

## Rex and mise latency budgets

These are warm-median ceilings, separate from the 20% regression limit. They
apply to the entire configured command, including any child-shell assertion.
Do not raise them automatically when a run fails.

| Case         |   Budget | What counts as ready                                                                                       |
| ------------ | -------: | ---------------------------------------------------------------------------------------------------------- |
| `git-status` |    25 ms | Git has returned status, including untracked files.                                                        |
| `mise-tasks` |    50 ms | Mise has returned the task catalog as JSON.                                                                |
| `mise-env`   |   100 ms | A child process sees `BEADS_NO_DAEMON=1` and the checkout's `bin` on PATH.                                 |
| `rex-list`   |    50 ms | The selected running Rex server has returned its session list as JSON.                                     |
| `rex-open`   |   300 ms | The workspace helper has reused the recorded live session and receipt.                                     |
| `rex-new`    | 2,000 ms | The workspace helper has created a checkout, bookmark, receipt and live terminal process in that checkout. |

Git status has the tightest budget because it is a frequent building block.
Task and session discovery should finish within 50 ms before a picker does any
rendering. Environment entry gets 100 ms for config loading and a usable child
process. These are command budgets, not promises about prompt or app latency.

`mise-env` unsets the inherited `BEADS_NO_DAEMON` before calling mise, so a shell
already activated by mise cannot satisfy that assertion on its behalf. It checks
the actual dotfiles project environment, not just generated shell code. Automatic
tool installation is disabled for this case. Existing caches remain intact, and
configured environment hooks still run. This does not measure Nix shell entry.

`rex-list` disables autostart and only reads server state. It does not create,
select, close, or restart sessions. Use the same Rex endpoint and a comparable
session inventory for comparisons. CLI/server round trips are not app switching,
terminal rendering, or agent readiness. Do not carry over the retired tmux switch
budget to Rex.

The new cases have a separate baseline, leaving the November default-case
baseline intact. The December 3 UTC baseline has 30 samples per case, with
medians of 15.23 ms for mise environment execution and 28.75 ms for Rex discovery.
An independent 30-sample check measured 14.76 ms and 27.37 ms and passed both
budgets and regression limits. This used mise 2026.11.16 and Rex
`0.0.1794951079-gc914c9` against Meshify's local server with zero sessions. It
does not establish discovery latency with a populated session inventory.

```sh
hey bench check mise-env rex-list --baseline benchmarks/baselines/meshify-rex-mise.json
```

To enforce only absolute budgets without comparing against a saved baseline,
pass `--baseline` with a path that does not exist. `check` otherwise requires
every selected case to be present in the selected baseline, even if it has a
budget. A plain `save` replaces the whole selected baseline, not individual cases.

On December 3 UTC, the unchanged default commands measured 14.72 ms for Git status
and 17.97 ms for mise discovery in a 20-sample check. Both met their absolute
budgets, but exceeded the November medians by 34.2% and 42.0%. That comparison
failed and was not reset. The OS, checkout revision and installed tools have
changed since the old baseline; these observations do not identify a cause.

### Isolated workspace benchmarks

`rex-open` and `rex-new` measure the dotfiles-owned `config/rex/jj-workspace.py`
commands. Both are explicit-only and require installed Rex, jj and Git. They use
real subprocesses, not mocked Rex APIs. The budgets above are enforced; the
runner still reports rather than fails budget violations in `run` mode.

Every observation, including warmups, gets a fresh temporary jj repository,
an isolated foreground Rex server and Unix socket, and private HOME/XDG state.
The fixture uses an empty Rex config and a small PATH containing only the required
tools. Live Rex endpoints, shell customization, Hunk, credentials and model
clients are not part of these samples. Fixture files and the owned server are
cleaned up on success, command failure, readiness failure and timeout.

The timing boundaries focus on code we control:

- Fixture creation, repository initialization, base commit creation, server
  startup and cleanup happen outside the timer. For reopen, creating the original
  workspace and session also happens outside the timer.
- The timer starts before launching the actual workspace helper. New-workspace
  timing includes waiting for a deterministic executable in the terminal to
  publish its working directory and live PID. The command timeout also bounds
  that readiness wait.
- Correctness checks happen after timing but before a sample can succeed.
  The fixture verifies the requested committed parent, task bookmark, receipt,
  saved session state, and preservation of uncommitted primary-checkout changes.
  Reopen must keep the original session ID and receipt after a session rename,
  without duplicating the session.

The `fixture` field selects `rex-open` or `rex-new`; whole argv elements
`{repo}` and `{workspace}` resolve to fixture-owned paths where applicable.
Reports retain these templates and the fixture name, not disposable paths.
Baseline comparisons reject a changed command or fixture. Ordinary cases keep
their existing timing behavior and do not import or start Rex.

```sh
hey bench check rex-open rex-new --baseline benchmarks/baselines/meshify-rex-workspaces.json
```

The initial Meshify baseline has 30 samples per case, with medians of 108.69 ms
for reopen and 336.82 ms for creation. It uses jj 0.47.1 and Rex
`0.0.1794951079-gc914c9`. An independent 30-sample check measured 112.29 ms
and 330.23 ms, passing both budgets and the 20% regression limit. The existing
baseline files remain unchanged.

After skipping session listing without a saved session ID and passing the known
task name through creation, a December 3 UTC before/after comparison measured
332.05 ms versus 299.95 ms for creation, a 9.7% reduction. Reopening measured
111.00 ms versus 109.42 ms; its live-session reuse path is unchanged. Each run
used 30 samples per case and three warmups, with the unchanged launcher measured
first. These sequential runs retain existing caches and do not isolate all load
variation. Both candidate cases passed the saved baseline comparison and budgets;
the baseline was not replaced.

Receipt startup and adoption now reuse the current workspace root returned by
`jj root` and only probe Git root when jj discovery fails. Existing-workspace jj
receipt startup needs five VCS queries instead of seven; revision, operation,
destination and remote provenance collection is unchanged. Nested jj checkouts
and Git-only repositories and worktrees retain their receipt behavior.
A separate 30-sample comparison with three warmups measured creation at
296.36 ms before and 287.98 ms after this change, a 2.8% reduction. Reopening
measured 112.41 ms and 111.74 ms. This comparison was also sequential on a warm
host; both cases passed the unchanged baseline comparison and budgets.

These cases isolate launcher orchestration in a tiny repository. They do not
measure large-checkout snapshot costs, dependencies, paid-model startup, app
selection, or terminal rendering. Rex and jj CLI costs remain real dependencies
inside the timer, so compare like versions and use these cases to evaluate
changes to the helper and receipt workflow, not to claim Rex itself got faster.
Correctness tests exercise both workflows and reject false readiness without
enforcing machine-speed thresholds; they skip when Rex or jj is unavailable.
