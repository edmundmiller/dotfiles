# Steam Deck · SteamOS

Run [manage](manage) **from Meshify**, not on the Deck. SteamOS owns the OS;
the repo carries [network settings](../home-network.json) and replays them
over SSH. No flake activation or SteamOS read-only override is needed.

| Connection             | LAN                      | Policy                                                                                                               |
| ---------------------- | ------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| Steam Wired Connection | `192.168.1.60/24` static | Realtek dock, metric 50, autoconnect priority 10, gateway and DNS `.254`                                             |
| Aviato                 | `192.168.1.241` DHCP     | [Router reservation](../../docs/runbooks/home-network.md#deck-wi-fi-reservation), metric 600, autoconnect priority 0 |

## Fortnite returns to the library

If Meshify logs `Game Vulkan NV12 + NVENC H264` but Game Mode still shows
the library, check `DISPLAY=:0 xprop -root GAMESCOPECTRL_BASELAYER_APPID
GAMESCOPE_FOCUSABLE_WINDOWS` on the Deck. Steam requested Remote Play
(`413091`) but tagged the streaming window with Fortnite's shortcut ID
(`4204752901`). The user service puts Fortnite first in Gamescope's focus
list when it sees that stream and the normal `413091, 769` request. Match
the window class and ID because the title can still name the previous app
when Gamescope publishes the list. Keep the
window's original `STEAM_GAME` ID: changing it to `413091` shows video but
leaves Steam Input on the library layout. Meshify's Hyprland rule focuses the
game at launch. Both rules depend on the [shortcut](../meshify/omarchy/fortnite-shortcut) ID.

Tap **Steam** briefly to show the Deck menu and tap **Steam** again to
return to Fortnite. **B** closes the sidebar inside Big Picture. Steam can
draw that sidebar behind the stream without requesting a focus change, so
the service watches for new `onGlobalMenuButtonDown` events in
`webhelper_js.txt` and switches between the two windows only for Fortnite.

With the stream focused, the Deck's `controller_ui.txt` should show `202355`.
Meshify loads `fortnite/controller_neptune.vdf` for LT gyro aim or
`controller_neptune_gamepad_fps.vdf` with the stock layout.
Move a stick without touching the screen. Check for `Using Gamepad` in
`FortniteGame.log` under [the Epic prefix](../meshify/omarchy/docs/fortnite-secure-boot.md).

To restore, run from `hosts/steamdeck` on Meshify, substituting `.60` when docked:

```bash
deck=(ssh -i ~/.ssh/deckfix_rsa -o IdentitiesOnly=yes deck@192.168.1.241)
"${deck[@]}" 'install -Dm755 /dev/stdin ~/.local/bin/fortnite-focus' <fortnite-focus
"${deck[@]}" 'install -Dm644 /dev/stdin ~/.config/systemd/user/fortnite-focus.service' <fortnite-focus.service
"${deck[@]}" 'systemctl --user daemon-reload && systemctl --user enable fortnite-focus.service && systemctl --user restart fortnite-focus.service'
```

To undo, run `systemctl --user disable --now fortnite-focus.service` on the
Deck and reconnect. No Steam files or system partitions change.

## Restore after a reset

1. Attach Ethernet and join Aviato. Verify both profile names with `nmcli con show` and both MACs against inventory. The saved `Wired connection 1` isn't the Steam dock profile. Confirm `.60` is still available to this dock and outside DHCP.
2. From the repo root run `hosts/steamdeck/manage apply wifi` if wired addressing is broken, or `hosts/steamdeck/manage apply` over `.60`. At the sudo prompt, enter the **Deck user's password** from 1Password (`op://Private/Steamdeck/password`). SSH alone doesn't authorize NetworkManager, radio or sysctl writes.
3. Reboot docked when ready. The helper writes saved profiles without bouncing the SSH connection. It disables IPv6 on these two profiles (ignoring Wi-Fi IPv6 left a router-advertised default) and loads `/etc/sysctl.d/40-deck-cross-interface-arp.conf` immediately.
4. Run `hosts/steamdeck/manage path` after boot and resume. Expect both `all` and `default` ARP values at 1 and `.60` to Meshify. Undock and check `path wifi`, redock and start a new stream. Repeat after SteamOS updates.

See [stream diagnosis and Meshify firewall](../../docs/runbooks/home-network.md)
and [Advanced Client Options](../meshify/omarchy/README.md#steam-remote-play-to-the-steam-deck).

## Change the Deck password

**Resolved:** On December 14, 2026, we tried **Settings → Developer → Set user password**.
It failed to save the change. Connecting over SSH and running `passwd` worked.

To look up the current password, run `op read op://Private/Steamdeck/password`
only in a private, unrecorded terminal on Meshify. It prints the password.

Connect from Meshify:

```bash
ssh -i ~/.ssh/deckfix_rsa deck@192.168.1.60
```

At the `deck@steamdeck` prompt, run `passwd`. Follow the prompts and update
the Steamdeck item in 1Password after success.

## SSH access

Keep the devkit pairing and `sshd` on TCP 22 enabled for future agent access.
Try the existing Meshify identity first:

```bash
ssh -o IdentitiesOnly=yes -i ~/.ssh/deckfix_rsa deck@192.168.1.60
```

Use `.241` for Wi-Fi after checking the lease. On first connection to each
address compare the SSH fingerprint with `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`
in Deck Desktop Mode. The helper requires a known host key.

For a new development host only (separate from Remote Play pairing):

1. Enable Developer Mode in Settings → System. Under Settings → Developer → Development Kit select **Pair new host**.
2. On Meshify use the existing public key. Only if the identity is absent, create it with `ssh-keygen -t rsa -b 4096 -f ~/.ssh/deckfix_rsa -C Meshify-Amp-RemotePlay-Fix`. Never overwrite an existing key.
3. Substitute the verified current Deck address if needed. Send only the `.pub` file to the SteamOS devkit service:

   ```bash
   curl -fsS http://192.168.1.60:32000/properties.json
   curl -fsS --data-binary @"$HOME/.ssh/deckfix_rsa.pub" http://192.168.1.60:32000/register
   ```

4. Approve only the expected Meshify request from `.88` on the Deck. Expect `Registered`, then verify SSH.
