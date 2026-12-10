---
purpose: Define one predictable validation workflow for local work and CI.
applies_to: Dotfiles source edits, package QA, and explicit platform validation.
entrypoint: hey check
verification: python3 -m unittest tests/test_validation.py
update_when: Validation routing, check ownership, or CI jobs change.
---

# Start with `hey check`

`mise run check` is the primary task; `hey check` is its compatibility spelling.
Both run `bin/hey.d/check`, which delegates to the same Python runner as CI.
Run them inside the checkout, or use `mise --cd <checkout> run check`.

| Command                            | Scope                                                                              |
| ---------------------------------- | ---------------------------------------------------------------------------------- |
| `hey check`                        | Changed files, affected repository tests, Pi packages and dependents               |
| `hey check path...`                | The same routing, limited to changed task-owned paths                              |
| `hey check --plan`                 | JSON selection only; no check execution or source snapshot                         |
| `hey check --full`                 | All portable checks, formatting/lint, all workspace packages and integration tests |
| `hey check --package-builds`       | Changed-work checks plus affected native application builds and integrations       |
| `hey check --platform darwin`      | Both host derivations and native checks, aarch64 Darwin only                       |
| `hey check --platform nixos`       | Full Linux flake check, including host, deployment and VM checks                   |
| `hey check --platform services-vm` | Service VM suite only, x86_64 Linux                                                |

Use the repository dev shell (`nix develop`) or installed dotfiles tools. The
runner needs Python 3.11+, Git, Nix and Prek; package QA needs Bun/Node.
CI invokes `python3 scripts/validation.py`, the exact implementation
behind `hey check`, without starting the host-oriented `hey` environment.

`hey check` also writes the whole run to
`~/.local/state/hey/check/<time>-<pid>.log` (or `HEY_CHECK_LOG`). Its last line
is `hey check: exit N; full log: PATH`, printed on the terminal too. For a
background run, poll that line; do not infer the result from the process list or
end a turn expecting to be woken. Logs older than seven days are pruned.

`hey check` and `hey re` share one machine lock, `hey.lock` in the main
checkout's Git directory, which every worktree resolves to. A second run from
any checkout prints `hey: waiting for hey re (pid N) in CHECKOUT` and starts when
the first finishes. The kernel releases the lock when its holder exits. CI calls
the runner directly and does not queue. Bend compiles inside Nix builds keep
their own compiler lock: the sandbox cannot see the checkout, and the run that
started the build already holds this one.

### Local advisory hygiene pilot

`hey check --hygiene [paths...]` runs only the optional ShellCheck/Ruff/ast-grep pilot;
it does not run validation or certify a change. Ordinary `hey check`, hooks,
and CI never invoke this mode. It neither installs tools nor adds dependencies
to the validation environment. Missing tools and lint findings are advisory
and leave its exit status successful. Invalid arguments or Git baselines still fail.

ShellCheck/Ruff cover changed entrypoints under `bin/`, `scripts/`, and
`.agents/`, excluding skill trees, symlinks, and deleted files. Python includes
`.py` files and Python shebangs. ShellCheck selects Bash/sh shebangs, never Zsh
or Nushell. Ast-grep covers changed `.nix` files under `modules/` and `.lua`
files under `config/nvim/`, also excluding symlinks and deletions.
The tools read complete files, but only diagnostics overlapping
added/replaced lines are reported; syntax failures in changed files are always
reported. The pilot shares validation's merge-base and path selection, including
unpublished commits and working changes. Use `--base-ref REF` when needed.

Ruff runs isolated without a cache and selects `F821,F822,F823,E9,B006,B023`.
ShellCheck selects `SC2086,SC2046,SC2155`. Ast-grep runs one single-threaded batch
using `ast-grep/advisory.yml`, separate from the blocking `sgconfig.yml` scan:

