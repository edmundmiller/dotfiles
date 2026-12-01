# Sleep lifecycle

`default.nix` owns scenes/wake tracking; `focus.nix` owns shared Sleep Focus
readiness; `wake_up_at.nix` owns alarm-relative scheduling. [README.md](README.md) and the
[ADR](../../docs/adr/0001-alarm-driven-circadian-sleep-lifecycle.md) explain the flow.

- Owns `input_boolean.goodnight`, `edmund_awake`, and `monica_awake`.
- Phases: Winding Down → Get Ready for Bed → Good Night → Sleep → Good Morning.
  Winding Down is soft cueing, not goodnight state or house shutdown.
- Edmund's Eight Sleep alarm while home drives timing. Ideal wake is alarm minus
  30 minutes; Sleep is six 90-minute cycles earlier. Winding Down is Sleep minus
  60 minutes; Good Night is Sleep minus 15 minutes; Get Ready for Bed is ten
  minutes before Good Night.
- Homeostasis checks every five minutes from 8 PM to midnight, once per phase
  per night. Shared-room phases require everyone home to be Sleep-ready for two
  minutes. `sleep_homeostasis_test_tick` with ISO8601 `now` exercises real actions,
  so firing it is not read-only verification.
- iOS next-alarm sync is disabled pending a helper/Shortcut bridge. Eight Sleep
  refreshes every two minutes from 7:30 to 11 PM while Edmund is home. Edmund's
  named Sleep Focus exit stops his Eight Sleep side from 6 to 9 AM; Monica uses
  her own named Sleep exit for the same independent side handling.
- Wake signals set per-person booleans for other consumers, never shared routines.
  Shared Sleep requires everyone currently home to enter named Sleep Focus, with
  its bedtime time window and recent phone reports. Automatic Good Morning needs
  both people home, named Sleep exits and fresh Walking, with a 30-second recheck
  and no morning clock cutoff. Runtime-only helpers discard session and movement
  evidence after HA restart. Manual/voice controls remain unrestricted. See the
  README for freshness, ordering, offline and restart behavior.

Consumers include ambient presence, `modes.nix`/`everything_off`, lighting,
climate, vacation, and the GoodMorning voice intent. Preserve their helper
contracts when changing phases; retired "Ignite"/In Bed aliases are not canonical.

Run `hey check modules/services/hass/_domains/sleep` and the parent HA automation
assertion for lifecycle changes. Treat `sleep_homeostasis_test_tick` as a live
action: use it only after deployment with explicit device-action authorization.
