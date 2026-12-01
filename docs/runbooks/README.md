---
purpose: Index operational recovery runbooks for this repository.
applies_to: Choosing which runbook to read for a host, secret, or automation failure.
entrypoint: Use the table row that matches the failure.
verification: Follow the linked runbook and run its named live check.
update_when: A runbook is added, renamed, or changes ownership.
---

# Runbooks

Operational runbooks for the dotfiles infrastructure.

## Index

| Runbook                                                            | When to use                                                                 |
| ------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| [rebuild-failure.md](rebuild-failure.md)                           | `darwin-rebuild` or `nixos-rebuild` fails                                   |
| [candidate-ci.md](candidate-ci.md)                                 | Publish to main after local checks; deploy only green main revisions        |
| [deploy-nuc.md](deploy-nuc.md)                                     | Deploying to the NUC server via deploy-rs                                   |
| [meshify-bios-update.md](meshify-bios-update.md)                   | Updating Meshify's ASUS PRIME X570-P BIOS locally                           |
| [macbook-dock-displays.md](macbook-dock-displays.md)               | Comparing a failed MacBook dock/display connection with a working baseline  |
| [dell-dock-firmware.md](dell-dock-firmware.md)                     | Dell WD19TB drops power/displays, or its firmware needs updating from a Mac |
| [tinytouch-macos.md](tinytouch-macos.md)                           | Installing or restoring tinyTouch HID pairing on either Mac                 |
| [renovate.md](renovate.md)                                         | Renovate is quiet, noisy, or its Action is failing                          |
| [secret-rotation.md](secret-rotation.md)                           | Rotating secrets managed by agenix                                          |
| [remove-installer-nix-profile.md](remove-installer-nix-profile.md) | `nix` resolves to a stale installer profile instead of system nix           |
| [raycast-auto-update.md](raycast-auto-update.md)                   | Raycast updates fail or repeatedly offer Install Manually                   |