- `lua-argv-escaping` flags direct `fnameescape`/`shellescape` calls in literal argv tables passed to `vim.fn.system` or `systemlist`. Ex commands and shell command strings stay valid; aliases and argv assembled elsewhere are outside this initial rule.
- `nix-darwin-mkif-option` flags a direct `users.defaultUserShell`, `systemd`, or `boot` binding (dotted or nested) inside `mkIf (!isDarwin)` or `lib.mkIf (!isDarwin)`. It suggests `optionalAttrs` for shared Darwin modules and skips `modules/nixos-base.nix`, which only NixOS loads. It does not infer option availability generally, cover other NixOS-only options or files, or cover every spelling of the guard or binding; the `nix-platform-guards-use-optional-attrs` trait covers the judgment cases.

Run the advisory rule fixtures explicitly with
`ast-grep test --config ast-grep/advisory.yml --skip-snapshot-tests`.
They are outside the default ast-grep rule and fixture directories.
No existing source findings are fixed automatically. There are no
whole-tree thresholds, model calls, or new CI jobs. Use installed tools or
explicitly enter a shell with the pinned tools:

```sh
nix shell --inputs-from . nixpkgs#ruff nixpkgs#shellcheck nixpkgs-unstable#ast-grep --command python3 scripts/validation.py --hygiene
```

#### Blocking package rules

`nix-wrapprogram-process-name` (in `ast-grep/rules/`) rejects `wrapProgram` in `packages/` and `overlays/`, both in the pre-commit hook and in the `ast-grep-tests` flake check. `wrapProgram` renames the wrapped file to `.NAME-wrapped`, and macOS reports a native binary's file name as the process name. Install the program at `$out/libexec/NAME/NAME` and `makeWrapper` it into `$out/bin` (`packages/fx/default.nix`), or add an upstream package to `overlays/process-names.nix`. When `$out/bin/NAME` is a symlink (Python environments, npm bins), wrap `$(readlink -f …)` instead of moving it. Scripts use the same pattern so there is one way to wrap.

#### Growing the advisory rules

- Reuse an existing native linter or ast-grep rule before adding a new rule. Encode a demonstrated mistake from the current task, not a subjective style preference or speculative pattern. Routine changes do not need a new rule.
- Add or extend a focused rule in `ast-grep/advisory-rules/` and its fixtures in `ast-grep/advisory-tests/`. Include the failing example and valid neighboring code that must stay quiet. Run the advisory fixture command above and document the rule's scope and limitations.
- If the rule needs a new language or path, extend the advisory pilot's explicit file scope and test the public `--hygiene` command. Keep additions local, advisory, and changed-lines-only. Promotion into the blocking scan or CI needs explicit approval; do not add a shipping gate, rule quota, or unrelated whole-tree cleanup.

### Orb lifecycle checks

`hey check .agents tests/test_orb_setup.py` selects `orb-setup-tests`, which runs
the lifecycle fixtures without the unrelated shipping and validation regression
tests. Changes to the validation runner select both suites; `--full` retains both.
These fixtures exercise setup, repeated resume, restored profiles, command links,
checkout-scoped Mise trust, broken Nix profiles, containers and swap failures.
They stub Nix builds and privileged operations, so they do not prove package builds
or real host kernel changes. Run `.agents/setup` twice and `.agents/resume` directly
when changing the lifecycle or its public package recipe.

Setup builds `.agents/orb-tools.nix` from only the public locked Nixpkgs source,
existing Hey/Bend recipes, and the hash-pinned upstream Mise release in
`.agents/mise-binary.nix`. Setup first reuses local native Hey and generated C,
or copies their signed outputs from the public R2 cache. `nix copy` cannot
compile packages or fetch their build-only dependencies. If either output is
unavailable, setup builds the core environment with
`--arg withHey false`: Mise, Prek, Jujutsu and `agent-run`. Use `mise run` for
repository tasks in that environment. Tasks that require native Hey controllers
still need an explicit build; their checks are not skipped.

