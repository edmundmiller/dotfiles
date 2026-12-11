# callstack-diff

`bun.nix` pins dependencies including native Oxc bindings; regenerate it with
bun2nix whenever `bun.lock` changes.

## Evaluation boundary

Raw reports remain ignored/private. Promote only minimized public fixtures and
specific reproducible evidence to deterministic regressions; live complaints
supplement rather than replace those tests.

After `bun run lint` and `bun run test`, run `hey check packages/callstack-diff`
for package and consumer routing. Run live evals (`bun run evals:pi`) only when
explicitly requested; a skipped live case is not passing evidence.
