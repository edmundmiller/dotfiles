---
purpose: Diagnose STAR WARS Galactic Racer's quit-time SIGSEGV under Proton and mute its crash popups.
applies_to: meshify (Arch/Omarchy) playing Steam app 4078430 with Proton 10.0 or Experimental.
entrypoint: Match the crash signature below before trusting a new crash to the same cause.
verification: omarchy-crash-mute with no arguments lists wine64-preloader as muted.
update_when: Proton fixes the exit crash upstream, the game changes engine or Proton behavior, or Omarchy's crash watcher changes.
---

# Galactic Racer quit crash: diagnosis and muted popups on Meshify

STAR WARS Galactic Racer (Steam 4078430, UE5 `SWGR-Win64-Shipping.exe`) crashes
or hangs on every deliberate in-game quit under Proton. The save syncs before
the quit finishes, so the crash never costs progress. Omarchy shows
"Process crashed: wine64-preloader" popups and systemd stores coredumps.

## Crash signature (from six coredumps, 2026-12-12)

| Field   | Observed value                                             |
| ------- | ---------------------------------------------------------- |
| Thread  | RHIThread                                                  |
| Signal  | SIGSEGV, fault address `0x2f0`                             |
| Site    | Wine ntdll `save_context`, reading TEB+0x2f0 (dr0)         |
| Cause   | `NtCurrentTeb()` (=`pthread_getspecific(teb_key)`) is NULL |
| Meaning | nested fault inside Wine's own SIGSEGV handler at shutdown |

One quit in seven hung instead: GPU sync deadlock (GameThread in
`vkWaitSemaphores`, RHIThread in `NtWaitForAlertByThreadId`). Same broken
shutdown, different severity.

## Mechanism (live gdb capture, 2026-12-13)

Quit teardown races Wine's recoverable probe faults against thread TEB/TLS
destruction:

- Threads take write-probe faults in `virtual_check_buffer_for_write`
  (`NtReadVirtualMemory`, stack-top guard page). Recoverable when the TEB is alive.
- Each fault runs `segv_handler → save_context`, which reads the thread's TEB.
  Captured 17 times live, including on RenderThread 0.
- wineserver then SIGUSR1-suspends remaining threads; when a handler lands on a
  thread whose TEB lookup returns NULL, the nested `TEB+0x2f0` read kills the
  process, which is what the six coredumps preserved.
- Under gdb the quit exits clean (exit 0): ptrace perturbs the race. The crash
  is a timing race, not a deterministic fault.

Known upstream family, root cause still open:

- ValveSoftware/Proton#10343 (Darktide): identical site, NULL `NtCurrentTeb`,
  `+0x2f0`, on normal quit. Closed as duplicate of #6573.
- Same family: Proton#10299 (Overwatch), Proton#10320 (FF Resonance).
- GE-Proton hotfix 0073 patches the same mechanism class (exit-time signal
  handlers on uninitialized or destroyed TEBs).

## Mute run on 2026-12-13

The crash is cosmetic for saves, so the popups were muted:

```sh
omarchy-crash-mute wine64-preloader    # mutes popups for this basename
omarchy-crash-mute                     # verify: lists muted programs
omarchy-crash-mute wine64-preloader off  # undo when Proton fixes the exit
```

The watcher keys on the executable basename, so it covers every Proton game's
`wine64-preloader` exit, not only Galactic Racer. `steamwebhelper` was already
muted before this run. Unmute before investigating a NEW crash, or the popups
that would have surfaced it stay hidden.

## Evidence and restored state

- Evidence: `~/Backups/galactic-racer-proton-20261212-170446/` on meshify.
  `session8-quit-gdb.log` is the live quit capture; `session8-notes.txt` is the
  timeline; earlier sessions hold the coredump analyses.
- Coredumps: `/var/lib/systemdump` on meshify (six, listed in the notes).
- Steam settings used during capture (Proton Experimental, `PROTON_LOG=1`)
  were restored to Default (Proton 10.0-4), launch options empty.
