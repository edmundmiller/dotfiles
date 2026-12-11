# Ghostty

Option details: the `ghostty-config` skill. Keybinding changes need a full Ghostty restart; colors and fonts support reload.

Ghostty opens a plain shell on every platform. Herdr is a separate, installer-owned native app under `~/.config/herdr-app`; preserve its signed bundle unchanged.

Run `hey check modules/desktop/term/ghostty config/ghostty` for generated configuration. Source checks do not change the running app: apply requested host configuration through activation, then restart Ghostty when needed.
