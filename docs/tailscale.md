---
purpose: Describe Tailscale ownership, Rex remote access, and the reference agent architecture.
applies_to: Tailscale module, host tunnel, tailnet services, or Rex phone setup.
entrypoint: Read this doc, then modules/services/tailscale.nix.
verification: On Darwin, build darwin-tailscaled-owner-assertions and verify the GUI connection and Rex access. On NixOS, check tailscaled is active.
update_when: Tunnel ownership, Rex endpoints, ACLs, or Tailscale service wiring changes.
---

# Tailscale

## ACL Policy (GitOps)

ACLs are managed via **https://github.com/edmundmiller/tailnet** — not the Tailscale admin console directly.

```bash
# Clone, edit, push — GitHub Action syncs to Tailscale
cd /tmp && git clone git@github.com:edmundmiller/tailnet.git
vim tailnet/policy.hujson
cd tailnet && git commit -am "update ACL" && git push
```

The repo has a GitHub Action (`.github/workflows/tailscale.yml`) that:

- **On push to main:** applies the ACL via `tailscale/gitops-acl-action`
- **On PR:** tests the ACL without applying

Requires `TS_API_KEY` and `TS_TAILNET` secrets in the repo settings.
Generate API keys at https://login.tailscale.com/admin/settings/keys

## Tailscale Services (`svc:`)

NUC declares named services through `services.tailscale.serve.services`:

| Service        | URL                                              | Module                       |
| -------------- | ------------------------------------------------ | ---------------------------- |
| Home Assistant | `https://homeassistant.cinnamon-rooster.ts.net/` | `modules/services/hass/`     |
| Homebridge     | `https://homebridge.cinnamon-rooster.ts.net/`    | `modules/services/hass/`     |
| OpenCode       | `https://opencode.cinnamon-rooster.ts.net/`      | `modules/services/opencode/` |

Services need **two things** to work:

1. **Nix declaration** in the owning module, for example:
   ```nix
   services.tailscale.serve = {
     enable = true;
     services.homeassistant.endpoints."tcp:443" = "http://localhost:8123";
   };
   ```
2. **ACL grant** — in `policy.hujson`, services need an explicit grant:
   ```hujson
   {
     "src": ["autogroup:member"],
     "dst": ["svc:homeassistant", "svc:homebridge", "svc:opencode"],
     "ip":  ["*"],
   }
   ```

Without the ACL grant, you get "Advertising the service, but some required ports are missing".

The upstream `tailscale-serve.service` applies one generated configuration with
`tailscale serve set-config --all` and reapplies it when declarations change.
It owns all named services on the host daemon, including removal of undeclared
services. Do not mix it with manual or per-service Serve writers.
The shared Tailscale module retries failed configuration attempts every two
seconds. Stopping or disabling the shared unit withdraws all named services
without resetting node-level forwarding. Restarting the unit withdraws and then
reapplies its routes. Backends can start independently; registration does not
wait for them.
Inspect `journalctl -u tailscale-serve` and `tailscale serve get-config --all`.
qBittorrent uses a separate container daemon with node-level TCP forwarding and
does not join this configuration. This change does not create VIP definitions
or change tailnet grants.

## Module: `modules/services/tailscale.nix`

Enables Tailscale with:

- Shell aliases (`tsc`, `tsu`, `tsd`, `tss`)
- NixOS: `tailscaled`, open firewall, operator mode (no sudo for `tailscale serve`), MagicDNS via resolved
- Darwin: Homebrew `tailscale-app` owns the system-wide tunnel and CLI; Nix supplies the MagicDNS resolver and aliases. Nix `tailscaled` and the Homebrew `tailscale` formula remain disabled. Rex supplies remote terminals through its separate embedded Tailscale node.

After an authorized `hey re`, open `/Applications/Tailscale.app`, approve any
macOS extension prompt, and sign in to the tailnet. Login and OS permissions
remain one-time runtime state outside Nix. Use the app's CLI at
`/usr/local/bin/tailscale` to check the connection.

