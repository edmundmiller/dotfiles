# Claude module

Settings are a writable bootstrap from `config/claude/settings.json`,
three-way merged against the last applied template, so runtime writes
(auto-mode, "always allow" rules, `/config` toggles, plugins, Herdr/runtime
hooks) survive rebuilds. Template scalars win; dropping a key or list entry
from the template removes it on the next rebuild. Put runtime hooks such as
Herdr's in the writable settings, not the template. A live writable settings
file is not source-of-truth evidence.
See [pstack integration](../../../docs/agents/pstack.md) for usage and pin updates.

T3 Claude providers follow `claude.package.enable` on activation; restart T3 if
it keeps the previous path. A pstack-only setup (as on NUC) does not sync T3 and
leaves permissions, hooks, instructions and MCP untouched.

Claude skills are links into `~/.agents/skills`; do not duplicate the full
catalog under `~/.claude/skills`. `skills/flake.nix` owns shared skill sources
and selection.

Run `python3 -m unittest tests.test_agent_instruction_wiring` and
`hey check modules/agents/claude config/claude` for bootstrap or skill-link
changes.
