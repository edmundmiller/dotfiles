---
purpose: Record workspace startup benchmarks and the decision to retain jj, Rex and normal Bun installs.
applies_to: Preparing jj task environments or evaluating Clove and dependency-copy hooks.
entrypoint: Use rex-jj for task lifecycle and the target repository's environment setup.
verification: Inspect benchmarks/jj-workspaces/2026-11-29.json and run the target repository's readiness check.
update_when: Workspace ownership, package setup or new measurements change the decision.
---

# jj workspace environments

Keep jj for workspace creation, Rex for sessions, and the repository's package manager for dependencies. The November 29, 2026 UTC measurements found no reason to add a dependency-copy hook. A prepared APFS directory copy worked but took 13.829 seconds versus Bun's 1.760 seconds in the same batch. Clove itself was not benchmarked.

## Prepare or resume a task

Follow the [workspace lifecycle](../skills/catalog/version-control/references/workspaces.md) for ownership, receipts and cleanup. Resume an existing task with `rex-jj open PATH` rather than creating another checkout. Reopening a live session took about 0.19 seconds in the baseline.

New jj workspaces contain tracked source at their requested base, not ignored dependencies or local secrets. Enter the target repository's documented environment and run its setup there. For a Bun repository with a committed lockfile, use `bun install --frozen-lockfile` with its normal lifecycle scripts. Retain the shared package download cache and Nix store; keep mutable installed dependencies and build outputs local to each workspace. Bun 1.3.13's installed help names `clonefile` as the default backend on this Mac, so no global backend override is needed. Individual Bun filesystem calls were not traced.

Do not symlink a task's `node_modules` to another checkout or substitute copied dependencies for required preparation scripts. The measured project patches TypeScript and oxlint during installation. Follow its explicit secret provisioning rather than inheriting `.env` files. Workspace creation is not a security sandbox.

`rex-jj` deliberately does not infer package managers, trust a new checkout, install packages, or clone an environment. Keep project setup in the project. The current dotfiles checkout was Git-only during this evaluation; no jj initialization or migration was performed.

## Baseline

Each row shows the median and range of five repeated samples after one first-observed sample. Existing caches stayed warm. These are component timings, not AI-client startup or directly timed end-to-end readiness.

| Operation                                                        | Dotfiles median and range | tnote median and range |
| ---------------------------------------------------------------- | ------------------------- | ---------------------- |
| `jj workspace add`                                               | 0.635 s, 0.624–0.643 s    | 0.415 s, 0.400–0.452 s |
| `rex-jj new`, including workspace, bookmark, receipt and session | 1.230 s, 1.170–1.291 s    | 0.946 s, 0.886–1.226 s |
| Nix shell entry                                                  | 1.059 s, 0.998–1.105 s    | 0.509 s, 0.473–0.775 s |
| Frozen Bun install with normal preparation scripts               | Not applicable            | 1.656 s, 1.616–1.855 s |
| Representative dependency-using test                             | Not included              | 0.039 s, 0.036–0.056 s |
| Reopen an existing live Rex session                              | 0.196 s, 0.184–0.201 s    | 0.190 s, 0.168–0.322 s |

The median of each sample's launcher-plus-shell sum was 2.298 seconds for dotfiles. Adding installation and the representative test gave tnote a median component sum of 3.421 seconds. Bare workspace creation is already inside `rex-jj new`; do not add it again. First-observed sums were 3.457 and 7.364 seconds, not clean-machine cold starts. The launcher used `/bin/pwd` instead of an AI client.

## Disposable copy versus Bun

Both treatments used fresh native jj workspaces at the same pinned tnote revision. The copy source was a prepared disposable seed, never the live project's dependency tree. It contained 68,126 regular files totaling 1,431,282,330 logical bytes and about 2,350 symlinks. Copying included root `node_modules` and `packages/{tn,bases,tasknotes}/node_modules`; copying only the root would miss workspace dependencies.

| Treatment                                                  | Repeated samples | Median   | Range           |
| ---------------------------------------------------------- | ---------------- | -------- | --------------- |
| Normal `bun install --frozen-lockfile --no-progress`       | 5                | 1.760 s  | 1.695–2.087 s   |
| Input fingerprint plus `/bin/cp -cRpP`                     | 5                | 13.829 s | 13.244–15.577 s |
| Copy plus subsequent Bun revalidation, component sum       | 5                | 14.323 s | 13.804–16.115 s |
| Normal Bun install in the simpler-copy control batch       | 3                | 1.672 s  | 1.664–1.719 s   |
| Input fingerprint plus `/bin/cp -cR` in that control batch | 3                | 12.401 s | 12.193–13.157 s |

Each batch excluded its first pair and alternated Bun-first and copy-first ordering. Copying lost every repeated pair. The main copy median was 7.86 times the Bun median. Dropping explicit timestamp and ownership preservation did not reverse the result. Different batch times prevent attributing the difference between copy commands solely to their flags.

