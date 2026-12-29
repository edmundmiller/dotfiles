# Meshify Gaming

Run `./prepare`, `./pair wifi` (or `dock`), then `./install-host` from a
Meshify desktop terminal. The last step needs sudo. Sign in to Steam in the
local viewer, enable Remote Play, check Storage for `/mnt/games/GameLibrary/Steam`,
then exit Steam and close the viewer. The viewer uses a private Unix socket.
After installation use `./sign-in` to reopen the desktop. It needs sudo only
when the installed launcher differs. It requests a session through the path
unit and prints the current attempt's journal on failure. Closing the viewer
ends setup without relying on a cached sudo password. Only the local user
can request sign-in mode; the Deck key still accepts only `start`.

From Game Mode launch **Wake Meshify**, wait for it to exit, then select
**meshify-gaming** on PoE2. The shortcut sends a LAN magic packet directly
and retries the start-only SSH command for three minutes. Meshify must be
awake or suspended, not waiting for disk decryption. `meshify.local` follows
DHCP. The game host takes `.59` outside the DHCP pool after an ARP check.
The Deck key authorizes startup only. Steam handles streaming authentication.
The service waits 15 minutes after the game exits; disconnecting with PoE2
still running leaves it available for reconnect.

The container shares the GPU and kernel, including `/dev/uinput` for Steam.
It is not a VM security boundary. Virtual input can reach the host. Only new
virtual Xbox-style pads are mirrored into the guest, not physical keyboards.
No desktop session socket, home directory or Docker socket is mounted. The
gaming desktop has its own Steam login and writable Btrfs clone. Changes to
one game installation consume space independently of the other.

## Verify and roll back

Check `journalctl -b -u meshify-deck -u meshify-gaming` and the Deck's
`~/.local/state/meshify-gaming/launcher.log`. With Omarchy locked, verify
PoE2 input, audio, 1080p60, NVENC in the gaming Steam streaming log, and no
input on the physical desktop. Quit PoE2 and check `systemctl is-active
meshify-gaming` after 16 minutes. Test again after suspend.

To revoke startup, disable `meshify-deck.service` and `meshify-gaming.path`
with `sudo systemctl disable --now`. After exiting games, stop
`meshify-gaming.service`. Remove the two Deck-only TCP 2223 rules by number
from `sudo ufw status numbered` (highest first), remove the installed
`85-meshify-gaming.rules`, reload udev rules and remove the `meshify-gaming`
Docker network. Remove **Wake Meshify** through Steam's shortcut menu.
Keep `/var/lib/meshify-gaming` (login, games, saves) and both machines'
`~/.local/state/meshify-gaming` (keys, staging and shortcut backup) intact.
