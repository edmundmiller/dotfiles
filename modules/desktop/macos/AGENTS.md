# macOS defaults

`modules.desktop.macos.enable` applies shared `system.defaults` for Darwin
hosts. `default.nix` owns the values; avoid a duplicate settings inventory here.

Use first-class nix-darwin options where available, `CustomUserPreferences`
for domain/key pairs without one. The `nix-darwin-reference` skill covers option
lookup. After authorized `hey re`, inspect the affected value with
`defaults read <domain> <key>`; some settings require logout/restart despite
`activateSettings -u`.

Run `hey check --platform darwin` before activation. `defaults read` is
post-activation evidence for the exact domain/key; it does not validate Nix
option names or prove settings that require logout have taken effect.

## Starting things at login

Nix cannot manage System Settings → Login Items.
macOS keeps that list in a private database.
Only the app itself, or AppleScript through System Events, can change it.

- **Scripts and services we own:** declare a `launchd.user.agents` entry.
  It is versioned, reviewed, and removed with its config.
  It also gives schedules, restarts, and log paths.
  Example: `prune-agent-data` in `modules/shell/mo/default.nix`.
- **Third-party GUI apps:** use the app's own "Launch at login" toggle.
  Do **not** start them from a launchd agent with `open -a`.
  The app's toggle would not know, so it can launch twice.
  It also hides from Login Items, and app updates can reset it.
  Uninstalling the app removes its entry; a fresh Mac needs the toggles set by hand.

To audit entries, run `sfltool dumpbtm`.
