# Dotfiles

macOS and NixOS configuration managed with Nix, plus Arch/Omarchy on Meshify.
Complete the requested local work, including resolving failures caused by the
change. Make routine decisions autonomously; ask when an unresolved choice
changes the outcome or authority.
Preserve unrelated work in the assigned checkout.

- At session start, run `mise run agent:context` once from the repository root. If mise is unavailable, run `./bin/hey.d/agent/context` directly. Read the reported host guide before host operations. The command is read-only and needs neither Nix nor credentials; `FLAKE_HOST` selects a deployment target, never the executor.

Apply explicit user instructions first, then the nearest scoped `AGENTS.md`,
then its parents. Scope follows the behavior's owner, not only the edited path:
read an owner's guide when changing its callers or deployment wiring. Keep
changing facts in their source files; this guide should route to them, not copy
their inventories.

## Boundaries

- A request to change the user's machines authorizes the activation, rebuilds,
  package installs, and service restarts needed to apply it. Complete and verify
  those steps without asking again. Leave unrelated pending drift alone. Stop
  only for a password or credential you cannot satisfy, and state exactly what
  is needed in one line. Publication, secret rotation, destructive cleanup, and
  changes outside the requested host work still need their own authorization.
- Every NUC deployment preserves HA by default. A systemd HA reload sends SIGHUP
  and restarts HA. If the requested change needs that restart, use the manual
  exact-revision restart path with the original request as its authority reference.
  If unrelated drift triggers the guard, isolate the requested change instead.
  Reloadable automation/script/scene changes use HA's own reload services after
  switch. Keep SIGHUP unchanged. See [HA deployment safety](docs/runbooks/deploy-nuc.md#ha-preservation-and-configuration-reloads).
- Publication follows the [main-first workflow](docs/runbooks/candidate-ci.md):
  affected local checks, a normal main push, then hosted CI. NUC rollout selects
  only green main revisions. No PR or cross-task publication slot is required.
  Respect live rules; the runbook's approved cutover is required before using
  direct-main publication where required pre-push statuses still apply.
- Use `hey` for guarded system operations: `hey re` / `hey rebuild` for Darwin,
  `hey nuc` for NUC deployment, and `hey skills-update` / `hey skills-sync` for
  catalog updates. Details: [command policy](docs/adr/0001-agent-command-policy.md).
  `hey` forwards to project-local `mise run`; equivalent mise tasks are supported.
  Run from this checkout or use `mise --cd <checkout> run <task>`.
- Load the `hey-rebuilds` skill before running `hey re` or another rebuild.
- Edit repository sources, not generated files or deployed Nix store symlinks.
  Some agent configs are intentionally writable; their scoped guides identify them.
- Keep decrypted secrets out of Git, logs, command arguments, and Nix output.

## Task routes

- Issues/specs: use `br` from the repository root; see [issue tracker](docs/agents/issue-tracker.md) and [triage labels](docs/agents/triage-labels.md).
- Domain context: [CONTEXT.md](CONTEXT.md) and relevant [ADRs](docs/adr/); see [domain guidance](docs/agents/domain.md).
- Agent configuration: [config/agents](config/agents/AGENTS.md).
- Skills and selection: [skills](skills/AGENTS.md). Read matching dotfiles-only skills under `.agents/skills/` directly if the runtime does not discover that directory.
- Repository instructions belong in `AGENTS.md`, and repo-specific skills in `.agents/skills/`. Prek rejects `CLAUDE.md` files and repository `.pi/skills/` or `.claude/skills/` entries. Global runtime deployment paths are separate.
- Writing: load [unslop](skills/catalog/unslop/SKILL.md) when drafting
  user-visible prose. Distinct from `deslop`, `anti-slop`, and `no-ai-slop`.
  Pin and refresh notes: [docs/agents/unslop.md](docs/agents/unslop.md).
- Oxlint: default hook is anti-slop. Opt-in English Jev rules:
  [docs/agents/oxlint.md](docs/agents/oxlint.md).
- Incremental code quality: turn repeatable syntactic mistakes found while fixing or reviewing task code into [tested advisory ast-grep rules](docs/validation.md#growing-the-advisory-rules) when existing checks do not cover them.
- Packages/overlays: use their scoped guides; `pkg-list` shows harnessed units.
- Host operations: [guardrails](docs/agent-guardrails.md) and the host's scoped
  guide; [NUC runbook](docs/runbooks/deploy-nuc.md) for remote deployment.
- Multi-session handoff or landing: [workflow](AGENT_WORKFLOW.md).
- Canonical docs use seven-line YAML summaries under `docs/` for discovery.

Use the narrowest check that covers the change:

- `hey check path...` checks task-owned paths in a shared dirty checkout.
- `hey check` checks every changed path; `hey check --full` runs the portable suite.
- `hey check --platform <suite>` adds explicit host or VM validation.
- `pkg-check <unit>` checks a carried upstream package or patch against fresh source.

All `hey check` validation modes use a disposable snapshot without changing source or
staging. `hey check --plan` shows routing. See [validation](docs/validation.md)
for CI parity, setup, and exclusions. Read-only tasks need no completion check.
Repair task-caused failures, report unrelated or unavailable checks honestly,
and rerun checks after changing their inputs.

## Correction rules

Each repeated correction gets a rule and the thing that enforces it. Add a row
when the operator corrects an agent; if the rule already exists and nothing
enforced it, move enforcement up (architecture, check, test) in the same change.
Drop a row once its mistake can no longer happen.

| Rule                                                                           | Enforced by                                                                                                                                                                                                                    |
| ------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `~/.claude/skills` migration runs once; never add per-owner exceptions         | Architecture: `remove-legacy-claude-skills` stops once its backup exists; `tests/test_legacy_claude_skills_activation.py`                                                                                                      |
| Native binaries keep their real process name (no `.NAME-wrapped`)              | Blocking ast-grep `nix-wrapprogram-process-name` (pre-commit hook and `ast-grep-tests` check); `overlays/process-names.nix` for upstream packages                                                                              |
| Shared Darwin modules omit NixOS-only options with `optionalAttrs`, not `mkIf` | Advisory ast-grep `nix-darwin-mkif-option`; platform-guard trait                                                                                                                                                               |
| Repo instructions live in `AGENTS.md`; repo skills in `.agents/skills/`        | Prek hooks (`hey check`, CI)                                                                                                                                                                                                   |
| Activate hosts only from the main checkout, never an agent worktree            | `bin/hey.d/rebuild` refuses other checkouts; `RebuildSourceGuardTests` in `tests/test_mise_tasks.py`                                                                                                                           |
| One heavy `hey` run per machine; never start checks or rebuilds in parallel    | Architecture: `hey check` and `hey re` queue on `hey.lock` in the main checkout (`bin/hey.d/.lib/machine-lock`, `MachineLockTests` in `tests/test_mise_tasks.py`); Bend compiles inside Nix builds queue on the wrapper's lock |
| No `match` on string literals in hey's Bend sources                            | `packages/hey/default.nix` fails the build and names `Cli.route`, `Cli.choose` or `task-text.bend`                                                                                                                             |
| Read a background check's verdict from its log, never from the process list    | `hey check` ends its log with `hey check: exit N`; `CheckLogTests` in `tests/test_mise_tasks.py`                                                                                                                               |
| A rebuild whose activation could not place files is a failure                  | `bin/hey.d/rebuild` exits 1; `RebuildSourceGuardTests` in `tests/test_mise_tasks.py`                                                                                                                                           |

## Spring-cleaning history

For questions about former keybindings, tools, configuration or workflows, use the commit map below rather than assuming deleted files never existed. Distinguish historical bindings from supported ones; this history does not authorize restoring retired functionality. Current native Herdr bindings live under `config/herdr/native/`, including `keys.json` and `mods/dotfiles-prefix/`; Ghostty bindings live in `config/ghostty/keybindings.conf` and its owning module.

The seven-commit batch spans `afe25148..ef571fdd`:

- `fc20529b` canonicalizes agent context. Former `CLAUDE.md` instructions and generic upstream Claude docs were removed; repository skills moved to `.agents/skills/` with deterministic prek path guards.
- `3202af00` retires Linux desktop stacks and Meshify's NixOS fallback. Look before this commit for `config/sxhkd/sxhkdrc`, BSPWM/GNOME configuration, Rofi helpers and st wiring. Meshify hardware/storage records remain; current recovery lives under `hosts/meshify/omarchy/`.
- `a63fb771` retires legacy Herdr while preserving native Herdr. Look before it for `config/herdr/config.toml` keybindings, `workspace-manager.yml`, old plugins, Review Box adapters and the legacy Ghostty frontend. The old Pi palettes remain standalone themes.
- `e96b9dbd` retires tmux/cmux, Opensessions, Jmux, dmux and workmux, including Mac/NUC selections. Look before it for `config/tmux/config`, `config/tmux/which-key.yaml`, `modules/shell/tmux/` and session/worktree helpers. Scratchpad, daily notes and Pi worktree naming remain independent of tmux.
- `35bd0283` refreshes host setup and guarded recovery guidance, replacing obsolete README inventories and the manual Homebrew activation workaround.
- `e45864bc` archived ADE, tmux/cmux and Review Box designs under `docs/archive/workflows/`; that archive was later deleted. Read it with `git show e45864bc:docs/archive/workflows/<path>`.
- `ef571fdd` moves root `MISSION.md`, `NOTES.md` and `RESOURCES.md` under `lessons/`.

Read a removed file from its removal commit's parent, for example `git show e96b9dbd^:config/tmux/which-key.yaml`; use `git show e96b9dbd -- <path>` for the removal rationale and diff. If commit IDs change after restacking, locate the subjects with `git log --all --oneline`. Legacy themes, including Alucard on UNAS, remain supported outside their retired desktop/tmux integrations.
