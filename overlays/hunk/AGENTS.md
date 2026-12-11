# Hunk overlay

Regenerate patches from the pinned upstream tree. The `nix-package-patching`
skill covers that workflow. Provider additions need their
actual marker contract covered: e.g. `hunk/last-codex-turn.json` resolves through
`last-agent-turn` to the Codex patch/label, not just a shared abstraction.
Require a test of the provider-specific marker path.

Run `pkg-check hunk` for every tag, lock, or patch change and run `hey check` on
`overlays/hunk` for repository consumers.
