# Pi module

General Pi settings/packages belong in `config/pi/settings.jsonc`
([guide](../../../config/pi/AGENTS.md)); binary pins belong in `overlays/pi/`.

`~/.pi/agent` mixes managed symlinks with mutable Pi caches; change the
repository source for durable defaults. The `pi-runtime-drift` pre-push hook
only warns. Authorized repairs use `hey re` or `pi update --extensions`; never
use `pi update --extensions` as a source check.

Checks: `bash modules/agents/pi/test-settings-json.sh` for rendered config,
then `hey check modules/agents/pi config/pi` for package, link, or
shell-wiring changes.