Its GC-rooted tool environment survives snapshots. When Hey is cached, the
environment also retains generated C through its `hey-generated-c` link. A
runtime-only root does not retain build-time inputs after store collection.
Nix rechecks the recipes on repeated setup. Resume only repairs command links,
trusts this checkout and restores the login hook. Missing tools fail with a request
to rerun setup, not a background install. Rerun setup after changing those recipes
in an existing Orb. Login exposes the prepared tools without evaluating the full
flake or building packages. Run `nix develop .#agent` explicitly for the full
environment, using the current user's credentials. No credential or private
flake input is added to the prepared public tool closure.

To prepare native Hey explicitly on a builder with enough memory, run
`nix build --impure --file .agents/orb-tools.nix --out-link "$HOME/.local/state/dotfiles-orb-tools"`
and then `.agents/resume`. The default recipe still includes Hey and generated C
for CI validation and public cache publication.

For slow startup, inspect `~/.cache/amp/logs/setup.log`. Setup prints step and
total durations, streams Nix build logs, and reports the active step and exit
status on ordinary command failure. A kernel OOM kill can terminate the entire
setup process group without running its exit trap. Check kernel logs and the
workload's cgroup memory limit, not only the Orb's total RAM, in that case.
Cold setup downloads the locked Nixpkgs source and cached tool dependencies.
Native Hey compilation is optional because a single Bend process can exhaust
the workload's 3 GiB cgroup limit and 4 GiB swap even with one build job. The
kernel then kills the entire setup scope through `memory.oom.group`; exit 137
alone does not distinguish this from a timeout. Debian 12 and 13 use the same
Nix tool recipes without release-specific apt library names.

