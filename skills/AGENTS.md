# Shared skills catalog

`catalog/<name>/SKILL.md` is enabled globally; dotfiles-only skills belong in
`.agents/skills/`. The [Claude module](../modules/agents/claude/default.nix)
links selected canonical shared copies; do not copy the full catalog there.

## Changes and checks

- Local metadata/content edits need no manufactured lock change. Validate with
  `python3 scripts/validate_skills.py <skill-directory>`.
- Remote sources use pinned `flake = false` inputs with explicit selection.
  `hey skills-update` updates the child lock. `hey skills-sync` syncs the parent
  **and rebuilds the host**: use it without asking again when applying a
  requested host catalog change, not for source-only edits. Child input changes
  need the matching parent sync before deployment.
- Hosted Amp skills are separate copies, not Nix activation targets. For
  done-bundle staging and parity, follow
  [done delivery](../docs/agents/done-delivery.md). Publication needs authorization.
- For remote overlays, use a transform for SKILL.md-only edits, or
  `skills/overlays/<name>/` patches via `pkgs.applyPatches` for bundled resources.
  Patch failure on update must not silently discard local behavior.
- `tests/skill-evals/` owns deterministic scorer contracts and opt-in live
  evaluation. A skipped live case is not behavior evidence.
- Marimo selection is intentionally curated (authoring/conversion, widgets,
  WASM validation, paper implementation, pairing). Metadata cleanup does not
  expand selection.

Use the narrowest check: the validator for a local skill directory,
`hey check skills` for selection or deployment wiring, and `hey skills-update`
only for an intended remote-pin update. `hey skills-sync` is activation, not a
check.
