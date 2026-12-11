# macOS defaults

`default.nix` owns the values; don't duplicate them here. Use first-class
nix-darwin options where they exist (see the `nix-darwin-reference` skill),
`CustomUserPreferences` only for domain/key pairs without one.

Run `hey check --platform darwin` before activation. After authorized `hey re`,
check the value with `defaults read <domain> <key>`. That is post-activation
evidence only: it doesn't validate option names, and some settings need
logout/restart even after `activateSettings -u`.

## Starting things at login

Nix cannot manage System Settings → Login Items; macOS keeps them in a private
database only the app or System Events AppleScript can change.

- **Scripts and services we own:** declare a `launchd.user.agents` entry
  (versioned, removed with its config, gives schedules, restarts and logs).
  Example: `prune-agent-data` in `modules/shell/mo/default.nix`.
- **Third-party GUI apps:** use the app's own "Launch at login" toggle. Do
  **not** start them from a launchd agent with `open -a`: it can double-launch,
  hides from Login Items, and app updates can reset it. A fresh Mac needs the
  toggles set by hand.

Audit entries with `sfltool dumpbtm`.