For explicit native builds on Linux builders with at most 4 GiB of physical
or cgroup-limited memory, the Bend wrapper
sets `BUN_JSC_forceRAMSize=1073741824` unless the caller already set it. This
changes garbage-collection scheduling, not the hard heap limit, and does not
guarantee compilation fits. Larger CI builders keep the normal policy.
Hey's sources avoid `match` on string literals, which cost Bend 2.0.40 about
50 MiB per case; see [Compile cost](../packages/hey/README.md#compile-cost).
Nix sandboxes hide cgroupfs. Orb setup and Linux CI detect the effective budget
outside the sandbox and expose only `/etc/nix/bend-memory-max`, root-owned with
mode 0444, through `extra-sandbox-paths`. The wrapper reads that budget when
cgroupfs is hidden. Other cgroup-limited Nix builders need the same handoff.
Setup refreshes the budget on each run; no cgroup controls are exposed to builds.
Small builders also lock the shared compiler executable, queuing independent
Nix builds instead of running multiple large compilers in the same memory budget.
On macOS the wrapper always locks output builds (`-o`), whatever the RAM size:
agent sessions share one store, and parallel Hey controller compiles of 7 GiB or
more each exhausted 36 GiB and swap on December 9. Compiles queue instead.
The macOS wrapper sets no GC hint; its effect on a large Mac is unmeasured.
`max-jobs = 1` limits concurrent builds, not a single compiler's memory. Setup's
existing swap provision remains for full-flake evaluation. The GC root avoids
rebuilding unchanged outputs on a warm store. Neither setup nor resume's login
hook compiles native Hey on a cache miss.

`packages/bend` builds the pinned 2.0.40 source with weak-key syntax caches,
so temporary trees created during code generation can be collected. The
standalone compiler uses Bun's `--smol` mode. This keeps native Hey controllers
and their checks intact for explicit builds and CI.
The Bend package and `pkg-check bend` compile and run upstream fixtures through
both native and JavaScript backends. No package-manager install is needed to
build the compiler from its TypeScript sources.

The headless agent environment, `hey-native`, `hey-mise-tests`, `validation-tests` and
`orb-setup-tests` use that same Mise binary
pin, matching the locked Nixpkgs Mise version when introduced. They still build
the native Hey launcher where needed and exercise real task dispatch and checkout
trust. `validation-tests` covers metadata without a Hey or Bend build dependency.
These checks do not compile Mise or its Rust dependencies. Nix-managed hosts select
Mise 2026.11.8 from the same binary recipe; tooling keeps its 2026.7.5 default.
Hosts configured to use Homebrew keep that selection. Updating the binary recipe
selects the tooling checks. Linux uses the upstream static musl binary; Darwin
uses the upstream ARM64 executable.

`hey-native` runs acceptance tests against the same native Hey package used by
the agent environment and `hey-mise-tests`. The latter owns caller and rebuild
fixtures separately from the whole-checkout `validation-tests`, so unrelated
source changes do not recompile those fixtures. Its rebuild cases share one
compiled controller while keeping per-test files isolated. Tests that substitute
privileged or OS paths still compile their modified controllers. Generated C
depends only on Bend/C/header inputs; native binaries exclude package docs and test sources.
Acceptance-test inputs also exclude documentation and Nix recipes. A package
README edit therefore rebuilds neither the runtime nor its acceptance fixtures.
The process, policy, snapshot, transient-service and cleanup assertions remain.
Caller tests cover mise discovery, aliases and the Pi updater separately. Nu
task modules and the former `hey-nuc-deploy-mode` check are retired; no task check
needs Nushell.

Linux CI restores the public Hey runtime and generated C from a file binary
cache keyed by both exact store paths. A generated-C fallback reuses the expensive
Bend output when only the native runtime changes. Only successful main pushes
save that cache. Each save exports current roots into a fresh file cache before
replacing the restored archive, so runtime-only updates do not retain old roots.
Its roots come from `.agents/orb-tools.nix`, never the private root
flake, host configurations or the entire runner store. Fresh GitHub runners
otherwise lack these custom outputs in the configured public substituters.
Orb setup retains its own GC-rooted outputs in the project snapshot; it does not
need GitHub credentials to restore a tool environment.

Green main pushes also sign the same roots and upload their closure to the
`dotfiles-nix-cache` R2 bucket, served at
`https://nix-cache.edmundmiller.dev`. Orb setup trusts only its committed public
key, so a cold Orb substitutes Hey instead of building Bend and generating C.
Each green main push checks the cache and publishes the current outputs when
they are missing, so a Hey change whose own run failed or was cancelled is
published by the next green push. Branch work and revisions not yet published
still compile locally.
Publication needs the `NIX_CACHE_SIGNING_KEY`, `NIX_CACHE_R2_ACCESS_KEY_ID` and
`NIX_CACHE_R2_SECRET_ACCESS_KEY` repository secrets and skips itself without them.

Selection includes committed branch changes relative to the merge-base with
`origin/main`, plus staged, unstaged and untracked files. Without `origin/main`,
it uses `HEAD` and checks working changes. `--base-ref REF` makes the baseline
explicit; invalid refs fail. Fetching is never implicit. Paths are relative to
the repository root. Renames select both owners; deleted paths still route tests.
`--full` cannot be combined with path scopes. `--worktree` remains an accepted
compatibility flag but is redundant.

On x86_64 Linux, HA and NUC changes also select `ha-automation-assertions`,
`ha-behavior-tests`, and `ha-robot-cleaning-tests`. The behavior checks run the
exported Good Morning, bedtime-audio, entrance-light, pet NFC, Monica bedtime,
and robot-cleaning routines in isolated Home Assistant instances inside the Nix
sandbox, without physical integrations or live credentials. Normal Linux CI runs
these checks through the same selection. Other architectures omit these
Linux-only checks; a successful macOS check does not verify HA behavior.

## Checks never repair the working tree

Checks copy tracked and non-ignored untracked source into a temporary Git
repository, with current working bytes rather than staged bytes. Formatters,
package installs and tests run there. The source index, dependency symlinks and
dirty files stay untouched; the snapshot is removed on exit. External symlinks
and submodules fail explicitly rather than escaping that boundary. Tool caches
and Nix store downloads are allowed; this is source isolation, not a security
sandbox for malicious tests. Source changes during the run invalidate its result.

The runner streams native diagnostics, names failed suites, continues independent
suites and exits nonzero if any fail. A formatter that changes snapshot source
also fails. Run `nix fmt` to intentionally fix formatting, review its changes,
then rerun `hey check`. Missing tools or private inputs are failures with concrete
diagnostics, never silent passes. Snapshot commits explicitly disable signing;
real commits retain the user's signing policy.

Selected Nix checks run in one `nix build --keep-going` invocation. Nix evaluates
their shared dependency graph once and schedules independent derivations within
the builder's configured job/core limits. A failed build still fails validation;
independent builds and later package suites continue. Each validation phase logs
its elapsed time and exit status.

The `validation-tests` derivation runs its existing unittest modules in separate
processes, starting the longest modules first. Concurrency respects
`NIX_BUILD_CORES`, with a maximum of four workers; zero means automatic CPU
selection. Each module gets a separate `HOME` and `TMPDIR`. Logs include every
test name and each module's duration. A failed module fails the check, but other
modules still finish and report their results. No tests or assertions are skipped.

Read-only tasks have no automatic stop hook. Agents select owned paths, fix
task-caused failures, and report baseline or unavailable checks without being
forced into unrelated repairs. Evidence remains useful until its inputs change;
there is no one-shot completion token or persistent success cache.

## CI uses the same selection

Changes to `flake.nix`, `flake.lock`, `lib/` or `overlays/` still select all
portable source checks. These files own shared definitions and dependencies;
file-name-only selection could miss their consumers. Nix reuses unchanged
realized outputs, with bounded source sets where the tests permit them.
Host and VM builds remain separate explicit platform checks.

Routine checks do not build callstack-diff, Hunk, Gatus or tnote applications.
Gatus configuration and Python delivery tests and displayctl source/CLI tests
remain in the default suite. Native Gatus tests and packaged tnote integration
are separate `gatus-native-tests` and `displayctl-tnote-integration` derivations.
Use `--package-builds` for these and the callstack-diff/Hunk packaged checks,
or dispatch CI with `package_builds=true`. `--full` includes them all. The plan
and logs list deferred checks explicitly. A green routine run does not certify
these packages. Validate them before deploying changes to those applications.

The delivery suite runs the real bundle verifier end to end once. Filesystem
replacement and interruption fixtures substitute only that verifier, rather
than recursively running the entire closeout suite for each replacement case.
Its Nix source includes only the bundle, staging tool and test inputs, so
unrelated repository edits do not invalidate that check output.

Public HA dependency archives and exact-candidate empty-output reuse remain
optional optimizations. Main pushes also restore and save validated empty check
outputs in a main-only GitHub cache. A narrow selection retains other checks'
previous outputs, with one entry per check. Nix reuses an imported output only
when its derivation identity still matches; changed checks run normally.
The importer rejects nonempty data, references, unknown metadata, oversized
archives and non-main events. No whole-store cache is uploaded: the store can
contain private inputs and host data. Cache misses never skip validation.

`Checks (Linux)` runs the shared portable runner. PRs use
the PR base SHA; main pushes use the previous SHA. Candidate pushes use the
explicit base encoded in `candidate/BASE/SHA`, not the all-zero before-SHA
of a new branch. The planner rejects mismatched candidate refs, non-ancestor
bases, or a checked-out SHA that differs from the encoded candidate. A newer
descendant main does not invalidate testing; exact-base admission still guards
landing. Candidate manual dispatches use the same encoded base. `--ci` consumes
`VALIDATION_BASE`; events with no usable base run every portable source check,
but still defer application builds unless explicitly requested. The
lightweight planning job validates the candidate base before passing it to Linux.
Legacy Herdr TOML and VM checks have been removed; native Herdr tests remain.
The candidate route is retained for the unattended Renovate types pilot. Agent tasks instead use [main-first publication](runbooks/candidate-ci.md): affected local checks, a normal main push, then hosted CI. Main CI may fail; fix task-caused failures forward. NUC rollout only selects green main revisions. The approved ruleset/prompt cutover is required before direct-main publication can replace the former candidate policy.

Ordinary PR, candidate and main-push CI allocates no Mac runner. Linux waits only
for lightweight planning, not Darwin;
green default CI certifies portable/Linux checks, not Darwin. Before Mac activation,
run `hey check --platform darwin` on the exact candidate, or explicitly dispatch
CI on that candidate with `darwin=true`. The optional job always runs native
validation, even when the candidate has no changed files. Service VMs are separately
opt-in with `services_vm=true`. Neither platform command activates or deploys a host.

Dispatch optional platform checks on the published revision when they are needed, with `darwin=true` or `services_vm=true`. Inspect the captured SHA and latest attempt. Before activation, rerun checks affected by a rebase; earlier native results never certify a different SHA. There is no Ship replay controller or request-specific platform dispatch.

Darwin evaluates each host's `system.drvPath`, not merely its outer attribute set.
Herdr's import-from-derivation requires a native Darwin builder even during
evaluation, so Linux cannot certify this check. The CI job uses ARM64 macOS 27
through GitHub's `xcode-27` runner image. After installing Nix, it resolves the
documented `/Applications/Xcode_27.2.app` alias to its real application and runs
`hey xcode-setup` to prepare Metal and select it, then checks `metallib`. The
current image provides 27.2 as a release candidate with multiple symlink aliases.
CI's default 27.1 failed Metal discovery as a Nix build user even with
the component installed; uncached and SDK-independent lookup also failed.
After selection, it removes only inactive Xcode application directories to leave
room for the host builds. It resolves the selected toolchain's real path and
preserves that application and all application symlinks; it does not clean
developer machines or the NUC. Hex still requires the full host toolchain.
A separate Nix derivation checks tool discovery and runs Metal as a build user,
with the host SDK selected. Failures print the component status and raw tool
errors before the expensive host builds; runner-user success is not sufficient.
The required `Flake Check (Linux)` and `Check Formatting` compatibility contexts
require successful planning, Linux checks, and every selected platform job.
Failure, cancellation, missing results, or an unexpected skip fails both contexts.
An unselected platform job must be skipped. Native Darwin is required only when
explicitly requested. The publication cutover removes required pre-push statuses, not these CI results or the green-main NUC deployment gate.
Native checks do not repeat the portable formatting/lint suite.
The Linux and Darwin validation jobs read private flake inputs with the
`NIX_PRIVATE_GITHUB_TOKEN` repository secret. Linux display tests need the pinned
private `tnote` source too. Use a fine-grained token with read-only Contents
access to `tnote` and `agents-workspace`. Do not reuse the write-capable Renovate token.
Both jobs also use the `REX_TOKEN` repository secret to fetch the private Rex
snapshot. Each validation step writes a mode-0600 temporary netrc file for
`pkgs.superlogical.com`, sets Nix's `netrc-file`, and deletes the file on exit.
The NUC's agenix credential does not supply credentials to GitHub runners.

`scripts/validation.py` owns suite routing. `flake.nix` owns the immutable
`pre-commit-config` and Nix derivations. The full portable route omits host and
VM evaluations deliberately: release verification is `hey check --full` plus
the platform command for the target, on a suitably sized builder with private
input access. GitHub's repository-scoped token cannot fetch every private input.
The Linux-only TRMNL browser renderer belongs to `--platform nixos`; its source
structure check remains in changed-work and portable validation on both systems.

## Validate a candidate on the NUC

From any checkout that can SSH to the NUC, run `hey nuc-wt validate`. The command
copies the exact clean commit or dirty worktree into a uniquely leased NUC
snapshot, then runs all release gates without activating or deploying anything:

```sh
python3 scripts/validation.py --full
python3 scripts/validation.py --platform nixos
nix flake check --keep-going -L
```

Every gate runs even if an earlier gate fails. Separate logs under the printed
`NUC_VALIDATION_REPORT_DIR` retain output; `summary.tsv` records every exit
status and log-write status. `state.tsv` ends in `completed` only when the gates
and snapshot cleanup succeed. Setup, gate, logging, submission, cleanup, and
interruption failures end in `failed` with the cause. `unit.txt` and
`provenance.txt` retain the transient unit identifier. The command waits for the
result and exits nonzero when the terminal state is failed. The service
finalizer writes that state and releases the snapshot lease, including after a
signal or OOM kill. A run continues if the calling Amp runner or SSH session
disconnects after submission. A global NUC lock serializes these memory-heavy
runs. Nix builds use one job and two cores. The service-owned snapshot lease
remains protected while that exact unit is queued or running, even after the
usual 24-hour lease timeout. Pruning removes the stale lease after the service
exits.

The transient user service limits its evaluator and client processes to a 10 GiB
soft limit and a 12 GiB hard limit. Before each gate, the runner reads
`MemAvailable` from `/proc/meminfo` and refuses to start the gate unless at least
16 GiB is available. A missing or malformed reading also fails closed. A
preflight failure has status 75 in `summary.tsv`, and the other gate preflights
still run.

This is not a builder memory limit. Nix submits builds to the system
`nix-daemon`; its workers and KVM guests run outside the transient user service's
cgroup. They remain uncapped and can consume the 16 GiB observed at gate start.
Other host workloads can also consume memory after the check. A hard builder
boundary would require a privileged system service or daemon configuration
change. `provenance.txt` records both the evaluator boundary and the missing
builder boundary for every run.

Use one Git worktree per thread. NUC snapshots and reports are unique. Dirty
transfers build an immutable Git tree from tracked files and non-ignored
untracked files, then reject the transfer if the source tree changes while the
archive is copied. This keeps tracked ignored source, including `.pi` content,
without copying ignored runtime state. The report provenance records the Git
tree content digest, so a `HEAD-dirty` revision identifies the exact bytes that
the NUC reconstructed and tested.

When invoked in an isolated checkout on the NUC itself, the command uses a local
snapshot and needs no SSH or Tailscale hop. From another machine, the existing
`ssh nuc` route works even when the Amp runner is down, as long as the NUC and
SSH route are online. Once submitted, reconnect and inspect the printed report
directory if the caller disconnects. A powered-off or unreachable NUC cannot
accept or execute queued Linux/KVM work.

Synced snapshots get isolated Git metadata for validation; source history,
checkout credentials, inherited Git hooks, and the caller's `.git` directory are
not copied. Native Darwin verification remains a separate
`hey check --platform darwin` run in an isolated worktree on MacTraitor-Pro. The
NUC cannot certify it. An unpushed or dirty candidate must be transferred to that
Mac worktree explicitly; runner availability alone does not transfer source.

Pi workspace manifests and lock/config changes select every package.
Package edits select that package and transitive workspace consumers, then run
their declared typecheck/test scripts and integration tests. Dependencies install
with the frozen lockfile inside the snapshot. `bin/qa-changed` is only a
compatibility shim for publication and older callers. `pkg-check <unit>` remains
separate: it clones upstream, applies carried patches and runs upstream tests.
`hey ztest` remains a focused interactive shell-test helper, not another CI suite.

## Hooks and migration

Commit hooks retain fast formatting/lint. Shared agent instruction checks run
without installing a model harness.
Pre-push safety (identity, submodules, HA assertions, runtime drift), Beads sync,
and deployment guards remain separate from source validation. Commit/push hooks
can mutate supported state; `hey check` does not run those stages.

Claude Code plugins and their validators are removed. If the retired
`Validate Claude Code Plugins` status was required in GitHub settings, an
administrator must remove that requirement before merging; deleting source
does not change branch protections. Re-enter the dev shell to regenerate
installed Git hooks; restart existing Codex sessions to unload old stop hooks.
Generated OpenWiki pages and historical worklogs are not workflow authorities.
