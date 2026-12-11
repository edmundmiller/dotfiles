# HA domains

Append automation/scene lists with `lib.mkAfter`; scripts/helpers are attribute
sets. UI toggles are temporary, not durable enablement policy.

Scenes assert complete desired states; scripts own sequences/service calls;
automations own triggers/conditions. Dynamic waits, notifications, tracking,
and simple timed toggles need not be forced into scenes.

## Cross-domain contracts

- `sleep/` owns `goodnight` and per-person awake booleans; `sleep/focus.nix`
  owns readiness and freshness. Shared named Sleep Focus exits plus fresh
  Walking, or manual/voice requests, can run Good Morning; bed-presence
  heuristics cannot.
- `vacation.nix` owns `vacation_mode`; ambient skips ordinary leave-home behavior
  during vacation. `modes.nix` owns guest/DND state and `everything_off`.
- Cleaning remains fail-closed: saved-map IDs are required before enablement;
  restored HA timestamps are not fresh iPhone verification. Preserve the bounded
  scheduler refresh/noon retry, arrival docking, and mission success tracking.
- Apple TV `start_off` stays enabled. `script.tv_on` connects the remote, waits
  for availability, then powers on the player. Every off path powers off the
  player before disconnecting the remote to avoid CEC wakeups.
- Adaptive Lighting manual takeover pauses adaptation for that light. Bedtime
  scenes enable sleep mode; Good Morning disables it. Scheduled cleanup respects
  Goodnight so sleeping in does not brighten the lights.

## Climate safety

`climate.nix` is the sole HA thermostat policy. Precedence: Vacation → two-hour
shared manual override → Away after two hours → Sleep → Home. GPS home or the
home SSID is positive occupancy evidence; ordinary Away requires all signals
away for two hours, and return by either restores Home/Sleep immediately. Stale
SSID home can delay savings, never cause false-away cooling. No continuous
drift correction.

## Checks

Run `hey check modules/services/hass/_domains` first. When merged automation
order, helper identity, or cross-domain contracts need Linux evaluation,
`hey nuc-wt build` prints the snapshot `NUC_WORKTREE_REMOTE_DIR`; on NUC, build
that snapshot's `.#checks.x86_64-linux.ha-automation-assertions`. Deployment and
live device actions need authorization and are separate from eval checks; do not
fire test events as a read-only check. The `hass-declarative` skill covers
manifests, entity identity, and orphan cleanup.
