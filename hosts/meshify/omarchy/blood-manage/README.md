# Omarchy Blood planner

`../manage` defaults to this planner. The original Bash implementation remains
as the bootstrap path for a fresh Arch host and as the rollback:

```sh
MESHIFY_OMARCHY_ENGINE=bash ./hosts/meshify/omarchy/manage restore
```

That is a selector, not an automatic retry: select the engine again on the
next invocation. Unset or `MESHIFY_OMARCHY_ENGINE=blood` checks the planner's
`meshify-omarchy-plan-v1` handshake before taking a lock or making changes, and
prints the selected engine. A missing or incompatible planner is an error,
not a switch to Bash.

## Production path

On non-Nix Linux, with Bash, GNU coreutils, curl, tar, Clang and LLD, run
`./hosts/meshify/omarchy/setup-omarchy-blood` **only when authorized to install**.
The installer selects the Linux architecture and verifies the pinned Blood
0.0.19 release SHA-256 before unpacking or running it. It builds from this
checkout without test dependencies or a Git mirror, checks the protocol and
atomically replaces the executable at
`$HOME/.local/libexec/meshify-omarchy/omarchy-manage-plan`. It never changes the
selector. `OMARCHY_BLOOD_PLAN` can name an absolute alternate executable, for
example in a disposable build. The default location is relative to the calling
user's HOME, not `--home`.

After installation and separate permission to exercise Meshify, start from the
dotfiles root with:

```sh
GIT_ALLOW_PROTOCOL='' MESHIFY_OMARCHY_ENGINE=blood ./hosts/meshify/omarchy/manage check --no-system --no-secrets
```

This exercises the installed executable, handshake, manifest, local checkout
and declared file checks on the real architecture without Git transport, a
mutation lock, host activation, or secret/keyring retrieval. As with Bash,
private file mode and JSON checks can still inspect existing local private
files. The check can use temporary panel staging; it does not write managed
files. It does not certify restore, system integration or upstream transport.
Rollback: replace `MESHIFY_OMARCHY_ENGINE=blood` with
`MESHIFY_OMARCHY_ENGINE=bash` on the next invocation.

The selected production path supports check, restore, snapshot, outdated and
update, with the same Linux adapters and options as Bash. Blood plans file
reconciliation, the snapshot inventory gate, plugin drift, clone/fetch
admission, upstream classification and update transitions. Bash still owns
metadata parsing, system/private-state effects, Git execution and the lock.
An update needs confirmation and the new manifest and applicable Omarchy
validation before advancing the lock. `SIGINT`/`SIGTERM` stop the selected
engine; if checkout was underway and the old pin is still locked, it attempts
local checkout recovery before releasing the mutation lock. An already
committed lock is not undone. Recovery failure names the prior revision rather
than hiding it. This is not a transaction for arbitrary concurrent writers or
uncatchable signals.

Intentional clone difference: an existing symlinked Git checkout is observed
as Bash observes it in production. A fresh clone stages privately and publishes
without clobbering a destination that appeared or changed kind, including a
dangling symlink. Failure names the target and cleans up only its own stage.
Fixture transport retains stricter symlink and path-containment rules.

## Disposable verification

`../manage-blood` remains the fixture-only entrypoint. It requires
`--no-system --no-secrets`; to enable fixture Git transport set
`OMARCHY_BLOOD_FIXTURE_ROOT` to an absolute directory containing disposable
module copies, HOME and target home. Only canonical, unescaped `file://` URLs
below its `remotes/` directory are permitted. The fixture adapter refuses URL
rewrites, redirects and notifications. Never point snapshot or update at a
real checkout to try them out.

In this directory with Blood 0.0.19, Bash, Python, Git, jq, GNU utilities and
Linux util-linux `flock`:

```sh
blood check
blood --frozen test -k omarchy_manage
blood --frozen lint
blood --frozen build omarchy_manage.main -o .blood/omarchy-manage-plan
export OMARCHY_BLOOD_PLAN="$PWD/.blood/omarchy-manage-plan"
python3 -B compare_file_reconciliation.py -v
python3 -B compare_production_selector.py -v
python3 -B run_legacy_suite_on_blood.py -v
```

Run the independent Bash oracle from the repository root with
`python3 -B -m unittest discover -s tests -p test_meshify_omarchy_manage.py -v`.
The Blood adapter runs the same tests against copies that select Blood; the
oracle's tests and expectations are unchanged. Do not run the Linux suite
against a real host: use a disposable, network-disconnected container with no
host HOME or sockets mounted. Supply fixture-only `systemctl` and `secret-tool`
commands when the container has no services/keyring; the tests supply their own
scenario-specific command overrides. OpenSSH coverage only uses local `ssh -G`
configuration expansion, not a connection or real keys.

Linux aarch64 evidence was collected in an already-running, local OrbStack
Docker context using cached `nixos/nix:2.31.2`, the pinned Blood and verify
sources from `prototypes/hey-blood/default.nix`, util-linux and GNU tools.
Nix package provisioning was the only networked step. The tests then ran
with its network disconnected, copied sources, a disposable HOME and no host
mounts. The models cover 32 file/inventory cases, a 128-state, 320-edge plugin
admission graph, and a 12-state, 11-edge update graph with gate-bypass mutants.
The fixtures exercise signal recovery, lock release, backup preservation,
rollback and clone refusal at the filesystem/Git boundary, not live effects.

The pinned **x86_64** archive was fetched through Nix and SHA-256 verified; the
installer's x86_64 selection and checksum rejection were exercised with a
fixture. The unmodified arm64 archive built and installed a planner in the
container using a cached archive in place of curl. The x86_64 binary was not
executed. Meshify's checked-in package pins indicate x86_64; the aarch64
container cannot certify the Meshify compiler/runtime.

On Meshify itself (x86_64, 2026-12-25) the installed planner matched Bash for a
fresh restore, repeat restore, drift check and repair into a disposable home
with `--no-system --no-secrets`, including real plugin clones. A live-home
restore with system and secret effects has not been run through Blood.
