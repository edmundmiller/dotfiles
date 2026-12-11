# Zele

When refreshing the pin or patch stack, keep the OAuth client lookup and
missing-browser handling patches. Binary/rename deltas need Git-aware
application, not ordinary unified patches.

`readonly-wrapper.sh` is the installed `zele`; it keeps outbound mail disabled.
For command-policy changes, prove blocked sends fail before any
network-capable code path (extend `readonly-wrapper.test.ts`).

Build the package for pin, patch, lock, or schema changes, then run `hey check`
on `packages/zele`.
