---
purpose: Recover the home LAN path between Meshify and the Steam Deck.
applies_to: AT&T gateway, Tailscale subnet routing and DNS, NUC wake, SteamOS and Omarchy.
entrypoint: Run hosts/steamdeck/manage path on Meshify during playback.
verification: Check both routes, Steam peers and receive rates before and during a fresh stream.
update_when: Addresses, adapters, subnet advertisements, firewall policy, display modes or DNS resolver policy change.
---

# Home network

Meshify and the dock share **192.168.1.0/24**. Steam video should cross the
LAN directly. The NUC wakes Meshify and routes **remote** clients into the LAN.

| Where               | Command                                                       | Healthy result                                                                    |
| ------------------- | ------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| NUC                 | `wake-meshify` then `timeout 20 tailscale ping --c=3 meshify` | Pong via `.88:41641` after resume. Retry the ping if still waking.                |
| Meshify, repo root  | `hosts/steamdeck/manage path`                                 | `.88` via `enp5s0` to both Deck addresses; Deck returns via `.60` dock.           |
| Meshify, undocked   | `hosts/steamdeck/manage path wifi`                            | SSH and new Deck traffic use Wi-Fi. The argument selects SSH only.                |
| Meshify, ASUS awake | `hosts/steamdeck/manage monitor`                              | DP-3 advertises and runs 4K240, scale 2, fullscreen VRR policy, no config errors. |

## Read a stream without guessing

Sample `path` idle, then again while playing a fresh **Stream from Meshify**
session. Pause other downloads. Compare the five-second receive rates: the
dock should carry the sustained increase. A UDP peer on `.60` corroborates it.
An empty UDP list is inconclusive because Steam can use unconnected sockets.
TCP 27036 is control. An old Wi-Fi control connection can outlive docking;
reboot docked to rebind it. Route lookups only predict new connections.

On December 14, 2026, the owner reported wired playback around 10:49 Central.
Deck → Meshify TCP setup took 5 ms. No later Deck UFW drops appeared in the
follow-up journal. After rebooting docked, both hosts showed Steam control
on **`.60:51741` to `.88:27036`** instead of Wi-Fi. The source port can change.
That confirms wired control; the playback test had no separate video capture.

## Start with the symptom

