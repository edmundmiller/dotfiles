# NUC host names

Use the same name for SSH, `hosts/<name>` and `nixosConfigurations.<name>`.
`nuc-home` is the NUC8 i3 for home services. `nuc-compute` is the NUC8 i7 for
agents and the opt-in `nuc-compute-orbs` provider. `nuc` still names production;
reserve `nuc-lab` for the original NUC10 after its rebuild.

`hosts/home-network.json` supplies the LAN addresses. Its `installationId` values
keep GPT labels and Scrutiny collector IDs stable. Never relabel disks for a rename.

## Boot a spare NUC without changing its disk

Identify `nuc-home` by chassis serial `G6BE83900E4X`. Its minimal NixOS
configuration excludes the production NUC's identities, NAS mounts and services.

1. With the spare off, connect wired Ethernet, a display, keyboard and the
   Lexar. Tap F10 at power-on, choose the UEFI Lexar entry and accept the
   default NixOS LTS installer. Stop if Fedora boots or the USB is rejected.
2. At the live `nixos` prompt, check the DHCP address and server fingerprint:

   ```sh
   ip -br -4 addr
   systemctl is-active sshd
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

   If Ethernet has no address, check `nmcli device status` and use `nmtui`
   to activate the wired connection. Share the address and fingerprint from
   the console, not a password. Handle one spare at a time.

3. For temporary access, copy only the controller's verified **public** key
   into the live user's `~/.ssh/authorized_keys` (directory 0700, file 0600).
   Verify the key fingerprint against `ssh-keygen -lf ~/.ssh/id_ed25519.pub`
   on the controller before enabling it. Pin the live host key separately
   against the console fingerprint before logging in as `nixos`. Check
   `sudo -n true` before continuing. Do not reuse the live host key.
4. Check UEFI (`/sys/firmware/efi`), DMI model, `lsblk -o NAME,MODEL,SERIAL,SIZE,TRAN,FSTYPE,MOUNTPOINTS`,
   `/dev/disk/by-id` and disk health. These are clean installs. Do not back
   up the old spare disks or restore the production NUC onto them.
   Compare `nixos-generate-config --show-hardware-config` with `system.nix`.
   Stop for explicit approval naming the spare and serial before assigning
   a disk in `hosts/<hostname>/default.nix`.

## Keep the installed disks separate

**Dead SSD, do not reuse:** On 2026-12-27, the Inland Professional 240 GB
SATA SSD (P/N `240GBM`, S/N `21113024000059`) was removed from `nuc-home`.
It failed SMART attribute 170 and hit 100 write errors at 0.08% of the
destructive test. The replacement 256 GB SATA SSD (`21101925600099`)
passed SMART.

`nuc-home`'s NVMe (`22012510000266`) holds a separate whole-device Btrfs
filesystem at `/srv/production`, UUID `41aaed4b-02ae-438f-b3e3-2066ba43992d`.
Before restoring data, verify that UUID with `findmnt -M /srv/production -no UUID`.
Stop if it differs or the mount is absent. Otherwise writes could fill the SATA root.

For the one-time approved Ceph removal, disko would have skipped the existing
BlueStore signature. After checking the chassis, serial, mounts and holders, we ran
`blkdiscard -v /dev/disk/by-id/nvme-PCIe_SSD_22012510000266_1` and then only
the generated `disko.devices.disk.production._create` script. Do not repeat
the discard. The production disk opts out of disko's destroy stage.

The installed system uses `192.168.1.61` on `eno1`, below the DHCP pool. The live
installer uses DHCP. Power off and remove the Lexar before checking normal
boot: `nuc-home` can select USB even with Linux Boot Manager listed first.

Never run disk scripts on the controller or for a normal system update.
The `nuc-home` `diskoScript` erases the SATA system disk.

For an approved fresh install, build the host's `system.build.toplevel`
and review the approved disk scripts. Copy the closures over the pinned SSH
connection to the live system. Recheck the serial and mounts there immediately
before any approved provisioning. Install the built system only to the
verified `/mnt` layout. Confirm the installed SSH fingerprint and owner login
route before leaving the live session. The installed user is `emiller`.

`nuc-home` and `nuc-compute` keep `@root` across boots. `root-drift.service`
compares the bare root to its first populated baseline at boot and daily. Check
service success and read `/.snapshots/drift-latest`. Also inspect the baseline
and nested subvolumes: unchanged files won't appear in the report.

## Reset only nuc-lab

For a fresh install, omit the `root-reset.nix` import until the host has booted
and you've reviewed drift. Install the first reset generation for **boot only**.
A live switch could hide the account maps before they're copied. The initrd
migrates machine ID, NixOS account maps, systemd and Tailscale state into
`/persist/lab-state`. SSH already uses `/persist/ssh_host_ed25519_key`.

Each boot exchanges `@root` with a writable copy of the empty, read-only
`@root-blank`. The SATA top level retains `@root-before-reset` for recovery
(Btrfs snapshots exclude nested subvolumes) and `@root-swap` until the next
boot. Boot the previous generation to stop resets; this does not restore files.
Keep workload data on the Samsung mounts and require the mounts before writes.

## Place services per host

Set native NixOS service options or import workload modules in
`hosts/nuc-home/default.nix`. Start with no app
workloads. Assign each stateful service to one machine unless it explicitly
supports multiple writers. This distributes work by configuration, without
automatic failover or a traffic proxy.
