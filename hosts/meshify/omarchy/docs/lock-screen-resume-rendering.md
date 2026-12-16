---
purpose: Record meshify's apparent password-input failure after suspend and the evidence for stalled lock-screen rendering.
applies_to: Omarchy lock screens that accept typing on a fresh lock but appear to require a click after resume.
entrypoint: Read the observations and upstream evidence before changing password focus or installing a resume workaround.
verification: Confirm visible typing after an authorized suspend/resume cycle without pointer movement; never capture real password keycodes.
update_when: A workaround is tested on meshify, installed versions change, or upstream identifies a fix.
---

# Lock screen appears to ignore typing after resume

Research date: 2026-09-27. The symptom remains unresolved. Stalled rendering is
the leading explanation, not a confirmed diagnosis on meshify. A post-resume
renderer reload was installed on 2026-10-19 with the user's approval. On
2026-10-21, the user reported that the symptom persisted with it installed.

Meshify now runs Lock Screen Explorer with a 30-second blanking delay.
The [idle display policy](../README.md#idle-display-policy) powers down the
OLED without suspending the host. Manual suspend/resume with Explorer remains
untested. The observations below describe the earlier lock implementation.

## What happened on meshify

The user could type into a freshly opened lock screen without clicking. After
`systemctl suspend` and wake, they reported needing to click the password field.
We did not establish whether those earlier keystrokes were lost or merely
invisible.

Installed packages during the investigation:

| Package        | Version              |
| -------------- | -------------------- |
| hyprland       | 0.56.2-1             |
| hypridle       | 0.1.8-1              |
| omarchy        | 4.0.0-1.2            |
| quickshell-git | 0.3.0.r20.g28771c7-1 |

The custom `edmundmiller.lock` password view was identical to the installed
stock view. Its service differed only in the blanking timeout: thirty seconds
instead of five. Switching to stock would therefore not change the password
focus implementation examined here.

An experimental patch called `forcePasswordFocus()` when the Qt window became
active. A synthetic Qt test passed with that patch, but the user's real
suspend/resume test still failed. The patch and test were removed, and the
original live view was restored. Do not treat that synthetic test as evidence
that the actual bug was fixed.

## The upstream trace shows input arriving without a redraw

[Hyprland issue #16105](https://github.com/hyprwm/Hyprland/issues/16105), filed
2026-09-01, reports the same Hyprland revision with Omarchy and Quickshell.
The reporter's Wayland trace shows:

1. Hyprland sends keyboard focus and key events to the lock client after resume.
2. The client makes no new surface commits while the user types.
3. Pointer motion is followed by a pending frame callback, then surface commits.
4. The previously typed password dots appear together.

That trace supports a rendering stall in the reporter's session. It does not
prove the same cause on meshify or identify which component originally lost
the rendering progress. The issue was automatically closed under Hyprland's
issue-intake policy, not marked fixed by a maintainer.

[Discussion #15590](https://github.com/hyprwm/Hyprland/discussions/15590)
describes similar stale lock rendering on Hyprland 0.56 and 0.56.1 with
hyprlock. Its author reported an apparent recovery on August 3, then reported
the problem again after a clean installation on August 11. The different
hardware and lock client make this supporting evidence for the symptom, not
proof of an identical root cause.

On 2026-12-07 Hyprland merged [#17158](https://github.com/hyprwm/Hyprland/pull/17158)
for discussion #15590. It schedules a repaint when the session becomes active
again instead of waiting for pointer motion. The official Omarchy builds
`0.57.2-12` and `0.57.2-12.1` both predate or omit the fix. Verify manual
resume after logging into the patched compositor before calling this resolved.

## Local backport for Omarchy 0.57.2-12

Use [Omarchy's package directory at 91555291e](https://github.com/omacom/omarchy-pkgs/tree/91555291e2c70c08cfe1d8d323fcc152924cfba7/pkgbuilds/hyprland).
Save [the upstream commit](https://github.com/hyprwm/Hyprland/commit/361cb009d331c0a17f9138e0c52c0ad2c7c92592.patch)
as `repaint.patch` there. Apply [the recipe patch](../patches/hyprland-resume.patch)
with `patch -p1`, then run `makepkg` with the matching build dependencies.
The recipe verifies the upstream checksum and applies the repaint after all
eight Omarchy patches. It disables debug packaging and link-time optimization
to keep the local build within Meshify's available memory.

Install only `hyprland` with `pacman -U`, then log out and back in. A config
reload cannot replace the running binary. The local release `12.0` sorts
between `12` and `12.1`, so a normal Omarchy upgrade can replace the backport
even before upstream ships the fix. Do not pin the compositor independently of
its plugins. To roll back on the original stack, reinstall the cached
`hyprland-0.57.2-12-x86_64.pkg.tar.zst` and start a fresh session.

## The post-resume renderer reload remains unverified

The issue author reports that running `forcerendererreload` several times
after logind announces resume restores rendering. They provide neither an
exact watcher implementation nor controlled evidence for the required timing
or number of retries.

The [v0.56.2 dispatcher implementation](https://github.com/hyprwm/Hyprland/blob/v0.56.2/src/config/shared/actions/ConfigActions.cpp#L1197-L1214)
reapplies monitor rules across outputs. This is broader than requesting one
repaint and can cause visible flashing or output reconfiguration. Start with
one delayed invocation if testing this workaround; add bounded retries only
if observations justify them. An arbitrary one-second delay is not an
upstream ordering guarantee.

At investigation time, both the repository and
live configuration lacked `general.after_sleep_cmd`. The
[official hypridle documentation](https://wiki.hypr.land/Hypr-Ecosystem/hypridle/)
defines that option for the post-sleep D-Bus event, so no separate logind
watcher is needed.

After the user reported recurrence with Omarchy 4.0.4-1, Hyprland 0.56.2-2,
and hypridle 0.1.8-2 installed, the repository configuration was updated to
run one renderer reload one second after resume. It uses the installed
Hyprland Lua dispatcher, `hl.dsp.force_renderer_reload()`.

On 2026-10-19, the user authorized installation and a hypridle restart. The live
configuration now matches the repository, and `omarchy restart app hypridle -q`
replaced the existing process with exactly one running instance. The journal
showed successful startup with no reported configuration errors. No suspend or
renderer reload was triggered during installation.

### The first deployed workaround did not resolve the symptom

On 2026-10-21, the user reported another failure. The live configuration still
matched the installed workaround, exactly one hypridle process was running,
and a read-only Lua query confirmed that `hl.dsp.force_renderer_reload` exists.
However, that process's stdout and stderr both pointed to `/dev/null`. There
was no record proving whether the resume command ran or what it returned.

The journal recorded system resume at 19:30:44 America/Chicago, a later power
button event at 19:37:06, keyboard device detection at 19:37:14, and unlock at
19:37:18. This suggests a resume-only hook may precede the user's interaction
by several minutes. It does not prove why the display needed a click.

The [hypridle hook](../config/hypr/hypridle.conf) still runs after manual
suspend. Check `journalctl -b -t omarchy-resume-render` for the start marker
and dispatcher output. Powering down the OLED alone does not run that hook.

The documentation's example enables display power after resume. That does not
establish a fix for stalled frame callbacks when the display is already on.
Meshify's installed `omarchy-brightness-display on` deliberately skips its DPMS
dispatch when all active displays are on. Its comment warns that redundant
enabling can cause a resume-time flash. Do not edit that package-owned script
to implement a persistent workaround.

## Continue without exposing passwords or disrupting the session

- A requested lock/resume repair includes necessary suspend tests, workaround
  installation, and idle-service restarts without another approval. Preserve
  unrelated session state and arrange a reliable wake path before suspending.
  Stop only if wake or unlock needs a credential you cannot supply, and name it
  in one line.
- During the requested test, check whether typing and pressing Enter unlocks the
  session without pointer movement even when no dots appear. That would
  support input delivery despite stalled rendering.
- Never capture raw Wayland keyboard events while entering a real password.
  Keycodes can reveal it. Use harmless test input or focus/render metadata.
- Follow the [locked-plugin reload warning](plugin-reload-lock-crash.md) before
  changing anything in the watched live plugin directory.
- Verify a proposed workaround with actual suspend/resume and visible typing
  before pointer movement. Record whether it causes flashes, delayed redraws,
  or monitor changes. Passing a QML focus test alone is insufficient.

The investigation and user-observed test results are in the
[Amp thread](https://ampcode.com/threads/T-01a0e0c0-905d-701f-b278-aff5bafcf39d).
