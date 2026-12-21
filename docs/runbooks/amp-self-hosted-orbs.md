---
purpose: Provision and operate self-hosted Amp orb providers without disrupting home services.
applies_to: NUC, UNAS and Meshify rootless providers, storage safety, and execution choices.
entrypoint: Follow the target host's provisioning and verification section below.
verification: Exercise spawn, pause, resume, snapshots, and delete in the approved account.
update_when: Amp's dispatch contract or the selected host and isolation policy changes.
---

# Self-hosted Amp orbs

## Recommendation

Keep Amp-hosted orbs as the default and the Mac desktop app unchanged. Allow up
to two bounded small orbs on the NUC after live capacity checks. Keep the existing runners.
UNAS allows one active small orb after its separate activation and registration
gates below. Do not change Meshify's sleep policy to make it an
always-on provider. A provider adds separate thread checkouts;
it does not give those threads the host's working tree or service credentials.

`hosts/_amp-orbs.nix` declares the dedicated account, CLI installer, dispatcher,
and user unit for both hosts. It enables `programs.nix-ld` so Amp's downloaded
Linux CLI can run without patching its mutable executable after each update.
`hosts/nuc/amp-orbs.nix` owns its ZFS storage;
`hosts/unas/amp-orbs.nix` owns its bounded NVMe storage. The controller waits for
registration before it starts. Repository
wiring is not proof that the host adopted it. See the task checkpoint for current
authorization and delivery evidence.

## Meshify awake-only provider

`meshify-orbs` was registered in `the-millers` and its controller verified
running on 2026-11-30 UTC. The existing personal `meshify` runner remains
enabled. Choose the runner for existing host checkouts and host tools; choose
the provider for isolated per-thread checkouts. Disabling the runner would
remove the former access, not migrate its threads into orbs.

