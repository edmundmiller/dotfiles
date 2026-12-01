---
purpose: Explain how self-hosted Renovate runs in this repo and how to verify it.
applies_to: Renovate config, the scheduled Action, or dependency-update PR triage.
entrypoint: Read renovate.json, then .github/workflows/renovate.yml.
verification: Run the Renovate config validator and policy/admission tests, then inspect hosted runs after publication.
update_when: The runner, token owner, schedules, grouping, or hash-refresh command changes.
---

# Renovate

This repository self-hosts Renovate through `.github/workflows/renovate.yml`.
It does **not** use the Mend Renovate GitHub App. Do not install that app here;
a second runner would duplicate PRs.

## How it runs

- Schedule: Actions cron `17 10 * * *`. That is 04:17 CST and 05:17 CDT.
- Config schedule: Monday 04:00 through 08:59 America/Chicago. The daily Action
  still runs. Routine branches are created and refreshed on Mondays unless
  explicitly requested. Routine proposals need Dependency Dashboard approval
  except for the two allowlisted callstack-diff updates below.
- Auth: repository secret `RENOVATE_TOKEN` (a fine-grained PAT). Pull requests
  and the Dependency Dashboard issue are authored as that token's user
  (`edmundmiller` today), **not** `app/renovate`.
- Hash refresh: `postUpgradeTasks` runs
  `nix run --accept-flake-config .#renovate-update-nix-hashes`, which invokes
  `scripts/renovate_update_nix_hashes.py` with a pinned Nix toolchain.
  Only the runner's `RENOVATE_ALLOWED_COMMANDS` authorizes execution. The
  repository config cannot grant that permission.
- Hunk uses `.github/workflows/renovate-patch-repair.yml` for patch
  validation and repair. That workflow does not merge or enable GitHub automerge.

## Nix package refresh rules

`renovate.json` tracks three repo-local Nix package shapes under `packages/`:

- `fetchFromGitHub` packages whose `rev` or `tag` interpolates `version`. Fixed
  40-character commit pins are excluded so Renovate never bumps `version` while
  leaving `src.rev` on an older commit.
- `fetchurl` and `fetchzip` packages that download GitHub Release archives or
  binaries, including multi-platform `sources` tables such as `packages/bend`.
- Self-contained npm-tarball packages built with `stdenvNoCC.mkDerivation` and
  no local `package-lock.json`, such as `ntn`, `slop-scan` and `opencode-browse`.

`scripts/renovate_update_nix_hashes.py` dispatches each changed path on Linux:

- If `packages/<name>/update.py` exists, it runs that updater before package
  evaluation.
- For pure URL packages, it evaluates `src` across supported platforms against
  locked `nixpkgs`, prefetches every unique archive before editing, and replaces
  each hash literal atomically.
- For `fetchFromGitHub` packages exposed on Linux, it runs
  `nix-update --flake --version=skip` and aligns tag-pinned
  `package-harness.json` `ref` fields. Darwin-only `fetchFromGitHub` packages
  without dependency fixed-output derivations prefetch the tagged GitHub archive
  directly via `nix store prefetch-file --unpack`; Darwin-only packages with
  dependency fixed-output derivations require a package `update.py`.
- When `packages/**/**/package-lock.json` changes alongside a parent `default.nix`
  declaring `npmDepsHash`, it recomputes `npmDepsHash` with `prefetch-npm-deps`,
  setting `NPM_FETCHER_VERSION=2` when `npmDepsFetcherVersion = 2` is present.
- When `packages/<name>/bun.lock` changes alongside `bun.nix`, it regenerates
  `bun.nix` with `bun2nix`, `deadnix` and `nixfmt`.

## Hex voice updates

`packages/hex` is the `anomalyco/hex` dictation app. The existing GitHub-tag
manager updates its `version`. Its source revision follows that version's tag.
The hash-refresh command routes Hex to `packages/hex/update.py` before trying
package evaluation, so it can run on Linux without building the Darwin app.
It fetches the tagged source and matching macOS ARM64 release ZIP, recomputes
every Cargo Git dependency hash from that release's `Cargo.lock`, including
submodules, and aligns `package-harness.json` with the tag. Registry dependencies
keep their upstream lockfile checksums. Fetch failures stop before files change.