| Symptom                                                                                                              | What distinguishes it                                                                                                                                                                                                                                                                                                                      | Recovery                                                                                                                                                                                                                                                                                                                                     |
| -------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Dock attached, new traffic still on Wi-Fi                                                                            | Both profiles had the same automatic metric setting (`-1`). Check the effective default **and** connected `/24` routes.                                                                                                                                                                                                                    | [Restore Deck profiles](../../hosts/steamdeck/README.md): Ethernet 50, Wi-Fi 600. Keep Wi-Fi on.                                                                                                                                                                                                                                             |
| Wired route disappears after wake                                                                                    | `journalctl -u NetworkManager -b -g conflict` on Deck names its own Wi-Fi MAC for the retired `.245` lease. With `arp_ignore=0`, Wi-Fi could answer for Ethernet and trigger duplicate detection.                                                                                                                                          | Restore static `.60` **and** `arp_ignore=1`. Compare both neighbor MACs to inventory after resume. Metrics alone cannot restore a withdrawn route.                                                                                                                                                                                           |
| Indirect connection, peer `.222` or `tailscale0`                                                                     | `ip rule` consulted table 52 before `main`; `ip route show table 52` included the same LAN prefix via the NUC.                                                                                                                                                                                                                             | On Meshify: `sudo tailscale set --accept-routes=false`. Verify `RouteAll: false` with `hosts/steamdeck/manage path` after Omarchy restore. This declines all advertised subnets, retaining tailnet peers. Keep the NUC advertisement.                                                                                                        |
| Paired, but connection times out or video never starts                                                               | Default-deny UFW blocked incoming Steam. TCP 27036 worked while UDP 27031 still dropped.                                                                                                                                                                                                                                                   | Check `sudo ufw status numbered` and the journal below. After verifying lease ownership, `hosts/steamdeck/manage firewall` restores the four allows with Meshify sudo.                                                                                                                                                                       |
| Stream dies mid-game; every retry is a black screen while `manage path` stays green                                  | Host kernel OOM killed the game at the failure minute: `journalctl -k \| rg -i 'out of memory\|Killed process'`. Do not chase `Received a frame with present time of 0` spam or a near-zero SessionStats `AvgClientBitrate`: healthy streams on this setup show both, including a game presenting 60 fps from a hidden Hyprland workspace. | Free the host before touching the network: SIGTERM leftover game processes, then `steam -shutdown` and relaunch. Also SIGTERM a stale Deck `streaming_client` (`pgrep -af streaming_client`); the host logs `Deinitializing streaming` on clean teardown. Long PoE2 sessions grow toward a 10.5 GiB resident ceiling; watch zram saturation. |
| After restarting host Steam, Deck logs `Failed to connect to remote client ... result=35` and only connects indirect | Fresh Steam rebound **27037**, one past the ufw range, because it started while the old socket was still releasing. Host `remote_connections.txt` reads `Listening for connections on: 0.0.0.0:27037`; the journal shows `UFW BLOCK ... SRC=192.168.1.60 ... DPT=27037`.                                                                   | `steam -shutdown`, wait until `ss -tln \| rg 2703` shows no listener, relaunch, and confirm `Listening for connections on: 0.0.0.0:27036` plus a direct (non-relay) Deck peer before testing. Keep the range at `27031:27036`.                                                                                                               |
| Picture soft despite cable                                                                                           | Compare requested resolution, bitrate and NVENC in `~/.local/share/Steam/logs/streaming_log.txt`.                                                                                                                                                                                                                                          | Check [host and client settings](../../hosts/meshify/omarchy/README.md#steam-remote-play-to-the-steam-deck) before changing game profiles.                                                                                                                                                                                                   |
| ASUS stuck at 120 Hz or Mac dock black                                                                               | DSC is shared across inputs. A sleeping panel can report a phantom 240.                                                                                                                                                                                                                                                                    | Match [the pin and OSD](../../hosts/meshify/omarchy/README.md#asus-xg32ucwmg-on-dp-3); check the [TS5 path](macbook-dock-displays.md).                                                                                                                                                                                                       |
| Magic packet sent, LAN ping silent                                                                                   | `.88` ignored ICMP even when Tailscale answered. A pong proves networking, not desktop readiness.                                                                                                                                                                                                                                          | On Meshify check `nmcli -g 802-3-ethernet.wake-on-lan con show 'Wired connection 1'` for `magic`. See [session readiness](../../hosts/meshify/omarchy/README.md#remote-ready-to-play).                                                                                                                                                       |

```bash
journalctl -k --since '-10 min' --no-pager | grep 'UFW BLOCK' | grep -E 'SRC=192\.168\.1\.(60|241) '
```

Allow only `.60` and `.241` to TCP and UDP `27031:27036`. The helper adds
rules; it never deletes others. If DHCP changes, verify the Wi-Fi MAC first,
update the inventory and remove obsolete Deck rules by number (highest first)
with `sudo ufw delete NUMBER`. Recheck before each deletion. No port forwarding.

## Gateway and addresses

[Inventory](../../hosts/home-network.json) feeds the Deck helper. Treat leases
as observations unless marked `allocation: fixed`. Meshify, NUC, UNAS and the dock use Ethernet;
the Deck also stays on Aviato. `null` means no verified mapping. Seqeratop's
Rex endpoint identifies a service, not a host Tailscale IP. Private Wi-Fi MACs
can change. Match gateway entries against `ip neigh` and `tailscale status`.

From home open [AT&T HUMAX BGW320-500](http://192.168.1.254/cgi-bin/sysinfo.ha).
[Device List](http://192.168.1.254/cgi-bin/devices.ha) shows link and lease
history, including stale records. [Home Network → Status](http://192.168.1.254/cgi-bin/lanstatistics.ha)
shows DHCP `.64–.253`; `.60` is static on the Deck. For **Subnets & DHCP** or
**IP Allocation**, enter the **Device Access Code** from 1Password
(`op://Moni and Ed/mmrjjdvnv6z2dskcplhhffkmli/Device Access Code`)
in the local browser when prompted. It differs
from the Wi-Fi password. Keep it out of chat and files. Ask before changes.

[NUC configuration](../../hosts/nuc/default.nix) owns the subnet advertisement
and `wake-meshify` (UDP broadcast `.255:9` to Meshify's Ethernet MAC). Prefer
suspend. From an authorized NUC session, `mise --cd ~/.config/dotfiles run meshify:play`
also starts Rocket League. Don't use that as a wake-only probe.

### Deck Wi-Fi reservation

**Resolved:** The owner confirmed **Fixed Allocation** for the Deck's Wi-Fi
MAC (`steamdeck.wifi.mac` in the inventory) at `.241` under BGW320
[Home Network → IP Allocation](http://192.168.1.254/cgi-bin/ipalloc.ha).
Leave Aviato on automatic DHCP. The `steamdeck` dock row can show DHCP:
SteamOS sets `.60` manually on Ethernet, outside the pool.

To undo with approval, match the Wi-Fi MAC on that page, return only that
entry to DHCP and save. Reconnect Wi-Fi, check the new lease and update the
inventory and Meshify firewall if it changed. Remove the `allocation` marker.

## Tailnet DNS

**[family-ops](https://github.com/edmundmiller/family-ops) owns tailnet-wide DNS.**
Its guarded `TailnetDns/prod` stack (`infra/tailnet`) deploys only through the
owner-admitted `stock-operations` dispatches (`tailscale-dns-adopt`,
`tailscale-dns-manage`). Do not edit DNS in the Tailscale admin console; the
stack would orphan the change on its next plan.

Since December 15, 2026 the tailnet DNS override is **on**: every tailnet
device resolves through Tailscale MagicDNS (`100.100.100.100`) with NextDNS
upstream (DoH, profile `fp009d17f152c462c0`), not through the gateway
`192.168.1.254`. `resolvectl status` shows `tailscale0` carrying the `~.`
catch-all domain. LAN names the gateway used to resolve (for example
`attlocal.net` hosts) no longer resolve on tailnet devices; use
`*.cinnamon-rooster.ts.net` MagicDNS names or IP literals. The gateway UI at
http://192.168.1.254 still opens by IP.

| Check            | Command                        | Healthy result                                      |
| ---------------- | ------------------------------ | --------------------------------------------------- |
| Meshify/NUC path | `resolvectl query example.com` | Answers with `-- link: tailscale0`                  |
| MagicDNS         | `getent hosts nuc`             | `100.112.179.64`                                    |
| Upstream         | NextDNS test endpoint          | `status ok`, `protocol DOH`, `clientName tailscale` |

**Jodie (Moni's Mac) is opted out** with `tailscale set --accept-dns=false`
(`tailscale debug prefs` shows `CorpDNS: false`); it keeps its own resolver.
Undo with `tailscale set --accept-dns=true`, which returns it to the tailnet
override. The same `--accept-dns=false` is the per-device emergency opt-out
on any box; it survives restarts and touches nothing else.

To change or roll back the tailnet-wide policy, dispatch the family-ops
operation from a green-CI main head (`tailscale-dns-manage` performs exactly
one reviewed POST). Turning the override off is that same dispatch with the
override stage reverted, not a console edit.