Live verification covered two rootless containers with enforced 2-CPU and
2-GiB cgroup limits, rejection of a third active orb, disk-preserving restart,
snapshot cloning and repeatable deletion. A
[disposable Amp thread](https://ampcode.com/threads/T-01a22ab2-77f9-70ee-a70e-f3f477ea0890)
connected through the provider, confirmed both limits and the absence of the
host checkout, then archived. The controller completed its spawn and pause
jobs. The default provider and sleep policy were unchanged.

To start a thread, choose **Orb → Self-Hosted → meshify-orbs**. The provider
controller runs as `amp-orbs`, not the personal account. Its unit is
`/etc/systemd/user/amp-orb-provider.service`, with Meshify's mount condition
and concurrency setting in the adjacent `amp-orb-provider.service.d/meshify.conf`.
Inspect its journal without reading credentials:

```bash
journalctl --no-pager -n 50 _UID="$(id -u amp-orbs)" _SYSTEMD_USER_UNIT=amp-orb-provider.service | amp orb redact-output
findmnt --mountpoint /var/lib/amp-orbs
```

`hosts/meshify/omarchy/setup-amp-orbs` applies a requested provider installation
without another host approval. Run it as root on Meshify. It installs rootless Podman,
a dedicated `amp-orbs` account, the shared dispatcher and controller unit, and
a preallocated 64-GiB ext4 image in a separate Btrfs subvolume at
`/var/lib/amp-orb-storage`. Only that image is formatted, never a block device.
The image mounts at `/var/lib/amp-orbs` and bounds retained disks and snapshots
as well as running containers. Existing unexpected storage is not overwritten.

Provisioning persistently masks `podsd.service` and `pods-setup.service` for
`amp-orbs` only. The Pods package hook starts setup in every running user
manager, including lingering headless accounts. Disabling the daemon alone
does not prevent that hook from starting a second AirPods controller. The
personal desktop's Pods and Hex units remain unchanged. Apply just this policy
to an existing provider without rerunning storage or package provisioning:

```bash
sudo hosts/meshify/omarchy/setup-amp-orbs --pods-policy-only
```

The controller allows two concurrent orbs, each with two CPUs and 2 GiB RAM,
using the shared dispatcher's host headroom and free-space checks. A service
condition prevents startup without the bounded home mount. Provisioning does
not register a provider or create its readiness marker.

After backend verification, register `meshify-orbs` in `the-millers` through
Amp's approved provider-creation tool. Transfer only its saved provider-token
entry into the dedicated account's private Amp secret storage without printing
the value or copying the personal account's login credentials. Keep the token
file mode 0600. Never reuse another host's provider token.

Verify real cgroup CPU and memory limits, stop/start disk retention and snapshot
cloning under `amp-orbs` before creating
`/var/lib/amp-orbs/.config/amp/orb-provider-ready` and starting that account's
`amp-orb-provider.service`. Check provider registration and a real Amp thread
separately from container-backend tests. Clean up only disposable test resources.

Keep the existing Meshify runner, default provider and public-portal settings
unchanged. The provider is available only while Meshify is awake. Lingering
starts its account at boot. Meshify's idle check defers automatic suspend for
running orbs, not for the controller alone. Its retained orb disks are not backed up by
this setup. Publish valuable work before relying on them for recovery.

## UNAS storage and activation gates

UNAS restoration was accepted on November 8. A read-only November 10 inventory
confirmed the accepted migration closure, 12 online logical CPUs, 31.15 GiB
OS-visible RAM, 29.16 GiB available RAM, and 389.09 GiB free on the NVMe Btrfs
filesystem. These are point samples, not reserved resources or activation authority.
No failed units or active backup/restore processes were observed; backup timers
remain armed. Recheck them before an approved deployment.

The NVMe filesystem has no qgroups enabled. Do not enable quotas across the
restored NAS to bound this one workload. The UNAS module creates only a sibling
`@amp-orbs` subvolume on the verified NVMe filesystem. It preallocates a 64-GiB
NOCOW file, formats that new file as ext4 without discarding its allocation,
and mounts it at `/var/lib/amp-orbs`. It never formats a block device. The
initializer requires at least 100 GiB free before allocation and refuses an
unexpected filesystem identity, unrelated contents, or an existing account home
that the mount would hide. Existing images must have the expected size, type
and label; they are never reformatted automatically.

The image bounds CLI state, images, snapshots and checkouts together. The NAS
controller sets `AMP_ORB_MAX_ACTIVE=1`, limiting starts and resumes to one active
orb with two CPUs and 2 GiB RAM. The NUC retains its two-orb default. Both retain
the 2-GiB host reserve and 20-GiB storage floor. Neither bulk nor preservation storage is
used. Hourly Btrbk snapshots select `@root`, `@home` and `@var`; they do not
recurse into the separate `@amp-orbs` subvolume. Existing Restic include paths
also exclude it. Do not add orb images to NAS replication or change existing
backup policies. Retained orb disks are not independently backed up: commit and
publish valuable work, and never prune unfinished or retained work automatically.

The Nix configuration does not register a provider or create its readiness marker.
After exact-candidate validation and `hey unas` activation for the requested change,
verify the bounded mount, actual rootless limits, backup/share continuity and
disk-preserving lifecycle. Then register `unas-orbs` with its own token in the
dedicated account through private interactive input. Never copy the NUC provider
token: independent controllers cannot share local disks or snapshots. Provider
registration and workspace settings changes need explicit approval. Keep public
portals disabled and do not change the default provider during installation.

## Evidence and limits

Assessment on 2026-11-08 used the official
[self-hosted orb documentation](https://ampcode.com/docs/orbs/self-hosted),
[sizes and costs](https://ampcode.com/docs/orbs/sizes-and-costs), and these sources:

- `hosts/nuc/default.nix` declares the personal `nuc` runner as `emiller` and
  a separate, restricted `nuc-shared` account and runner. The runner inventory
  confirmed `nuc` online, plus a vault runner on NUC and two Mac app runners.
  It did not show `nuc-shared` or Meshify. Absence is not proof of removal.
- `hosts/nuc/hardware-configuration.nix` records six CPU cores. The NUC also
  hosts Home Assistant and other services. RAM, free disk, and current
  load have not been measured on the host.
- `hosts/unas/default.nix` and `nas.nix` own ZFS recovery, backups, and NFS.
  They declare Rex and Podman, not an Amp runner or provider. Protect storage
  availability instead of adding build and image churn.
- Meshify suspended after 15 idle minutes at the time of this assessment.
  Its [current idle policy](../../hosts/meshify/omarchy/README.md#idle-display-policy)
  checks for running orbs and other work before automatic suspend. Manual suspend still takes the provider offline.
  The NixOS configuration records AMD hardware, but is not evidence of the
  currently booted OS.
- Personal and `the-millers` workspace provider inventories were both empty.

The initial assessment ran in an Amp-hosted orb without direct NUC access. Live
capacity and backend checks now use the existing privileged deployment workflow,
not a new runner or new tailnet credentials.

## Tradeoffs

| Execution choice               | What it buys                                                                                                                    | What it costs or cannot do                                                                                              |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Existing NUC or Meshify runner | Host tools, existing checkouts, local network and hardware access under its account                                             | Shared host state and account permissions; not an isolated per-thread machine; host must remain online                  |
| Mac desktop app                | Existing Mac environment and desktop access                                                                                     | Keep this approach; Linux containers do not replace native macOS tools                                                  |
| Amp-hosted orb                 | Separate checkout per thread, disk and memory resume, prepared project snapshots, no home-server capacity or maintenance burden | Compute charges; no implicit home LAN, SSH config, tailnet identity, or HA token                                        |
| Self-hosted Podman orb         | Separate container and checkout per thread on home compute; permitted LAN routes without a tailnet client inside each orb       | Shares the host kernel; CPU, RAM, disk, network access, updates, image retention, and outages become our responsibility |

Podman stop/start preserves disk, not memory. Shell sessions and desktop apps
disappear; portal services need restart on wake. Use Amp-managed services and
`.agents/resume`, not background shell processes. Local image snapshots can skip
project setup on the same host, but do not make multiple independent hosts a
single provider. Run one controller per token, with separate tokens for any
future hosts.

Self-hosting moves tool execution and stored disks home. Amp still runs the agent
and model inference remotely and receives tool output, read file contents, diffs,
and attachments. It is not offline or entirely private AI. Only outbound HTTPS
and WSS are needed; do not open inbound ports. Keep public portals off. A portal
can otherwise expose a service whose container can reach the home network.

As of the assessment, Amp lists a hosted small orb at $0.17/hour and medium at
$0.33/hour. Paused hosted orbs cost nothing. The docs say self-hosted compute is
free on Hobby, Individual, and Teams after November 13; Enterprise pays the
standard compute rate after that date. Model usage, electricity, storage, and
administration are separate. Confirm the workspace plan before assuming savings.

## Prepared pilot

`config/amp-orbs/dispatch.sh` uses rootless Podman under a dedicated account.
It admits at most two running managed containers on the NUC and one on UNAS.
New containers have two CPUs
and 2 GiB RAM with no extra swap allowance. Running 3-GiB containers keep their
limits until they stop. After admission succeeds, stopped containers adopt the
current 2-GiB/two-CPU limits before restarting, without replacing their disks.
Admission caps assigned memory at 5 GiB and CPU at four cores. It reserves four
host CPUs and checks that available host RAM covers every running container's unused allowance,
the incoming container's full limit, and another 2 GiB for host services. Missing
resource readings fail closed. An already-running orb can reconnect without
another capacity reservation. These are admission checks, not a promise that
unrelated host workloads cannot later consume the remaining RAM.

Containers retain 1 GiB shared memory and a PID limit. Spawn and snapshot require
20 GiB free in container storage. The lifecycle lock also serializes admission.
It implements disk snapshots and repeatable lifecycle jobs, refuses containers
without its ownership label, and passes bootstrap tokens only through exec.
Podman commands close the lock descriptor before execution so detached conmon
and fuse-overlayfs processes cannot keep the lifecycle lock after dispatch exits.

At 2026-11-09 20:55:55 UTC, the live NUC reported eight CPUs, 7,279,944 KiB
available RAM, no swap, and a 1.23 one-minute load average. The existing 3-GiB orb
used 486,002,688 bytes, and orb storage had 51,724,672 KiB free. A second 2-GiB orb
fits that sample while a pair of 3-GiB allocations would not retain 2 GiB of host
headroom at their full limits. Each spawn rechecks current capacity. Large builds
should continue using hosted orbs. Do not archive unfinished review work merely
to free a slot or automatically prune retained disks.

The dispatcher grants no container socket, host networking or privileged mode.
Host paths and devices are absent except for the single read-only Note 4C
export-directory bind below. It contains no host files or other devices.
These limits do not isolate the LAN or prevent kernel
exploits. Rootless Podman resource enforcement requires working cgroup v2
delegation. Validate actual limits before trusting them. Use a dedicated VM if
untrusted repositories or stronger protection of home services are required.

The NUC module creates only `zroot/system/amp-orbs`, mounted at `/var/lib/amp-orbs`
with a 175-GiB quota. CLI state, images, snapshots, and checkouts share this limit.
It refuses to mount over a non-empty existing home or adopt a dataset with a
different mountpoint or quota. The dispatcher's free-space check is an additional
admission guard. UNAS uses its separate bounded local image described above;
do not use bulk/preservation storage or add GPU or USB-bus passthrough.

For an existing NUC dataset at a former 64-GiB or 96-GiB quota, run `hey nuc:orb-quota`
as part of a requested upgrade to the 175-GiB configuration. This changes the persistent
ZFS property without restarting containers or deleting disks. It refuses other
hosts, mountpoints, and quotas. The 20-GiB admission threshold stays unchanged.
The quota does not reserve pool space; other datasets can limit available storage
before the orbs reach 175 GiB.

The candidate user unit is `config/amp-orbs/provider.service`. It runs only the
provider controller. Rootless containers and images persist in the dedicated
account's Podman storage, separate from existing rootful home-service containers.
Do not enable prune jobs in that account. Archive pauses a thread but does not
delete its container. Project snapshot images also require deliberate retention
management; never run a blanket container/image prune to recover space.

## Note 4C serial access

NUC grants one serial device only to orbs explicitly created with type `note4c`.
The provider's default stays `small`, without device access. Its udev rule matches
Espressif `303a:1001` and individual USB serial `80:45:6B:37:55:E8`, then creates
`/dev/amp-note4c` owned by `amp-orbs:amp-orbs` with mode `0660`. A root-only udev
helper checks that same identity against live sysfs before exporting a second
node at `/dev/amp-note4c-port/serial`, owned by `root:amp-orbs`, mode `0660`.
It does not depend on a tty number or USB port. The Nabu Casa ZBT-2 is
`303a:831a` and cannot match.
There is no `dialout` grant, world-writable node, USB bus mount or privileged
container. `/etc/amp-orbs/note4c-type` enables `note4c` admission on NUC only.
The dispatcher compares Amp's `ORB_TYPE` to that host-owned policy before
container creation. Ordinary `small` or unset types receive no serial mapping,
including clones of a device-enabled project's disk snapshot. Unknown types
and `note4c` on a host without the policy fail closed.

### Set up automatic placement and admission

In Amp Settings, edit `nuc-orbs` and add orb type `note4c`. Keep `small` as the
provider default. Both types retain the same CPU, memory and capacity limits.
Do not delete `small`, because existing threads keep their type for life.

Create a dedicated Note 4C project pointing to the Family Ops repository. In its
Orb settings, set Default Orb to `nuc-orbs` and type `note4c`. Start physical-device
threads in that project. Leave the workspace and ordinary Family Ops project
defaults unchanged. The project default is a convenience, not an enforcement
boundary: Amp lets a new thread override it and remembers that selection.
Check the composer shows `nuc-orbs` / `note4c` before starting a device thread.
For explicit agent-created threads, set `orb_provider: "nuc-orbs"` and
`orb_size: "note4c"`; CLI users select `--orb-provider nuc-orbs --orb-size note4c`.
The dispatcher cannot infer a project, title or thread label from its documented
job environment. Project environment variables arrive too late for mounting.

See Amp's [orb types and dispatch contract](https://ampcode.com/docs/orbs/self-hosted)
and [project Orb settings](https://ampcode.com/docs/projects#orb) for the supported
placement controls and their limits.

Provider type editing requires the provider owner or workspace admin in Amp
Settings. Project defaults require the project creator or workspace admin.
Changing these settings is separate from deploying dotfiles. This provider's
dispatcher rejects a `note4c` request until the host policy has been deployed.

### Hold exclusive access for each operation

Several admitted orbs can have the same narrow directory bind. Device operations
must pass the existing preflight, use the USB bridge's `pyserial exclusive=True`
open, and hold that descriptor throughout the test, cancellation and cleanup,
then close it. Pyserial's nonblocking `flock` applies to the shared exported node inode
across these containers. A competing bridge fails before arming or sending a
capture command. The dispatcher's lifecycle lock only serializes container
operations; it is not an audio-test lock. Never run a raw serial monitor or
bypass exclusive mode. This is cooperative locking, not a boundary against
malicious code in an admitted orb.

After disconnect, fail the operation and close the old descriptor before a fresh
identity check and open. The helper may replace the exported inode on hotplug;
an old descriptor is not a lease on a newly enumerated device. Keep existing
identity, mount-isolation, fresh-boot and cleanup gates. Other host serial actors
still require the existing no-competing-open check because a different host tty
inode does not share this advisory lock.

The permitted container binds only `/dev/amp-note4c-port` read-only at
`/dev/note4c`. This root-owned directory exists even while USB is absent; only
udev can add or remove its `serial` character node. Read-only here protects the
directory, not serial I/O. There is no container mknod grant. It uses crun and
`--group-add keep-groups` because
Amp's image user is non-root and needs the host account's existing `amp-orbs`
group through the rootless user namespace. No new account groups are required.
The orb starts with an empty directory while the device sleeps. Plug/unplug and
changed tty numbers appear in the running orb without recreating its disk.
Do not replace the host directory itself; that would leave a stale bind mount.

### Preserve legacy containers during rollout

Changing admission does not revoke an existing container's bind. Keep the old
granted firmware containers `amp-01a1e7c4-98e1-76f3-a326-18609825b5a3` and
`amp-01a1f05a-2cb2-73dc-ab1d-7f51b1b4f508` stopped. Preserve their current disks,
rollback containers and every image/snapshot. Do not run `serial-enable` against
an already mounted container or recreate it from a project snapshot. A requested
bind removal includes disk-preserving recreation without another approval. The legacy
independent acoustic-path coordinator still targets its fixed original owner;
reusable admission does not authorize waking that owner or running that bench.

Publication needs its own authority. A requested orb migration includes NUC
deployment and disk-preserving stop/recreation without another approval.
Coordinate the pause with the household agent thread and
record its checkout and ignored-file baselines before migration.

Changing create flags does not update an existing container. To apply a requested
migration, with publication authority where needed:

1. Publish through the [main-first workflow](candidate-ci.md) and deploy the exact green main revision with
   the guarded `hey nuc` route. Do not request the pilot recovery or smoke-test
   options, which require stopping unrelated pilot containers.
2. Pause the household agent thread in Amp. Confirm the provider has stopped its
   container, rather than stopping it behind Amp's back. Do not wake it during
   migration. Processes stop, but all disk state must remain.
3. Dispatch `Deploy NUC` at that same exact main SHA with
   `operation=orb-note4c-serial` and `note4c_orb_id=amp-<approved-thread-UUID>`.
   This host write is included in the requested migration, never
   part of diagnostic-only requests or ordinary deployments. The workflow checks
   exact-main CI and the deployed revision, then streams
   `scripts/amp-orb-pilot.sh serial-enable SHA amp-<approved-thread-UUID>` over
   the existing OIDC route. The exact target is validated before host writes.
   This explicit legacy opt-in preserves an existing thread whose immutable
   Amp type is still `small`; future threads use `note4c` at creation instead.
4. The helper creates the export directory from the deployed tmpfiles rule with
   `systemd-tmpfiles --create --prefix=/dev/amp-note4c-port`. Live NixOS switches
   skip `/dev` during tmpfiles setup, so this also works before a reboot while
   USB is absent. It retriggers udev only for the pinned Note 4C, if present, and invokes the
   dispatcher's locked `serial-enable` maintenance operation.
   It refuses a running target or any mounts that a commit would omit. It saves
   the complete stopped writable filesystem to a local image, renames the
   original as a rollback container, and creates a stopped replacement from
   that image with the dedicated directory bind. USB need not be present.
   Tracked, untracked and ignored files all
   survive. It never removes the original container or snapshot, and does not
   stop any other orb, the provider controller or Home Assistant container.
5. On success wake the household agent thread with a message so Amp supplies a fresh
   bootstrap token. Confirm its checkout status and
   ignored evidence remain before continuing device work. In that orb, run:

   ```bash copy Copy Serial Check
   python3 - <<'PY'
   import os, stat
   path = "/dev/note4c/serial"
   assert stat.S_ISCHR(os.stat(path).st_mode)
   fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
   os.close(fd)
   assert not os.path.exists("/dev/ttyACM0")
   assert not os.path.exists("/dev/bus/usb")
   print("PASS: Note 4C serial opens read/write; radio and USB bus are absent")
   PY
   ```

This check opens the serial port but sends no bytes. Only a successful check in
the household agent orb proves live access; local dispatcher fixtures do not. Run it
only when the exact USB identity and the node's major/minor match live sysfs.
After removal the path disappears; close old descriptors and reopen the new
node after reconnect. Do not migrate again for ordinary reconnects or broaden
access to every ACM device. The maintenance migration refuses any mounted
container, including an already migrated hotplug orb, so it cannot silently
omit externally mounted state from its snapshot.

The workflow prints `rollbackContainer` and `snapshot`. A failed create restores
the original name when possible and retains any partial replacement. An interrupted
migration leaves a per-orb marker under `~/.local/state/amp-orbs` containing the
original's backup name. That marker blocks all lifecycle operations for this orb,
so a later wake cannot create a clean disk over an unfinished migration. Inspect
and restore the retained disk under the dispatch lock before removing the marker.
Other orbs remain usable.

### Note 4C rollback

Restore firmware without rolling back the orb when only the device firmware is
wrong. An orb rollback changes the development filesystem and its device mapping;
it does not restore the device's flash. Use these procedures for the requested
recovery, not for an unrelated rollback. Preserve current disks and snapshots.

The hardware procedure was exercised on 2026-11-18 in the
[original firmware thread](https://ampcode.com/threads/T-01a1e7c4-98e1-76f3-a326-18609825b5a3).
The paths below belong to that thread's **Family Ops checkout on `nuc-orbs`**,
not this dotfiles checkout, even though both use `/home/user/workspace/repo`.

#### Preserve the current disk and original flash backup

The original-flash backup is
`.amp/in/orb-backup/note4c-current/full-flash.bin` in the firmware orb:

- Size: `16777216` bytes, exactly 16 MiB.
- SHA256: `e067114718b0662a9a7262f85a9c264f38088d3c7b79b7fd291c2b3d142c6661`.
- Original firmware: Gallery v6.5.9, project `xiaozhi`, with CRC-valid active `ota_0`.
- The same private directory holds `rollback.py`, `maintenance-run.json` and logs.
  Keep the directory mode `0700` and files mode `0600`.

This backup was created **after both retained migration snapshots**. Keep the
current orb disk as well as both old containers and every snapshot. Before an orb
rollback, preserve a separate verified copy of this directory and any later work
in approved private storage. Do not commit, publish or attach the raw flash or
logs; they contain device configuration. Never overwrite `full-flash.bin` with a
new read of the currently installed firmware.

#### Restore the original device flash

1. In the original firmware orb, stop serial monitors and other processes using
   the Note 4C. Keep the device powered and connected throughout the operation.
   Do not assume `/dev/ttyACM1` is permanent.
2. Confirm exactly one live USB device with VID/PID `303a:1001` and serial
   `80:45:6B:37:55:E8`. Its associated sysfs tty major/minor must match the
   character node `/dev/note4c/serial`. The tested value was `166:1`, not a value
   to hard-code. `/dev/ttyACM0` and `/dev/bus/usb` must remain absent. The retained
   `rollback.py` checks the exact identity/node and backup length/hash before
   writing; inspect that helper before use and stop if it or the backup is missing.
3. From `/home/user/workspace/repo` in that firmware orb, check flash identity and
   security with the pinned device tool. These commands reset the device into
   flashing mode, so run them only inside the approved rollback window:

   ```bash copy Copy Flash Preflight
   mise run //:tailnet -- exec -- uv tool run --from esptool==5.1.0 esptool \
     --chip esp32s3 --port /dev/note4c/serial --baud 115200 \
     --before usb-reset --after no-reset --connect-attempts 1 flash-id

   mise run //:tailnet -- exec -- uv tool run --from esptool==5.1.0 esptool \
     --chip esp32s3 --port /dev/note4c/serial --baud 460800 \
     --before no-reset --after no-reset get-security-info
   ```

   The verified device had 16 MB flash, MAC `80:45:6b:37:55:e8`, Secure Boot
   disabled and Flash Encryption disabled. Stop on an identity, capacity or
   security mismatch. This procedure does not cover a differently secured device.

4. Run the tested identity/hash-pinned restore helper:

   ```bash copy Copy Firmware Restore
   mise run //:tailnet -- exec -- uv run --with esptool==5.1.0 python \
     /home/user/workspace/repo/.amp/in/orb-backup/note4c-current/rollback.py --restore
   ```

   It writes the full backup at offset `0x0` with `--before usb-reset` and
   `--after no-reset`. It then independently runs `verify-flash 0x0` on that
   same backup with `--before no-reset --after no-reset`. Require successful command
   exits and `Verification successful (digest matched).` A partition-only or
   app-only restore is insufficient because Gallery and TRMNL use different
   partition, NVS and filesystem layouts.

5. The helper leaves the device in the ROM bootloader. If the approved outcome
   includes booting Gallery, the following re-verifies all original bytes and
   requests a reset after verification:

   ```bash copy Copy Verify And Request Boot
   mise run //:tailnet -- exec -- uv tool run --from esptool==5.1.0 esptool \
     --chip esp32s3 --port /dev/note4c/serial --baud 460800 \
     --before no-reset --after hard-reset verify-flash 0x0 \
     /home/user/workspace/repo/.amp/in/orb-backup/note4c-current/full-flash.bin
   ```

   The reset mechanism was exercised with the TRMNL image. **Booting restored
   Gallery was not verified in the November round trip.** Check actual application
   identity and the physical panel afterward; a reset message alone is not proof
   of boot. Original Gallery may sleep and remove USB again.

The tested sequence restored and verified all original bytes from a running
maintenance application, then reflashed the same TRMNL candidate and verified its
boot, without another physical button press. The `/dev/note4c/serial` alias hides
PID discovery from esptool, so automatic reset selection failed. Explicit
`--before usb-reset` worked from the running app; use `--before no-reset` only
when already in the bootloader/stub. Do not substitute the build-time merger's
esptool version for device-tool version `5.1.0`.

For serial application monitoring, set both DTR and RTS false **before opening**
the port. DTR true yielded no application output in the test. Even a monitor open
can reset this device, so measure uptime from the observed boot/reset rather than
from monitor startup. The maintenance image leaves normal TRMNL OTA enabled;
later provisioning or updates can replace the tested image.

#### Roll back the orb filesystem only if necessary

This is a manual NUC host recovery, not an operation available inside the orb.
The existing `Deploy NUC` workflow has no container-rollback operation. An
authorized host operator must use the dedicated rootless account and its
`/etc/amp-orbs/storage.conf`, never the rootful Podman store.

The migration receipts name two different retained states:

- Original pre-serial container:
  `amp-01a1e7c4-98e1-76f3-a326-18609825b5a3-pre-note4c-20261118-025104-421912`.
  It has **no device mapping**. Its image is `localhost/` followed by that name
  and `:disk`.
- Pre-hotplug replacement:
  `amp-01a1e7c4-98e1-76f3-a326-18609825b5a3-pre-note4c-20261118-051554-846501`.
  It has the **obsolete fixed-tty mapping**, which can prevent startup when the
  Note 4C is absent. Its image follows the same `localhost/NAME:disk` pattern.

Choose deliberately; do not treat the newer container as equivalent to the
unmapped original. The current hotplug orb is
`amp-01a1e7c4-98e1-76f3-a326-18609825b5a3`.

1. Preserve the current disk and separately verified private flash-backup copy
   described above. Record current checkout/evidence baselines and the selected
   retained container/image. Confirm `hostname` is `nuc` and inspect the exact
   containers before changing names.
2. Pause the firmware thread in Amp and confirm its container is stopped. Do not
   wake it during recovery. As `amp-orbs`, stop
   `amp-orb-provider.service` through its user manager. This temporarily suspends
   provider lifecycle requests for other orbs; do not stop their containers.
3. With `HOME=/var/lib/amp-orbs`, `XDG_RUNTIME_DIR=/run/user/$(id -u amp-orbs)`
   and `CONTAINERS_STORAGE_CONF=/etc/amp-orbs/storage.conf`, acquire
   `/var/lib/amp-orbs/.local/state/amp-orbs/dispatch.lock` as `amp-orbs` using
   `flock`. Keep it held through both renames. Close the lock descriptor in
   Podman child processes, as the dispatcher's `podman` wrapper does.
4. Confirm the current and selected retained containers are stopped and carry
   `io.dotfiles.amp-orb=true`. Rename the current container to a new unused
   recovery name. Do not remove it. Rename the selected retained container to
   `amp-01a1e7c4-98e1-76f3-a326-18609825b5a3`. If the second rename fails, restore
   the first name before releasing the lock; do not wake a missing canonical orb.
5. For an interrupted migration, inspect the per-orb `-serial-migration` marker.
   Remove only that marker, only after the intended disk is restored under the
   canonical name. Never unlink or replace `dispatch.lock`.
6. Release the lock, restart the provider controller and wake the same firmware
   thread so Amp supplies a fresh bootstrap token. Compare the restored checkout
   and evidence against the selected snapshot's baseline, not the newer disk's.
   Keep the newer disk and all snapshots for recovery of later work and backup.

Container renames do not revoke the deployed grant for future containers. To
remove future Note 4C access, separately authorize a source change removing the
NUC type-policy/udev/export wiring and publish it through the [main-first workflow](candidate-ci.md), followed by the exact green-main deployment included in that request. Review running containers too; removing a create flag does not change
an existing mapping. Do not revoke access merely to restore device firmware.

## Installation boundary

Requested host installation or repair includes activation, necessary restarts,
and disk-preserving recovery without another approval. Leave unrelated pending
drift alone; handle capacity, storage, and service-continuity checks before writes.
Stop only for a password or credential you cannot satisfy. Publication and
provider registration retain their separate authorization boundaries. Keep
hosted orbs as the default and public portals disabled. Do not reuse `emiller`,
`amp`, their credentials, their home directories, or the rootful Podman socket.

The existing `Deploy NUC` workflow has an opt-in `orb_pilot` input. Request it
through `scripts/nuc_shipping.py request --orb-pilot` with the exact published
SHA, existing receipt, owner thread, and explicit deployment authority. Its
usual exact-main CI, identity, and deployment-lock guards still apply. Other
NUC deployments do not run the pilot's capacity or smoke tests by default.

`scripts/amp-orb-pilot.sh preflight` checks host identity, cgroup v2, at least four
online CPUs, 5 GiB available RAM, and 100 GiB free on local `/var/lib` storage before
activation. The post-deploy `verify` mode checks actual rootless resource limits,
disk resume, and snapshot cloning with Amp's image. It deletes only its disposable
smoke containers and snapshot. This is backend evidence, not an Amp thread test.

For a requested inherited-lock repair, add `--recover-orb-pilot` to
the shipping request alongside `--orb-pilot`. After live capacity passes, the
workflow stops the dedicated provider and only its labeled containers, preserving
all disks and images. It verifies the existing lock is released without unlinking
it, then activates the tested dispatcher and runs backend verification before
starting the provider again. This interrupts pilot shell processes, not home
services. A failure leaves the controller stopped for investigation. It is not
enabled by default or by diagnostic-only requests.

To investigate lifecycle failures without rebuilding or restarting anything,
dispatch the same workflow with `operation=orb-diagnostics` and its exact
published main SHA. It streams `scripts/amp-orb-pilot.sh diagnostics` through
the existing OIDC route. It reads controller state, only labeled containers'
running/start/finish fields, and recent controller journal entries. Amp's
redactor runs in the dedicated account before journal text leaves the NUC.
It does not print container environments, stop containers, or touch HA.

If cache usage blocks the 8-GiB policy, `operation=orb-memory-reclaim` runs one
cache-only maintenance pass through the same exact-main CI gate. It holds the
existing lifecycle lock and refuses to run with active orbs. Below 10 GiB of
available host memory, it syncs dirty data and drops recreatable kernel caches
once. It requires unchanged HA PID/start and active revision, then checks the
full 8-GiB allowance plus 2-GiB host reserve. It does not stop services, change
limits, delete container disks, or activate a revision. A failed headroom check
requires investigation, not a retry loop or a weaker reserve.

The module enables account lingering, installs Amp's mutable CLI independently,
and places the dispatcher at `/etc/amp-orbs/dispatch`. Provider registration must
run on the NUC in this account so the CLI stores its token there. Never paste the
token into a Space or thread, commit it, or pass it as a command argument.

After deployment, an operator with existing NUC access completes authentication
and registration interactively:

```bash
sudo -u amp-orbs -H bash -lc '~/.amp/bin/amp login && ~/.amp/bin/amp orb provider create --workspace the-millers nuc-orbs'
sudo -u amp-orbs -H mkdir -p /var/lib/amp-orbs/.config/amp
sudo -u amp-orbs -H touch /var/lib/amp-orbs/.config/amp/orb-provider-ready
uid=$(id -u amp-orbs)
sudo -u amp-orbs env XDG_RUNTIME_DIR="/run/user/$uid" systemctl --user start amp-orb-provider.service
```

Leave normal repository setup enabled. No orb types are required; if a type is
added, the dispatcher accepts only `small`. Select `nuc-orbs` explicitly for the
test thread, not as the workspace default.

## Acceptance and rollback

The local preparation can validate shell syntax, unit syntax, and simulated
dispatch lifecycle behavior. Those checks do not prove Podman compatibility or
live host safety. A pilot is not ready until the approved host passes all of:

1. A test thread starts on the provider and reports Linux, a separate repository
   checkout, the expected CPU/memory limits, and no host filesystem mounts except
   the pinned firmware thread's Note 4C export directory.
2. A second simultaneous thread fails admission without affecting the first.
3. Pause and resume preserve an uncommitted sentinel file. A repeated pause and
   resume work. A snapshot produces a new thread without rerunning project setup.
4. A portal service returns after wake through the managed-service mechanism.
   Host loopback is not container loopback. LAN access does not confer HA API
   authorization, USB/Bluetooth access, or Matter discovery across container NAT.
5. Deleting only a disposable test thread removes its container; archiving it
   does not. Repeated delete is harmless. Inspect retained snapshot images.
6. Observe HA/Matter health, host load, and disk before and during the pilot.
   Do not run stress tests that jeopardize home automation.

To stop the pilot, stop and disable only `amp-orb-provider.service` in its
dedicated account. This stops future lifecycle handling, not running containers.
Inspect and stop only its labeled containers to release compute; preserve all
disks. Restore the provider before expecting paused threads to resume. Revoke
provider access in Amp only with separate approval. Keep existing runners and
the hosted default throughout so repair access does not depend on the pilot.
