# Herdr configuration

The official installer owns the signed `herdr-app` bundle and `hc`; never download, patch or re-sign them from Nix.

Read the running app's `~/.config/herdr-app/AGENTS.md` and generated typings before changing mods. Run `herdr-app check <mod-folder>` after every mod edit. Keep whole-directory mod links so relative imports resolve within their canonical directory.

Preserve unowned preferences, shipped layouts/mods, generated instructions, typings, layout click state and runtime documents. App commands own space/tab structure.

Preserve checkouts, bookmarks and receipts; defer unsupported lifecycle operations rather than bypassing clean-workspace, closed-PR or typed-abandonment protections.

Run `hey check config/herdr modules/shell/herdr` plus focused native behavior tests. Requested host changes include necessary live app commands and runtime restarts; preserve unrelated session state. See [README.md](README.md) for usage and recovery.