The GUI variant cannot host Tailscale SSH. Reintroducing that feature requires
an explicit ownership migration back to open-source `tailscaled`, plus tailnet
SSH policy authorization. It is not needed for Rex remote access.

## Rex remote access and the current setup

Rex provides remote terminal sessions without Tailscale SSH. Its embedded
Tailscale node exposes Rex, not the whole machine's network. System-wide
Tailscale still connects browsers and other applications to tailnet services.
The macOS GUI app can provide that network connection alongside Rex. Hosting
Tailscale SSH instead requires the open-source `tailscaled` variant.

The [iOS connection table](#add-servers-in-rex-on-ios) lists the server addresses
and access policies. On 2026-11-06, the Mac reached both NUC and NAS through Rex,
and its own Rex node reported HTTPS available. NUC also authenticated to NAS as
`tag:nuc` and ran a terminal as `emiller` in `/home/emiller`.

NAS permits tailnet peers allowed by Tailscale ACLs, including tagged NUC clients.
Its configuration lives in `hosts/unas/default.nix`. NUC and Mac retain Rex's
owner-only policy.

The Mac successfully authenticated to the NUC's Rex API at that address as
`emiller`. This verifies the server connection, not an iPhone connection.
The NUC's Rex node is separate from its system-wide Tailscale identity at
`100.112.179.64`. Its declaration lives in `hosts/nuc/default.nix`; the Mac's
host entry and setup instructions live in [the Rex configuration](../config/rex/README.md#nuc-connection).

Before the GUI migration, the laptop used Nix-managed `tailscaled`. Inspection
through `/var/run/tailscaled.socket` found it online at `100.117.59.64`, with SSH enabled,
no health warnings, and a successful ping to the NUC. However, the old GUI
network extension was also active. Plain `tailscale status` reached that
logged-out extension instead of the healthy Nix daemon.

The September migration uninstalled the Homebrew app but did not successfully
deactivate its network extension. Rebuilds do not remove these leftovers because
Homebrew activation has `cleanup = "none"`. The diagnosis selected the Nix daemon
explicitly with this command, which applies only while that daemon is running:

```sh
tailscale --socket=/var/run/tailscaled.socket status
```

The selected configuration now uses the standalone GUI app for system-wide
networking and Rex for remote terminals. Verify activation separately: the Nix
launch daemon must be absent, the GUI CLI must report `Running`, and both local
Rex and an authenticated connection to the NUC's Rex endpoint must work. Keep
the old Nix daemon's state for rollback; do not log it out or delete its keys.

Migration verified on 2026-10-30 with Darwin generation 1754. Tailscale GUI
1.104.4 reported `Running`, no health warnings, and address `100.98.153.7`.
Both the shell and a fresh login shell resolved `tailscale` to
`/usr/local/bin/tailscale`; the Nix launch daemon was absent. The Mac reached
the NUC in 1 ms and authenticated to both Rex HTTPS endpoints as
`edmundmiller@github`, with the NUC serving account `emiller`. The Mac's Rex
server process and instance ID were unchanged. These checks ran from the Mac,
not the phone.

Published the migration as
[`32d74fb4d3895c575c19cc629baf6611cd4a26f1`](https://github.com/edmundmiller/dotfiles/commit/32d74fb4d3895c575c19cc629baf6611cd4a26f1)
and deployed it through `hey nuc switch` on 2026-10-30 after
[CI passed](https://github.com/edmundmiller/dotfiles/actions/runs/41111515763).
NUC generation 1524 reported that exact dotfiles revision and locked
agents-workspace revision `18ff9a586a01dd4f8b3276729a6cf273ac509cf5`.
SSH, Tailscale, and Rex were active; the automatic-upgrade timer was absent,
and no systemd units were failed. Both Rex endpoints authenticated successfully
from the Mac after deployment.

Edmund reported that the phone side appeared to be working on 2026-10-30 and
requested documentation rather than further troubleshooting. This is
user-reported status, not an independently observed iPhone connection test.
Use the [server addresses below](#add-servers-in-rex-on-ios) in Rex's server
settings, not as browser webpages.

## Reference: Jess Frazelle's Rex-based agent

In her [2026-10-29 post](https://x.com/jessfraz/status/2115791403624378474),
Jess Frazelle describes a personal agent that finds existing conversations and
proposes action items rather than only summarizing email. The linked
[jessfraz/agent repository](https://github.com/jessfraz/agent) uses Pi Durable for
persistent conversations and Rex for hosts, sessions, and terminals. A main
coordinator reuses the relevant task; workers run on macOS or Linux, with one
named Rex session per task and terminals for its subagents. A phone can access
the CLI through Rex.

Its [setup documentation](https://github.com/jessfraz/agent/blob/main/docs/setup.md)
also requires native Tailscale for agent coordinator/worker communication,
separate from Rex's embedded identity. The agent listens on the native Tailscale
interface at port 43187 and checks peer identity. This architecture does not
require Tailscale SSH. Rex replaces the remote-terminal use case, not every
application's need for system-wide Tailscale. This is a reference architecture,
not a record that her agent has been installed here.

## Add servers in Rex on iOS

1. Connect the iPhone's Tailscale app to `cinnamon-rooster.ts.net` under your
   owner account. Keep Tailscale connected while using Rex.
2. In Rex's server connection settings, add each address below. Use the label
   to distinguish the servers.

| Label | Rex server address                                   | Access                                                                |
| ----- | ---------------------------------------------------- | --------------------------------------------------------------------- |
| NAS   | `https://unas-rex.cinnamon-rooster.ts.net`           | Tailnet peers permitted by Tailscale ACLs; terminals run as `emiller` |
| NUC   | `https://nuc-rex.cinnamon-rooster.ts.net`            | Owner-only; terminals run as `emiller`                                |
| Mac   | `https://mactraitor-pro-rex.cinnamon-rooster.ts.net` | Owner-only                                                            |

Paste these into Rex, not Safari. A browser `404` at these addresses does not
mean Rex is offline. If scanning a pairing QR, use Rex's scanner rather than
the iPhone Camera, which opens Safari.

The addresses and Mac/NUC API connections were checked on 2026-11-06. This does
not establish that each connection has been tested from the iPhone.

## Rex on iOS: pairing QR opens Safari and returns 404

Rex's pairing QR code contains a plain HTTPS server address, not a credential or
an app deep link. Scanning it with the iPhone Camera opens Safari. Rex does not
serve a webpage at `/`, so Safari displays `404 page not found` even when the
server is reachable over Tailscale.

Paste the address into Rex's server connection settings instead. If the iOS app
offers a QR scanner, scan from there rather than Camera. The iPhone must be
connected to the same tailnet.

Get the current address on the Mac:

```sh
rex server tailscale pair --json
```

To check the connection through the Rex API rather than a browser, substitute
that address below:

```sh
rex --autostart=false -S 'https://<rex-host>.<tailnet>.ts.net' whoami --json
```

During the 2026-10-27 incident, the server logged an authenticated request from
`iphone` to `/` with status 404, while the CLI connected successfully through the
same HTTPS address. The user confirmed Camera was opening Safari. That browser
404 alone does not call for ACL changes, Tailscale reauthentication, or a restart.

## Tailnet Info

- Tailnet: `cinnamon-rooster.ts.net`
- NUC IP: `100.112.179.64`
- MagicDNS search domain configured in NixOS resolved

## References

- [Tailscale GitOps ACLs](https://tailscale.com/docs/gitops)
- [Tailscale Services](https://tailscale.com/docs/features/services)
- [ACL Grants](https://tailscale.com/kb/1324/acl-grants)
- [Tailscale Serve](https://tailscale.com/kb/1312/serve)
- [Tailscale SSH](https://tailscale.com/docs/features/tailscale-ssh)
- [Open-source tailscaled on macOS](https://github.com/tailscale/tailscale/wiki/Tailscaled-on-macOS)
