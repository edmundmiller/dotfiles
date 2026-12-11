# Herdr deployment

Activation reconciles only managed leaves. Preserve other preferences, shipped
assets, sessions, worktrees, app state, generated files and the signed native
bundle. Activation must not install missing binaries over the network.

Keep the old-agent-hook cleanup: it removes obsolete socket integrations
without changing native OSC 7501 reporting. Native Herdr owns its palette
independently of Ghostty and Pi.

Run `hey check modules/shell/herdr config/herdr` and the native CLI/config
behavior tests; add Darwin evaluation for cross-module wiring changes. Live
session commands need authority.
