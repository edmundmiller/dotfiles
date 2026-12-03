# Plannotator settings

`seqeratop.json` is the writable runtime config for seqeratop. The local
`~/.plannotator/config.json` symlink points here, so settings saved in the Inbox
show up in the dotfiles diff. Nix does not manage this file or link.

This is the complete runtime config, including UI preferences and onboarding
state. Browser-only preferences remain in the browser. API keys stay under
`~/.plannotator/secrets/` and are not tracked here. Do not copy that directory
or the Inbox data into this repository.

Plannotator resolves the symlink before replacing its config atomically.
Temporary files from those writes are ignored in this directory. Before running
repository checks, normalize Plannotator's JSON formatting with
`nix fmt -- config/plannotator/seqeratop.json`.

On another checkout, back up the existing runtime config before linking it to
this file. Use a separate JSON file for another host rather than sharing
seqeratop's settings.

To stop tracking live changes without losing the current settings, replace
`~/.plannotator/config.json` with a regular copy of its resolved target. The
original pre-link backup is also kept beside it as
`config.json.before-dotfiles-<timestamp>`.
