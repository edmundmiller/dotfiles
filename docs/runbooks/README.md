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

| Runbook                                                                      | When to use                                                                         |
| ---------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| [rebuild-failure.md](rebuild-failure.md)                                     | `darwin-rebuild` or `nixos-rebuild` fails                                           |
| [candidate-ci.md](candidate-ci.md)                                           | Publish to main after local checks; deploy only green main revisions                |
| [deploy-nuc.md](deploy-nuc.md)                                               | Deploying to the NUC server with `hey nuc`                                          |
| [home-network.md](home-network.md)                                           | Gateway access, LAN hairpins, waking Meshify, Steam Deck streaming or ASUS DSC      |
| [meshify-bios-update.md](meshify-bios-update.md)                             | Updating Meshify's ASUS PRIME X570-P BIOS locally                                   |
| [meshify-galactic-racer-quit-crash.md](meshify-galactic-racer-quit-crash.md) | Galactic Racer (Steam 4078430) crashes on quit under Proton; mute popups or revisit |
| [macbook-dock-displays.md](macbook-dock-displays.md)                         | Comparing a failed MacBook dock/display connection with a working baseline          |
| [dell-dock-firmware.md](dell-dock-firmware.md)                               | Dell WD19TB drops power/displays, no signal on lid close, or needs firmware         |
| [tinytouch-macos.md](tinytouch-macos.md)                                     | Installing or restoring tinyTouch HID pairing on either Mac                         |
| [renovate.md](renovate.md)                                                   | Renovate is quiet, noisy, or its Action is failing                                  |
| [secret-rotation.md](secret-rotation.md)                                     | Rotating secrets managed by agenix                                                  |
| [remove-installer-nix-profile.md](remove-installer-nix-profile.md)           | `nix` resolves to a stale installer profile instead of system nix                   |
| [raycast-auto-update.md](raycast-auto-update.md)                             | Raycast updates fail or repeatedly offer Install Manually                           |
| [amp-self-hosted-orbs.md](amp-self-hosted-orbs.md)                           | Provisioning or operating self-hosted Amp orb providers                             |
| [determinate-darwin.md](determinate-darwin.md)                               | Migrating a Mac to Determinate Nix or recovering to upstream                        |
| [discrawl-r2-backup.md](discrawl-r2-backup.md)                               | Backing up or restoring the Discrawl archive in R2                                  |
| [screentime-r2-backup.md](screentime-r2-backup.md)                           | Backing up or restoring macOS app-usage history in R2                               |
| [macos-indexing.md](macos-indexing.md)                                       | Spotlight indexes development churn or source backups are missing                   |
| [meeting-busylight.md](meeting-busylight.md)                                 | The Busylight/Luxafor status light does not follow meetings                         |
| [skillkit-amp-pi.md](skillkit-amp-pi.md)                                     | Skillkit loses its Amp/Pi patch after a reinstall                                   |
| [spaceman.md](spaceman.md)                                                   | Installing or operating Spaceman workspaces on the Macs                             |
| [pi-roam-seqera-studios.md](pi-roam-seqera-studios.md)                       | Running Pi Roam sessions inside a Seqera Studio over SSH                            |
