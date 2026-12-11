# Obsidian headless sync

Do not run headless sync and Obsidian Desktop Sync on the same device.

`mirror-remote` also reverts local changes, so it is destructive; pick it only
with explicit approval. Do not run sync or `mirror-remote` as a config test;
both can change vault data.

Checks: for mode/path guard changes, run
`nix build .#checks.aarch64-darwin.obsidian-sync-safety-assertions` on Darwin.
For repository routing, run `hey check modules/services/obsidian-sync`.
