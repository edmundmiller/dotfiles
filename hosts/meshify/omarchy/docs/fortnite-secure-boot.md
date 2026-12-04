---
purpose: Recover Meshify's working Fortnite installation and explain its trusted boot and anti-cheat setup.
applies_to: Fortnite through Epic's native Linux launcher on Meshify's Omarchy installation.
entrypoint: Check the installed boot backend and security status before changing firmware, keys, or drivers.
verification: Require all 14 security checks, root boot-image verification, working NVIDIA, EAC initialization, and an actual match.
update_when: The boot chain, firmware policy, kernel signing, launcher runtime, or EAC requirements change.
---

# Fortnite, Secure Boot, and Easy Anti-Cheat

On December 4, 2026, Fortnite launched successfully on Meshify through Epic's
native Linux launcher. The official Easy Anti-Cheat service loaded in-game.
The owner confirmed gameplay in a completed match.

This guide records the completed setup and recovery procedure. It does not
make the installation declarative. `./manage restore` does not enroll firmware
keys, migrate the bootloader, restore an Epic session, or install Fortnite.
The manifest's compatibility target is separate from the live versions below.
Do not run a blanket restore to reproduce this setup over unrelated live drift.

## Working versions and paths

These are the versions verified at completion, not permanent version pins.

| Component                               | Verified version or location                                           |
| --------------------------------------- | ---------------------------------------------------------------------- |
| Omarchy                                 | RC channel, `4.6.0rc3-1`                                               |
| Kernel                                  | `linux-omarchy 1:7.3.6-11`, running `7.3.6-11-omarchy`                 |
| Bootloader                              | systemd-boot, `omarchy-boot-systemd 4.6.0rc3-1`, switch active         |
| Secure Boot tooling                     | `omarchy-boot-secure 1.1.3-1`                                          |
| Primary NVIDIA modules                  | `linux-omarchy-nvidia-open 1:7.3.6-11`                                 |
| Secondary Arch kernel's NVIDIA modules  | `nvidia-open 620.73.04-3`                                              |
| GPU and driver                          | RTX 2070 SUPER, `620.73.04`                                            |
| Native Epic launcher                    | `0.127.0+gc5cf008`, `~/Applications/EpicGamesLauncher-x86_64.AppImage` |
| Fortnite                                | `~/Games/Fortnite`, about 38 GB                                        |
| Game build                              | `++Fortnite+Release-43.11-CL-60803671-Windows`                         |
| Launcher-selected compatibility runtime | GE-Proton10-34                                                         |
| Native EAC service                      | `0.1.7`, `/usr/local/bin/easyanticheat_eos`                            |

Fortnite's Linux beta runs the Windows game through Proton. This setup does
not use Heroic, Lutris, a Windows Epic launcher, or an anti-cheat bypass.
Epic's beta announcement excludes tournaments.

## 1. Update Omarchy and replace locally signed DKMS modules

The initial machine ran Omarchy `4.6.0rc2-1`, kernel `7.3.6-5-omarchy`,
Limine, and `nvidia-open-dkms 620.73.04-2`. Epic's readiness check rejected
Secure Boot, lockdown, module signatures, kexec, and IOMMU passthrough policy.
Having IOMMU groups alone did not satisfy the launcher's check.

Use the supported full update path from an unlocked desktop session:

```bash
omarchy channel current
omarchy update
```

The completed update reached RC3 and kernel `7.3.6-11-omarchy`. The setup
replaced `nvidia-open-dkms` with the matching prebuilt
`linux-omarchy-nvidia-open` package. It also installed `extra/nvidia-open` for
the secondary Arch kernel. Both initramfs images rebuilt successfully; no
DKMS remained. Keep module packages matched to their respective kernels.
Do not copy these historical versions into a future partial package upgrade.

The old DKMS modules had a local "DKMS module signing key" signer. EAC needs
recognized signing authorities, so self-signing those modules was not the fix.
Do not run `sbctl sign` over the centrally signed Omarchy loader or kernels.

## 2. Complete the Limine to systemd-boot migration

Secure Boot needed Omarchy's supported systemd-boot path. Leave firmware
Secure Boot disabled while the trial images are unsigned. First inspect:

```bash
omarchy-boot-backend
omarchy boot switch status
```

The migration began with the supported preflight and staging commands:

```bash
sudo omarchy-boot-switch --check
sudo omarchy-boot-switch --yes
```

