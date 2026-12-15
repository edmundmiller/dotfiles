# Home Assistant

- Credentials are runtime-only. Use the `hass-config-flow` skill for API access;
  avoid tokens in SSH command arguments or printed state.
- Native HA backup integration is intentionally disabled: nightly restic covers
  `/var/lib/hass`; see [README.md](README.md). Removing that config is not a fix.
- For automation, script or scene changes alone, use `scripts/nuc_shipping.py` with `request --ha-reload` at the published task SHA. Keep that SHA when main advances. Leave package pins and unrelated host changes alone.
- Deploy with HA preservation enabled. An HA restart needs Edmund Miller's
  explicit approval for that deployment's restart (chat approval is enough);
  general shipping permission is insufficient. Record the exact target revision
  and approval reference, use the manual exact-revision path, and isolate
  unrelated drift rather than restarting HA for it. See the
  [deployment contract](../../../docs/runbooks/deploy-nuc.md#ha-preservation-and-configuration-reloads).
- `.storage` is HA's state database, not an editing interface. Use supported APIs
  for live state and config-entry operations; Nix remains declarative source.
- ZHA uses ZBT-2; sleepy devices need a mesh router before pairing. See
  [Zigbee mesh](docs/zigbee-mesh.md).
- `hass-cli info` uses a deprecated endpoint; do not treat its failure as an HA
  outage. `hass-cli -o json` works for filtered entity/device/area reads.
- For `climate.master_suite` unavailability, follow the
  [recurrence capture procedure](README.md#climate-recurrence-diagnostics).

For domain work, use [_domains guidance](_domains/AGENTS.md) and the
`home-assistant-best-practices` / `hass-declarative` skills. Architecture research
has an optional [targeted guide](docs/public-config-patterns.md).

Run `hey check modules/services/hass` for infrastructure or custom-component
changes. Live API reads supplement evaluation; service calls and config-entry
writes need explicit authorization.
