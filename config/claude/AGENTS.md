# Claude sources

`settings.json` is a bootstrap template; runtime edits to `~/.claude/settings.json`
survive rebuilds. Retire an entry by removing it from this template. Do not
restore retired plugin declarations. See
[pstack integration](../../docs/agents/pstack.md).

Use `hey check config/claude modules/agents/claude` for template or wiring
changes. Live `~/.claude/settings.json` is mutable state and is not verification
of the repository template.