Hex retains normal Dashboard approval, release age, scheduling and grouping.
It is not added to unattended candidate admission or patch repair. A generated
proposal is not evidence that its local patches still apply or its Mac build
works. Before landing a version bump, run `pkg-check hex` and the native package
build described in `packages/hex/README.md`. Host activation is separate.

## Expected PR shape

Only the allowlisted callstack-diff proposals can land automatically.

| Branch / group                            | Contents                                                |
| ----------------------------------------- | ------------------------------------------------------- |
| `renovate/lock-file-maintenance`          | Weekly lock maintenance, including `flake.lock`         |
| `<manifest directory> dependencies`       | Non-major npm/bun runtime and development updates       |
| `renovate/pi-workspace-dependencies`      | Pi workspace updates sharing the root `bun.lock`        |
| `renovate/github-actions`                 | Non-major Actions and digest pins                       |
| `renovate/nix-flake-inputs`               | Versioned flake inputs                                  |
| `renovate/repo-local-nix-package-patches` | Regex-managed Nix package patches plus hash refresh     |
| `renovate/hunk`                           | Patch harness and flake tag                             |
| `renovate/callstack-types-patches`        | Future stable callstack `@types/bun` minors/patches     |
| `renovate/callstack-tsgolint-patches`     | Future stable callstack `oxlint-tsgolint` patches       |
| Major updates                             | Latest eligible major per dependency; approval required |

Grouping runtime and development dependencies together avoids competing updates
to the same lockfile. Pi subpackages share one group even where legacy npm locks
also exist. Other packages remain separate so one broken package does not block
all JavaScript updates. Routine proposals retain the three-day release age,
two-PR hourly limit, four-PR concurrent limit and conflict-only rebases.
Approved proposals create PRs immediately because bare `renovate/**` pushes do
not start CI. `prCreation=not-pending` would wait for checks before creating the
PR event that starts them.

Security alerts remain enabled, bypass routine dashboard approval, scheduling,
release age and rate limits, and never automerge. Their default per-dependency
branches can still span packages. Do not suppress a security fix just to reduce
the count. Dependabot is a separate source and is not controlled by this file.

`pruneStaleBranches=false` preserves orphan branches and prevents stale-PR
autoclosure during this regrouping. Existing PR reconciliation and closure need
separate approval. In particular, #271 and its branch must stay open/preserved.
This setting is not a general freeze on updates to active Renovate branches.

Unversioned flake pins and private inputs (`agents-workspace`, `tnote`) are not
individual PRs. Bump those with `hey upgrade` when the PAT cannot see the repo.

## Admission and automerge

Native Renovate automerge is disabled, including for lock maintenance and
security fixes. Only the allowlisted callstack-diff updates can land unattended,
through exact-candidate CI. Agent-reviewed updates follow
[main-first publication](candidate-ci.md).

Disabling Renovate automerge does not cancel existing GitHub auto-merge requests.
Inspect those separately and cancel them only with explicit approval.

Renovate's [branch automerge](https://docs.renovatebot.com/noise-reduction/)
requires checks on its branch, but `ci.yml` only handles main/candidate pushes
and PR events. It does not submit `candidate/BASE/SHA` or verify that candidate's
latest workflow attempt. Adding CI on Renovate branches alone would still omit
that admission step. GitHub PR squash/rebase/merge methods create or rewrite
commits rather than normally fast-forwarding main to the tested candidate SHA.
They are not substitutes for exact-candidate admission.

There is still a build evidence boundary. `scripts/renovate_update_nix_hashes.py`
refreshes `npmDepsHash` after `packages/*/package-lock.json` updates and
regenerates `bun.nix` after `packages/*/bun.lock` updates, but the portable
validation selector does not build every affected Nix package.
An artifact error or manifest-only green PR must not be admitted unchanged.
Package integration must verify locks, generated Nix dependencies
and hashes, run focused tests and build the affected package before publication.

## Callstack candidate admission

Only future stable `@types/bun` minors and patches and `oxlint-tsgolint` patches
in callstack-diff skip Dashboard selection and can land unattended.
Native Renovate automerge remains off. `.github/workflows/renovate-admission.yml`
uses trusted default-branch code and `scripts/candidate_ci.py` for exact-candidate
submission and normal fast-forward landing. No merge API or deployment is used.

