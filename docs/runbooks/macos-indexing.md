---
purpose: Keep local development churn out of Spotlight without losing source backups.
applies_to: MacTraitor-Pro and Seqeratop development directories.
entrypoint: macos-dev-exclusions
verification: macos-dev-exclusions --check
update_when: macOS exclusion APIs, development roots, or backup policy change.
---

# Development directories stay out of Spotlight

`modules/desktop/macos/indexing.nix` owns the local root list for both Macs.
It includes `~/src`, `~/repos`, `~/Code`, the other configured project roots,
and local agent worktrees. Descendants such as `node_modules`, `.direnv`, and
`target` inherit the exclusion. Remote Amp Orbs do not run on the Mac and need
no Mac exclusion.

The module runs `macos-dev-exclusions` after activation, at login, and hourly.
It skips missing directories without creating them and resolves symlink targets.
Future roots are picked up on the next run. It adds only the declared exclusions
and preserves unrelated Privacy entries. Removing a path from Nix stops managing
it; it does not remove its existing exclusion.

## Privacy changes go through CoreServices

`.metadata_never_index` is unreliable for ordinary folders on current macOS.
Renaming roots to `.noindex` would change physical paths used by Git worktrees
and agents. Editing the protected `VolumeConfiguration.plist` can fail or leave
the running indexer unaware of the change. The previous Seqeratop activation
also used a custom activation phase that nix-darwin does not execute.

The reconciler calls the private CoreServices `_MDSetExclusion` and
`_MDCopyExclusionList` entry points, following
[Screenpipe's implementation](https://github.com/screenpipe/screenpipe/blob/main/crates/screenpipe-core/src/paths.rs).
It checks the returned status and reads back each changed entry. This avoids
editing the database, restarting mds, disabling SIP, or disabling volume indexing.
These APIs are private. A missing symbol, rejected update, or failed read-back
produces an error rather than a pretend exclusion. Activation reports a warning;
the login agent records failures in `~/Library/Logs/macos-dev-exclusions.err.log`.

[Current macOS exclusion behavior](https://eclecticlight.co/2026/01/06/exclude-or-include-items-in-backup-search-icloud-drive-and-quicklook-preview/)
distinguishes indexing exclusions from hiding search-result categories.

## Time Machine still backs up source code

The default `timeMachinePaths` excludes only disposable npm, Bun, uv, pnpm,
Cargo, and mise download caches using `tmutil addexclusion`. macOS already
excludes `~/Library/Caches`. The reconciler verifies with `tmutil isexcluded`.
It does not traverse every repository looking for build directories.

Source roots and worktrees can contain unpushed commits and untracked work, so
they remain backed up. A host can extend
`modules.desktop.macos.indexing.timeMachinePaths` with project roots if another
backup protects them. Exclusions are sticky, follow moved directories, and must
be reapplied after recreation, which the hourly run handles. They do not remove
existing backups or exclude data from local APFS snapshots.

## Verify on each Mac before relying on it

After native Darwin checks and `hey re`, run `macos-dev-exclusions --check`.
This checks the live Privacy list, requires zero `mdfind` results in each project
root, and checks cache backup exclusions. De-indexing may take several minutes.
It never changes exclusions in check mode.

Run `DOTFILES_TEST_SPOTLIGHT=1 python3 -m unittest tests.test_macos_indexing -v`
outside a Nix sandbox for the native integration test. It first requires an
indexed positive control, excludes a temporary project directory, checks that
the control stays searchable and source stays backed up, and removes its test
exclusions afterward. Linux cannot validate these macOS APIs.

To undo a managed Spotlight exclusion, remove it from the Nix list and from
System Settings > Spotlight > Search Privacy. To undo a cache backup exclusion,
remove it from the Nix list and run `tmutil removeexclusion` on that directory.
