# Gatus

Keep runtime credentials out of the Nix store and diagnostics.

Service-owned endpoints come from their `registry.gatus`; only resources without
an owning module are hard-coded here. Adding an alert provider affects options,
`alertingConfig`, `alertsFor`, and runtime secret substitution together.

Email and Notion: keep their stable route descriptions and opt-in durable
producer handoff; `overlays/gatus` carries the required patch. See
[producer persistence and recovery](README.md#durable-gatus-handoff) before
changing identities or queue behavior. Separate local receivers own external
delivery queues, not HA diagnostics or notification polling. Email uses the
Family Ops Worker with a dedicated ingest token, not a Cloudflare admin token.
Preserve FIFO delivery across retries and restarts; recovery cannot pass an
unacknowledged failure. Delivery-health endpoints are dashboard-only.
Follow [the incident setup and recovery contract](README.md#notion-incidents-and-email-notifications)
for database schema, credential scope and ambiguous writes. On uncertain delivery,
retain queue state for operator reconciliation rather than recreating a page or
replaying a blocked email. Provider acceptance does not prove inbox delivery.

Run `hey check modules/services/gatus` for template, registry, or timer changes.
After deployment, read the local `/health` endpoint first. Starting
`gatus-healthcheck-ping.service` writes to Healthchecks and is not a read-only
diagnostic; invoke it only when that external write is authorized and part of
the test.