Both fixed proposal branches are exempt from the concurrent proposal cap so
the existing backlog cannot starve them. They retain the hourly limit and
release-age checks. Existing Bun types branches can refresh outside Mondays.

After a successful Renovate run, preparation reconstructs the allowed manifest
edit on current main, resolves `bun.lock` with pinned Bun and regenerates
`bun.nix` with pinned bun2nix. Installation scripts are disabled. Preparation has
no write credential. A separate job revalidates the artifact and reproducibility
and commits only those three files before supplying the publishing credential.

Scheduled admission requires the dedicated proposal branch and exact pilot labels,
but labels and author identity are not authorization. The controller checks the
semantic manifest and lock diff, version increase and three-day registry
release age for the dependency and its companion packages. Bun types may
reference the unchanged `undici-types` entry. Lint patches can only update
`oxlint-tsgolint` and its six matching platform binaries; their metadata must
stay the same apart from the version pins. Unrelated dependencies, registry
changes, extra files, added labels and proposals older than the corresponding
policy are held. No existing PR is merged or closed.

For an authorized immediate run, dispatch `renovate-admission.yml` on `main` with
the exact stable `version` input. This reconstructs only that types update without
running general Renovate or requiring a proposal or Dashboard click. Any existing
dedicated types proposal blocks manual admission so it cannot bypass a hold.
Selection, staging and landing all recheck that exclusion and release age. The
publisher record must bind the trusted main dispatch and requested version.
Generation, package builds, provider-bound checks and exact-SHA landing are the
same as scheduled admission. Missing permissions stop the run without changing
credentials or settings. Manual dispatch only supports Bun types.

The shared selector routes callstack manifest/lock/generated-file changes to a
Nix check with frozen development installation, `lint:setup`, deterministic lint
and tests, and generator reproducibility. The same check builds the production
package and exercises its installed CLI against a known call-tree fixture.
Live-model evals are excluded. Linux evidence does not validate Mac activation; run the Darwin checks before applying a requested Mac change. Candidate admission here is specific to this unattended bot; ordinary task Ship no longer waits for it.

The publishing job uploads a SHA-bound `types-candidate-ATTEMPT` record. On CI
completion the controller verifies the record and its successful publisher attempt,
the latest exact-candidate CI attempt and both Actions checks from provider 15368.
An unrelated candidate at the same base blocks selection. Main/proposal movement,
artifact failure and failed/missing checks hold admission. A moved main requires
regeneration on a later Renovate run; no old green result certifies a new SHA.
Failed candidates remain as evidence and need triage before reusing that base.

Only publishing steps receive the existing `RENOVATE_TOKEN`. Its real permissions
must be verified in the separately authorized hosted rollout. Default
`GITHUB_TOKEN` pushes cannot trigger downstream push CI. Missing permission stops
admission; do not broaden credentials or change repository rules automatically.

Pi, acpx, runtime changes and all-owner lock maintenance stay outside the pilot.
Pi's legacy npm `workspace:*` artifact failure still needs repair before Pi
workspace updates can be admitted unattended. No backlog cleanup, token/settings
change, Darwin activation or deployment is included.

## Verify

Locally run `renovate-config-validator --strict --no-global renovate.json` with
the runner's Renovate version, then run
`python3 -m unittest tests.test_package_policy tests.test_renovate_admission`
and `hey check` on the changed files.
Configuration validation does not prove artifact generation, hosted builds, or
automatic admission. Do not run Renovate against the live repository just to
validate local configuration.

For the pilot, also run `python3 -m unittest tests.test_renovate_admission
tests.test_candidate_ci tests.test_validation` and
`hey check scripts/renovate_admission.py .github/workflows/renovate-admission.yml
packages/callstack-diff`. Controller tests use disposable Git remotes and simulated
GitHub/registry/tooling. They do not prove live token permissions or hosted landing.
The Nix package check uses the actual pinned tools and installed CLI.

After separately authorized publication, inspect the Dependency Dashboard and
latest scheduled Renovate run. Check that non-pilot routine updates wait for selection,
package groups do not overlap locks, and artifact failures remain visible.
Manual workflow dispatch and dashboard actions cause external writes and require
their own authority. A green Renovate run can still report `renovate/artifacts`
failures on individual proposals.

Live checks: `gh issue list --search 'Dependency Dashboard in:title'` and
`gh run list --workflow=renovate.yml --limit 5`.
