# Omarchy Blood candidate

`../manage-blood` is a side-by-side candidate for disposable fixtures, not a
bootstrap replacement. The production `../manage` still uses its own Bash
reconciliation and existing non-Nix Arch bootstrap. It does not load Blood.

The Blood planner owns declared-file check, backup/install and capture decisions,
the snapshot inventory gate, and plugin drift, clone/fetch admission, upstream
classification and update transitions. It receives observation flags, not file
contents or credentials. The candidate
uses the existing Bash metadata validation, locking, inventory globbing, panel
staging, patch application, and other platform adapters. File and Git commands
execute plans; a failed backup stops before install. Path-kind rechecks are not
a sandbox or protection against arbitrary concurrent edits or symlinked parent
directories.

Every candidate command requires `--no-system` and `--no-secrets`. By default
Git transport is disabled. To opt into fixture clone/fetch, `outdated` or
`update`, set `OMARCHY_BLOOD_FIXTURE_ROOT` to an absolute directory containing
both the disposable module and homes. Only canonical, unescaped `file://` URLs
below its `remotes/` directory are admitted. The adapter restricts Git to its
file protocol, refuses URL rewrites and redirected checkout paths, and bounds
transport calls to 25 seconds. It never sends desktop notifications.
Update still needs confirmation or `--yes`, and restores the old checkout if
the new manifest ID is invalid.

Production bootstrap, live system and private-state recovery, and actual
upstream transport remain on `manage`. Candidate `snapshot` and `update` can
write the module copy; never point them at the real checkout to try them out.

## Local verification

From this directory, with Blood 0.0.19, Bash 4+, jq, Git, Python 3.11+, GNU
coreutils, and `flock` on Linux:

```sh
~/.local/bin/blood check
~/.local/bin/blood --frozen test
~/.local/bin/blood --frozen lint
~/.local/bin/blood --frozen build omarchy_manage.main -o .blood/omarchy-manage-plan
TMPDIR="$PWD/.blood" OMARCHY_BLOOD_PLAN="$PWD/.blood/omarchy-manage-plan" \
  python3 -B compare_file_reconciliation.py -v
```

The differential tests use two fresh module copies and compare status, stdout,
stderr, file contents, modes, backups, Git objects, lock revisions and checkout
state. Plugin transport tests use local bare repositories, including an absent
remote and a diverged history; no external origin is contacted. On macOS, use
Bash 4+ and GNU coreutils in PATH; if `flock` is unavailable the harness uses a
fixture wrapper around Python's real advisory lock. The separate Linux tests in
`tests/test_meshify_omarchy_manage.py` stay unchanged.

The Blood models cover 32 file/inventory cases, a 128-state, 320-edge plugin
admission graph, and a 10-state, 9-edge plugin update protocol. Mutations must
be detected for bypassing link, backup, inventory, checkout, transport,
ancestry, confirmation, and manifest gates. The models do not prove filesystem
or Git effects.

The full fixtures ran on Apple Silicon macOS. An already running local
OrbStack daemon provided a cached `nixos/nix:2.31.2` Linux aarch64 image.
With no network, host mounts, or image pulls, the Git adapter passed a smoke
test for URL refusal, clone, list, and fetch against an empty bare fixture.
The image lacked Blood, jq, Python and util-linux flock, so it could not run
the full candidate suite. Native Linux build and acceptance, real panel
generation, and live package/service/keyring and upstream transport remain
unverified. Keep the production entrypoint.
