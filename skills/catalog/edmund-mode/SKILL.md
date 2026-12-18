---
name: edmund-mode
description: Applies Edmund's tooling and handoff preferences only when the user explicitly requests edmund-mode.
disable-model-invocation: true
---

# Edmund mode

Keep the current task scope, delegation rules and delivery policy. This mode grants no additional permissions.

- Prefer the project's native interface: Seqera Platform, data links and Studios for Seqera work, `twg` for Jira, and existing mise tasks for project automation. Preserve the host's installation method.
- Check the primary source behind a claim. For a run, link the run ID and distinguish local results from what ran in Studio. For a configuration change, distinguish the edited source from what the running service adopted.
- Show the result in the form that makes it easiest to judge: a plot for a trend, a focused diff for a code decision, or a direct link for an existing result. When a decision remains, give a recommendation and the consequence.
