# Claude sources

`settings.json` is a bootstrap template for writable `~/.claude/settings.json`.
Runtime additions (auto-mode rules, "always allow" entries, `/config` toggles)
survive rebuilds; remove an entry from this template to retire it.
`modules/agents/claude/default.nix` preserves runtime-managed hooks such as
Herdr's integration, and plugin entries that are absent from this template.
Template plugin keys win. Pstack uses the Nix-pinned local `cursor-plugins` marketplace and
native plugin loading. Do not restore retired plugin declarations. The bootstrap
drops those entries when an old settings file still has them. See
[pstack integration](../../docs/agents/pstack.md).

Shared instructions and modes come from `config/agents/`; global skills come
from `skills/catalog/`. Claude loads the core as `~/.claude/CLAUDE.md` while
project `CLAUDE.md` files remain scoped.

`session-budget-hook.py` is the warning-only session budget hook. It exits 0 on
every path, prints nothing when it has nothing to say, and stays silent on
malformed input. Keep it that way: it must never block a prompt or a turn.
Generation warnings use `CLAUDE_GEN_WARN_SOFT` (default 250) and
`CLAUDE_GEN_WARN_HARD` (default 300). A generation is one main-thread assistant
message with a `usage` object. Content blocks with the same `message.id` count
once; rows without an ID count individually. Those warnings run on
`UserPromptSubmit` and `Stop` only. Context checks and the `SessionStart`
stale-resume path are unchanged.
`modules/agents/claude/default.nix` registers it, and template `hooks` entries do
not reach a settings file that already carries runtime hooks.

Use `hey check config/claude modules/agents/claude` for template or wiring
changes. Live `~/.claude/settings.json` is mutable state and is not verification
of the repository template.