Omarchy also exposes `omarchy-update-secure-bootloader` through its
**Update > Secure Bootloader** menu. Do not stage another migration if status
already reports `Switch: active`.

Staging installed systemd-boot beside Limine, converted the kernel command
line, backed up ESP state, published both kernels, and enabled
`omarchy-boot-confirm.service`. The one-time EFI BootNext selected **Omarchy
Boot** while Limine remained the persistent fallback. Verify the intended
entry with `efibootmgr`; do not copy historical EFI entry numbers.

Two successful migration boots were required. Check status after each boot.
The first promotes systemd-boot; the second finalizes the migration. Meshify
completed both verification reboots, ending with systemd-boot and
`Switch: active`.

Finalization removed Limine and pre-migration snapshots that lacked the new
boot images. This consequence was approved before proceeding. Do not promise
those old snapshots as a rollback after finalization. During an unfinished
trial, inspect the supported `omarchy boot switch revert` path before the
package-removal phase rather than improvising EFI writes.

### Preserve the separate NixOS ESP

Meshify runs Arch/Omarchy, not NixOS. Its disks still contain an older NixOS
ESP, which this work left untouched. NVMe device numbering changed across
boots. Identify these partitions by PARTUUID, never a remembered `/dev/nvme*`.

| Partition                        | PARTUUID                               |
| -------------------------------- | -------------------------------------- |
| Omarchy ESP mounted at `/boot`   | `d1e5045c-0c80-488c-91cc-ec0b916d79a6` |
| Separate old NixOS ESP, preserve | `e42f1efc-c8ce-42a9-b090-7bf53894b1d4` |

Selecting the wrong firmware entry initially returned to NixOS. That was not
evidence that the Omarchy trial had succeeded. Verify the running OS and boot
backend after every trial. The old NixOS installation may not boot with the
new Secure Boot enforcement policy.

## 3. Prepare ASUS firmware and enroll official keys

Meshify has an ASUS PRIME X570-P with AMI firmware. Before changing keys, the
owner confirmed no BitLocker installation was at risk and saved the firmware
keys to USB. On another machine, suspend BitLocker and obtain its recovery
key first. A firmware-key backup is not a BitLocker recovery-key backup.

The firmware sequence used was:

1. Enter setup with Delete or F2, then F7 for Advanced Mode.
2. Open **Boot > Secure Boot > Key Management**, using Custom mode where needed.
3. Use **Save all Secure Boot variables** to back up the existing keys to USB.
4. Use **Clear Secure Boot Keys** to clear all databases, not only PK.
5. Temporarily leave **OS Type = Other OS**, with **Omarchy Boot** first.
6. Save with F10 and boot Omarchy. Confirm `SecureBoot=0`, `SetupMode=1`.

Install the official package through Omarchy if it is missing. Version
1.1.3-1 was installed for this setup. Then run the read-only preflight:

```bash
omarchy pkg add omarchy-boot-secure
sudo omarchy-boot-secure --check
```

The official enrollment command executed once was
`omarchy-boot-secure enable --yes`, with graphical administrator
authentication. The interactive equivalent is:

```bash
sudo omarchy-boot-secure enable
```

Use the Omarchy wrapper. It synchronizes signed boot files, applies the
security configuration, and handles enrollment. Its ASUS enrollment path
deliberately omits `sbctl --firmware-builtin`, which can introduce duplicate
database entries and cause a Secure Boot Violation before the loader starts.

The tool created `/var/lib/omarchy/boot/efivars-backup/20261204T132730Z.120797262`.
It contained zero backed-up variables because the firmware keys had already
been cleared. The USB backup is the meaningful pre-clear recovery copy.
Private signing material and firmware backups do not belong in Git.

### ASUS deferred Setup Mode transition in version 1.1.3

Enrollment exited 1 with this message:

```text
firmware is still in Setup Mode after sbctl enroll-keys; PK enrollment did not complete
```

