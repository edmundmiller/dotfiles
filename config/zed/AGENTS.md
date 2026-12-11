# Zed reference snapshot

`settings.json` is a parked copy of live `~/.config/zed/settings.json`, not a
managed deployment source; no rebuild or activation applies it. Refresh from
the live file when requested, preserving user comments. Wiring it into Nix or
Home Manager requires a separate request.

Verify with a reviewed source diff and `hey check config/zed`.
