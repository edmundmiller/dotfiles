# Home Assistant

- Declarative YAML belongs to Family Ops Alchemy under `infra/home-assistant/`.
  Keep the native runtime, agenix, filesystem provisioning, PostgreSQL and
  restic here. Preserve UI include files, config entries and `.storage`.
- Cutover is pending. Publishing, deploying this host patch and live HA writes
  each need Edmund's explicit approval. Never deploy this patch alone:
  `_family-ops.nix` refuses startup without the separately installed Alchemy links.
- Keep the Nix YAML writer, orphan sweeper, reloader and device-area writer absent.
  The retired `--ha-reload` route refuses writes; use the Family Ops release gate.
- Credentials are runtime-only. Use the `hass-config-flow` skill for API access;
  avoid tokens in SSH command arguments or printed state.
- Native HA backup integration is intentionally disabled: nightly restic covers
  `/var/lib/hass`; see [README.md](README.md). Removing that config is not a fix.
- `.storage` is HA's state database, not an editing interface. Use supported APIs
  for live state and config-entry operations.
- ZHA uses ZBT-2; sleepy devices need a mesh router before pairing. See
  [Zigbee mesh](docs/zigbee-mesh.md).
- `hass-cli info` uses a deprecated endpoint; do not treat its failure as an HA
  outage. `hass-cli -o json` works for filtered entity/device/area reads.
- For `climate.master_suite` unavailability, follow the
  [recurrence capture procedure](README.md#climate-recurrence-diagnostics).

For domain work, use the Family Ops sources and their scoped guidance. Architecture research
has an optional [targeted guide](docs/public-config-patterns.md).

Run `hey check modules/services/hass` for infrastructure or custom-component
changes. Live API reads supplement evaluation; service calls and config-entry
writes need explicit authorization.