Readback found a valid PK certificate, KEK and db, including the Omarchy CA.
There were no firmware-write errors. The firmware deferred its Setup Mode
transition until reboot, but version 1.1.3 treated that delay as failure.
[Upstream PR #23](https://github.com/omacom/omarchy-boot-secure/pull/23), included
in 1.1.4, fixes this case. That version was not yet available in Meshify's RC
repository. We did not change channels, retry enrollment, or clear keys again.

Root boot-image verification passed before the approved normal reboot.
After reboot, `SetupMode=0` but `SecureBoot=0`; 13 of 14 checks passed.
The remaining step was firmware enforcement, not another enrollment:

1. Return to **Boot > Secure Boot**.
2. Set **OS Type = Windows UEFI mode**.
3. Keep **Omarchy Boot** first. Do not restore factory keys or clear keys again.
4. Save with F10 and boot Omarchy.

Despite its name, Windows UEFI mode enables enforcement for this signed
Omarchy boot chain. Final firmware values were `SecureBoot=1`, `SetupMode=0`.

## 4. Verify the running security configuration

Run boot verification as root:

```bash
sudo omarchy-boot-secure status
sudo omarchy-boot-sync verify
nvidia-smi --query-gpu=name,driver_version --format=csv,noheader
```

Both root commands exited 0. The official status reported all 14 checks PASS:

| Check                  | Observed result                                  |
| ---------------------- | ------------------------------------------------ |
| Omarchy config         | `secure_boot=enabled`                            |
| Firmware               | `SecureBoot=1 SetupMode=0`                       |
| Omarchy CA             | Present in db                                    |
| TPM                    | Version 2                                        |
| IOMMU                  | 29/29 DMA groups                                 |
| Lockdown               | `integrity`                                      |
| Kexec disabled         | sysctl `1`                                       |
| BPF LSM and BTF        | `lockdown,capability,landlock,yama,bpf,ima,evm`  |
| Running kernel         | `7.3.6-11-omarchy`                               |
| Unsigned modules check | PASS, `tainted=4608`                             |
| ESP loader             | `/boot/EFI/systemd/systemd-bootx64.efi`          |
| ESP kernel             | Published Omarchy kernel verified                |
| sbctl tracking         | No Omarchy Secure Boot binaries tracked by sbctl |
| mkinitcpio sbctl hook  | Guarded, skips Omarchy-signed kernels            |

The selected entry was `omarchy-14d5cad0-linux-omarchy-d553492f640e.conf`.
Its literal security flags were `lockdown=integrity`, `iommu.passthrough=0`,
`intel_iommu=on`, and `sysctl.kernel.kexec_load_disabled=1`, without conflicting
overrides. These describe the verified entry, not extra flags to append twice.
NVIDIA reported the RTX 2070 SUPER with driver 620.73.04; `nvidia`,
`nvidia_modeset`, `nvidia_uvm`, and `nvidia_drm` loaded successfully.

An unprivileged `omarchy-boot-sync verify` falsely reported a differing
initramfs. The stored image under `/var/lib/omarchy/boot/images/` was root-owned
mode 0600, so `cmp` returned 2 for a permission error. Root verification passed.
No image repair was needed. Do not chmod, copy, or rebuild images to fix that
unprivileged diagnostic alone.

## 5. Install Epic's native launcher and Fortnite

The launcher came from Epic's official Linux AppImage endpoint:

```bash
mkdir -p ~/Applications
curl -fL --retry 2 \
  'https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage' \
  -o ~/Applications/EpicGamesLauncher-x86_64.AppImage
chmod 755 ~/Applications/EpicGamesLauncher-x86_64.AppImage
```

At installation, the endpoint resolved to version `0.127.0+gc5cf008` and
193,792,504 bytes. This is a rolling endpoint, not a checksum-pinned artifact.

A desktop entry at `~/.local/share/applications/epic-games-launcher.desktop`
launches `/home/edmundmiller/Applications/EpicGamesLauncher-x86_64.AppImage %u`.
It uses `Icon=EpicGamesLauncher`, `Categories=Game;`,
`StartupWMClass=EpicGamesLauncher`, and
`MimeType=x-scheme-handler/com.epicgames.launcher;`. The AppImage's bundled
`EpicGamesLauncher.png` was installed under
`~/.local/share/icons/hicolor/256x256/apps/` and the desktop database updated.
To obtain those assets, use a disposable directory and full
`--appimage-extract`; passing several filename globs failed with this AppImage.
Remove the extracted `squashfs-root` afterward.

Launch the AppImage as the normal desktop user, sign in to Epic, claim the free
game if needed, and install Fortnite to `~/Games/Fortnite`. The owner completed
sign-in. Account sessions, tokens, and the game files stay outside dotfiles.
Do not run the launcher or game as root.

Early launcher experiments with `EGLV2_LINUX_GL=software`,
`LIBGL_ALWAYS_SOFTWARE=1`, and `WEBKIT_DISABLE_DMABUF_RENDERER=1` did not fix a
blank window. They were not persisted and are not part of the working setup.

Check completion without printing account credentials:

```bash
jq -sc '[.[] | select(.artifactId == "Fortnite")] | last |
  {complete,dir,platform,launchExecutable,pendingVersion}' \
  ~/.local/share/com.epicgames.eglv2/installations.jsonl
```

The verified record had `complete:true`, `pendingVersion:null`, platform
`Windows`, and launch executable
`FortniteGame/Binaries/Win64/FortniteBootstrapper.exe`.

## 6. Let first launch install Proton and official EAC

The first Play attempt stopped with `PROTON_RUNTIME_MISSING`, naming
GE-Proton10-34. This was a missing runtime, not a Secure Boot failure.
In Epic's **One-time setup** dialog, select **Install and play**. The launcher
downloaded its selected runtime from GloriousEggroll's GitHub release and
installed it under `~/.local/share/com.epicgames.eglv2/compat/runtime/`.
It created the Fortnite prefix under `compat/compatdata/Fortnite/pfx/`.

Fortnite then displayed **Easy Anti-Cheat service installation required.
Install now?** Select Yes and authenticate in the local system password dialog.
The official installer invoked its extracted Linux helper with `install prod-fn`.
Its `/tmp/EasyAntiCheat_EOS_Setup.*` path is temporary, not a recovery command.
Do not download another EAC installer or start a duplicate while authentication
is pending. Only the official service installation needs root privileges.

After authentication, verify:

```bash
systemctl status easyanticheat_eos.service easyanticheat_eos.socket
systemctl show easyanticheat_eos.service \
  -p ActiveState -p SubState -p Result -p ExecMainStatus
journalctl -b -u easyanticheat_eos.service --no-pager -n 20
```

The installed units are static, so do not add them to a blanket enable-at-boot
policy. EAC's service is intended to run during protected gameplay. During the
verified game session, both service and socket were active/running, with
`Result=success` and `ExecMainStatus=0`. The native service reported version
0.1.7. Its unit lives at `/usr/lib/systemd/system/easyanticheat_eos.service`.

The bootstrapper log reported "Easy Anti-Cheat successfully loaded in-game"
and successful module initialization. Fortnite authenticated and loaded
`/Game/Maps/Frontend`, then showed Play/Discover with no blocking dialog.
The owner subsequently confirmed that a match worked.

## Diagnostics, recovery, and ownership

- Launcher logs live under `~/.local/share/com.epicgames.eglv2/logs/`.
- Under the Fortnite prefix's `drive_c/users/steamuser/AppData/`, game logs
  are in `Local/FortniteGame/Saved/Logs/`; EAC logs are in
  `Roaming/EasyAntiCheat/`, including the product/deployment subdirectory.
- Logs can contain account IDs, exchange codes, and authentication arguments.
  Redact before sharing. Never commit raw launcher logs, prefix registry files,
  `api.json`, tokens, or screenshots of private account/social panels.
- Secure Boot lockdown rejects unsigned modules and prevents hibernation
  resume. Do not weaken the policy to accommodate a new DKMS module and still
  claim the game meets the verified requirements.
- For a deliberate Secure Boot rollback, disable enforcement in firmware
  first, then run `sudo omarchy-boot-secure disable`. The tool refuses while
  enforcement is on. This rollback was documented, not tested in this setup.
- Meshify's runner goes offline during reboot or sleep. The NUC coordinator
  kept the task state across reboots; Meshify's local executor performed host
  commands. No SSH or sudo policy change was needed for this handoff.

References:

- [Epic's Fortnite Linux beta announcement](https://onlineservices.epicgames.com/news/eac-linux-v2-brings-fortnite-to-linux-in-beta)
- [EAC Linux v2 requirements](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)
- [Omarchy security guide](https://github.com/omacom/omarchy/blob/quattro/manual/48-security.md)
- [ASUS Secure Boot guidance](https://www.asus.com/support/faq/1049829/)
- [Original launcher and boot-trial setup](https://ampcode.com/threads/T-01a238ed-db23-73d2-bc84-2926703816c4)
- [Meshify execution and gameplay confirmation](https://ampcode.com/threads/T-01a23980-0e97-72eb-9e63-be6b5f680964)
- [NUC reboot coordination and Secure Boot diagnosis](https://ampcode.com/threads/T-01a23f73-502d-7417-8ee7-ba96ae73bbf3)
