---
purpose: Operate the independent NUC observer for Meshify standby.
applies_to: The emiller user timer and its private local state.
entrypoint: bin/hey.d/meshify/observer-install
verification: python3 -m unittest discover -s tests -p test_meshify_standby_observer.py
update_when: Observer thresholds, commands, delivery, or installation change.
---

# Meshify standby observer

The NUC's `emiller` user runs `meshify-standby-observer.timer` every five minutes.
The observer calls only the exact `standby` command over the SSH connection pinned
by `bin/hey.d/meshify/play`. It does not depend on HA, wake Meshify, suspend it, or
launch games. Installation checks that `wake-meshify` exists without executing it.

## Local command contract

`~/.local/bin/meshify-standby-observer status --json` reads local state without
contacting Meshify or the webhook. JSON is the default for every successful command.
Status returns exit code 0 even when an incident is pending. Invalid commands and
incorrect incident IDs return 2. Operational errors return 1 without secret details.

The status object contains these fields:

| Field                  | Meaning                                                                                                                                  |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `sampled_at`           | Last completed sample time in Unix seconds, absent before the first sample.                                                              |
| `observation`          | Last `reachable`, `state`, concise `reason`, and remote `timestamp` and `suspend_count` when valid. Initially null.                      |
| `observer_stale`       | True before the first sample or when its age exceeds 450 seconds or the clock moves backward.                                            |
| `continuous_since`     | Start of the continuous reachable quiet, error, or stale window, otherwise null.                                                         |
| `suspend_count`        | Last fresh remote count, absent until one arrives.                                                                                       |
| `suspend_confirmed_at` | Local time when a fresh higher count confirmed suspend, otherwise null. This is a detection time, not a sleep timestamp.                 |
| `incident`             | Null, or `{id, started_at, detected_at, acknowledged_at, reason, minutes}`. The UUID, reason, and duration remain fixed through retries. |
| `notify`               | True for a current, unacknowledged incident while the observer is fresh.                                                                 |
| `delivery`             | Last attempt's `{attempted_at, accepted}`, when an incident has attempted delivery. No endpoint or token.                                |

An incident opens after 1,800 seconds of continuous reachable `quiet`, `error`, or
`stale` observations. Transitions among these states preserve the window. A remote
timestamp older than 180 seconds or more than 60 seconds ahead is stale. The
observer does not trust stale suspend counts.

Unreachable observations, sampling gaps over 450 seconds, backward clock changes,
`active`, `busy`, or any fresh suspend-count change clear the window and incident.
A higher count confirms suspend even after an unreachable interval. A lower count
resets the baseline without claiming suspend. Offline alone never means sleep.

`sample --json` performs one observation, saves it atomically, and attempts webhook
delivery when `notify` is true. A file lock serializes sampling and acknowledgment.
Only the last snapshot is retained under
`~/.local/state/meshify-standby-observer/state.json`, with private permissions.

`ack INCIDENT_ID` acknowledges that exact current incident without clearing the
window. Repeating acknowledgment preserves its timestamp. Use this only after
acceptance when handling delivery manually. Timer delivery acknowledges
automatically after an HTTPS 2xx response and retries failures with the same ID
and immutable payload.
The webhook's 2xx response establishes durable queue acceptance. The receiver
validates authentication and payload afterward, so initial verification also
requires a matching authenticated receiver-ledger entry.

## Installation and removal

On the NUC, `bin/hey.d/meshify/observer-install` copies the source and pinned public
host key into `~/.local/share/meshify-standby-observer/`, installs user units, enables
the timer, and samples once. It uses the existing on-disk SSH identity. It makes no
NixOS changes. The timer runs through logout because `emiller` has lingering enabled.
Rerunning the installer updates only its own files and restarts only its own units.

`bin/hey.d/meshify/observer-install uninstall` disables the timer and removes its
units, runtime source, public host key copy, and command link. It retains private
state and alert credentials so removal does not discard incident history or secrets.

## Webhook configuration

`configure-alert FILE` reads a private JSON transfer file containing `{url,token}`
and installs it as `~/.config/meshify-standby-observer/alert.json` with mode 0600.
The URL must use HTTPS. The command never prints the credentials. After testing
and confirming receipt with the receiver, remove the scratch transfer file.

`test-alert --json` sends a unique `test-UUID` with `test:true`, reports its ID and
queue acceptance, and leaves incident state unchanged. Confirm that ID in the
receiver ledger before declaring delivery verified.

Alerts use `Authorization: Bearer <token>` and `Idempotency-Key: <incident ID>`.
The JSON body is `{id:string,reason:string,minutes:integer,test:boolean}`. Normal
incidents use `test:false`. HTTPS redirects are rejected. Credentials stay in the
private file and process memory, never command arguments, status, or logs.
No recurring model schedule is involved.
