# Zed settings

`settings.json` holds the Zed preferences Nix owns. On activation, Home
Manager merges it into the writable `~/.config/zed/settings.json`: declared
keys win, and keys Zed writes itself stay. Keep runtime state out of this file,
such as agent servers, MCP servers, and model favorites, or every rebuild
resets it. `keymap.json` merges into the live keymap by `context`; declared
bindings win and bindings added in Zed stay. The merge rewrites the live
files as plain JSON, so their comments are dropped.

Verify with `hey check config/zed modules/editors/zed` and
`hey check --platform darwin` before Mac activation.
