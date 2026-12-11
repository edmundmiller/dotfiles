# Flue observability

This is the Node Flue application for bounded Renovate patch repair. The
[runbook](../docs/agents/flue-observability.md) covers commands, accounting
semantics and coverage limits; verify with `hey check .flue packages/flue-evlog`.

- Install instrumentation once in `app.ts`, never inside an agent initializer.
- Emit one terminal wide event per model call, tool, task, and operation.
- Preserve Flue's IDs and measured durations. Costs are estimates, not invoices.
- Keep the explicit field allowlist in `../packages/flue-evlog/src/index.ts`. Never record prompts,
  responses, reasoning, tool arguments/results, raw errors, or environment dumps.
- Use `c.get("log")` and grouped context for HTTP handlers. Use structured safe
  errors at that boundary; local CLI validation errors may use ordinary errors.
- Do not sample accounting records.
- Keep `.flue/observability.ts` as application policy: the adapter owns events
  and accounting; this app owns storage and CI metadata.
- Logging guidance lives in `../skills/catalog/review-logging-patterns`,
  `build-audit-logs`, and `analyze-logs`. Do not run an ad hoc skills installer.
- Repair only the allowed patch stack. Telemetry does not authorize more tools,
  broader file writes, model-driven publication, deployments, or credential access.
