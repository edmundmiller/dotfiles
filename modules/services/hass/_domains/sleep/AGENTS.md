# Sleep lifecycle

[README.md](README.md) and the
[ADR](../../docs/adr/0001-alarm-driven-circadian-sleep-lifecycle.md) explain the
flow, freshness, ordering, offline and restart behavior.

- Winding Down is soft circadian cueing, not goodnight state or house shutdown.
- Wake signals set per-person booleans for other consumers, never shared routines.
- Manual/voice controls remain unrestricted; gating applies only to automatic
  routines.
- Consumers include ambient presence, `modes.nix`/`everything_off`, lighting,
  climate, vacation, and the GoodMorning voice intent. Preserve their helper
  contracts when changing phases.
- `sleep_homeostasis_test_tick` with ISO8601 `now` runs real device actions, so
  firing it is not read-only verification. Use it only after deployment with
  explicit device-action authorization.

Run `hey check modules/services/hass/_domains/sleep` and the parent HA automation
assertion for lifecycle changes.