Every copied environment passed the 16-test smoke check before Bun revalidation. The final pair in each batch passed 145 unit tests across nine files in both treatments, with the copied arm tested before revalidation. Patched TypeScript and oxlint executables also launched. Symlink checks found no targets in the seed or live checkout. Writing a copied file left its seed unchanged. Changing a dependency manifest caused the experimental fingerprint check to reject the seed.

These checks demonstrate the exercised behavior, not a general cache-invalidation contract. A representative `clonefile` syscall succeeded, but the experiment did not trace every copied file or measure physical block savings. This was per-file directory cloning, not Clove's filesystem-image cloning.

## Why not Clove

The [source review](https://ampcode.com/artifacts/clove-versus-jj-1c0aa70b-eebe-4833-b081-305ab47ccd9b) inspected [Clove de0aff0](https://github.com/pierre-borckmans/clove/commit/de0aff00d27dc69c56fee151a8d763eec4b530a5). Its golden environment and clone registration use Git worktrees. No jj creation, identity repair or cleanup integration was found. A plain Git worktree does not become a jj workspace merely by sharing a Git backend. Do not use Clove creation or adoption on existing jj tasks.

Clove's macOS backend uses mounted APFS images; Linux uses a sparse btrfs image and snapshots. These add mount and recovery obligations beyond ordinary jj directories. Its optional agent and service installation also changes global instructions, hooks and services that have separate owners in this repository.

Default local-file discovery includes `.env`, `.env.*`, `.envrc.local` and `.dev.vars`. The inspected code skips missing source files rather than removing inherited copies. That is a source-derived secret-retention risk, not a runtime-tested incident. A separately authorized Git-only pilot should disable discovery with `copy = []`, inspect warm commands, and start without agent hooks, services or automatic pruning.

Copy-on-write environment reuse can happen after native jj creation without replacing jj. The tested directory-copy strategy preserved that ownership but lost on latency. Keep normal installs here. Reconsider filesystem-image reuse only after equivalent readiness, jj compatibility and recovery tests show a benefit.

## Measurement record and reruns

[Per-sample timings](../benchmarks/jj-workspaces/2026-11-29.json) preserve the input revisions, tool versions and first-observed samples without private filesystem paths or full command logs. The [evaluation artifact](https://ampcode.com/artifacts/clove-versus-jj-1c0aa70b-eebe-4833-b081-305ab47ccd9b) retains the detailed source links, experiment narrative and links to local raw evidence. Raw JSON remains under ignored `.amp/in/artifacts/{workspace-baseline,cow-comparison}/`; those local files are not a tracked repository dependency. Disposable harness scripts and fixtures were removed rather than installed as another workflow tool.

The Mac was an arm64 Mac15,6 with 36 GiB RAM on APFS. The baseline ran at 04:55–04:57 UTC with one-minute load averages about 4–7. Copy batches ran at 05:14–05:19 UTC with loads about 10–19. These busy-machine observations support the direction of the comparison, not a universal ratio or idle-machine latency estimate. Bun could use the network and reported one resolution/download per install. An earlier deliberately restricted cache-only availability probe failed and is excluded.

To repeat the experiment, preserve the following controls:

1. Use disposable clones of pinned committed source, then initialize jj only in those fixtures. Do not copy ignored secrets, live dependencies, or uncommitted source. Isolate Rex's Unix socket and data/state directories from the user's sessions. Verify Git and jj identify each child as its root.
2. Time bare workspace creation, `rex-jj new`, existing-session reopen and shell entry separately. Dotfiles used `mise run dev default /usr/bin/true`; tnote used `nix develop .#default --no-update-lock-file --command /usr/bin/true`. The successful baseline kept Nix offline with substitution and remote builders disabled, allowing at most two local build jobs for small missing shell derivations.
3. Prepare one disposable dependency seed. Compare frozen Bun installation against an input fingerprint plus each native copy command in fresh jj children. Include all workspace-local dependency directories. Check lockfile, manifests, Bun config, patches and runtime/platform inputs before reuse. Allow normal lifecycle scripts and disclose network access.
4. Record a first-observed pair, then alternate treatment order for at least five repeated pairs. Keep first-observed and repeated results separate. Exclude tests and cleanup from setup timers; label sums of separate timers as component sums. Report seed preparation separately rather than pretending it is free.
5. Exercise dependencies before any installer repair, verify symlinks and write independence, and reject a deliberately changed dependency input. Verify parent revisions, receipts and session reuse. Run a broader representative suite on both treatments. Record correctness failures alongside timings.
6. Stop only the fixture's processes and sessions, forget its workspace registrations, and remove its disposable files. Verify no owned sessions remain and the live source statuses are unchanged. Retain sanitized results and disclose missing checks.

Future measurements should include physical disk usage and directly timed end-to-end readiness before adding another environment lifecycle. Changing shared mounts, global hooks, host configuration or cleanup policy needs separate authorization.
