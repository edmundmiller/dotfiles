# Claude module

Settings are a writable bootstrap from `config/claude/settings.json`,
three-way merged against the last applied template, so runtime writes
(auto-mode, "always allow" rules, `/config` toggles, plugins, Herdr/runtime
hooks) survive rebuilds. Template scalars win; dropping a key or list entry
from the template removes it on the next rebuild. Put runtime hooks such as
Herdr's in the writable settings, not the template. A live writable settings
file is not source-of-truth evidence.

T3 Claude providers follow `claude.package.enable` on activation; restart T3 if
it keeps the previous path. A pstack-only setup (as on NUC) does not sync T3 and
leaves permissions, hooks, instructions and MCP untouched.

`cleanupPeriodDays` is the exception to both rules: it also applies on
pstack-only hosts, and a longer live value beats the template.

Claude skills are links into `~/.agents/skills`; do not duplicate the full
catalog under `~/.claude/skills`. `skills/flake.nix` owns shared skill sources
and selection.

Saved dynamic workflows come from `config/claude/workflows/*.js`, linked per
file into `~/.claude/workflows/` so Claude can still save its own there. Each
file's `meta.name` is its `/<name>` command; keep `meta` a pure literal.

Run `python3 -m unittest tests.test_agent_instruction_wiring` and
`hey check modules/agents/claude config/claude` for bootstrap or skill-link
changes.
