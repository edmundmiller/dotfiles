# Shared agent configuration

Keep `core.md` to cross-runtime invariants; task procedures belong in skills
or scoped guides, and a repeatable workflow belongs in a skill. Do not copy
unslop writing rules from `skills/catalog/unslop/` into `core.md`.
Do not add predefined subagent roles; agents design subagents per task.

- Global skills: see [skills guidance](../../skills/AGENTS.md).
- Dotfiles-only skills: `.agents/skills/`; excluded from global deployment.
- Runtimes use their native scoped instructions, skills, hooks, and checks.
  Package and runtime deployment belong to the matching `modules/agents/`
  module.

For shared instruction or deployment changes, run
`python3 -m unittest tests.test_agent_instruction_wiring tests.test_agent_response_contract`,
then `hey check` on the task-owned paths.
