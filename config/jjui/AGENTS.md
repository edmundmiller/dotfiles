# jjui

`config.toml` deploys to `~/.config/jjui/config.toml`; its custom commands depend
on aliases in `config/jj/config.toml`. Use `key_sequence` for multi-key commands;
leader keys are deprecated.

In Lua commands, call `revisions.refresh()` after state-changing jj commands and
`suspend()` before external programs. Run `jjui --check-config` against the
repository config before testing state-changing custom commands in a disposable
jj repository.
