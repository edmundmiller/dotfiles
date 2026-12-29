"""Linux Steamworks experiment. With Rocket League running, use:
python3 scripts/steam_lobby_probe.py --rocket-league [--watch]

Select Create Party in the game. The read-only probe compares the active log
with Steam; --watch prints changes for five minutes. No game input or invites.

Without arguments, run with Steam idle. Uses Valve's Spacewar sample (480). Creates and leaves a
private lobby. A second process reads it without calling JoinLobby. No invites.
Set STEAM_API_SO to a trusted Linux x64 Steamworks redistributable if needed.
"""

import argparse
import ctypes as c
import os
import re
import subprocess
import sys
import time
from pathlib import Path

APPS = Path.home() / ".local/share/Steam/steamapps"
LIBRARY = (
    APPS
    / "common/Counter-Strike Global Offensive/game/bin/linuxsteamrt64/libsteam_api.so"
)
LOG = (
    APPS
    / "compatdata/252950/pfx/drive_c/users/steamuser/Documents/My Games/Rocket League/TAGame/Logs/Launch.log"
)
ID = c.c_uint64


class LobbyCreated(c.Structure):
    # Steamworks Linux ABI: LobbyCreated_t, callback 513.
    _layout_ = "ms"
    _pack_ = 4
    _fields_ = [("result", c.c_int), ("lobby", ID)]


class FriendGame(c.Structure):
    _layout_ = "ms"
    _pack_ = 4
    _fields_ = [
        ("game", ID),
        ("ip", c.c_uint32),
        ("port", c.c_uint16),
        ("query_port", c.c_uint16),
        ("lobby", ID),
    ]


def last_trio(lines, me):
    """Return the last three-person snapshot corroborated by both event streams."""
    result = None
    lobby = party = None
    steam, game = set(), set()
    for line in lines:
        if "SteamLobbyCreated:" in line:
            match = re.search(r"k_EResultOK .*LobbyId: (\d+)", line)
            lobby = match[1] if match else None
            party = None
            steam, game = {me}, set()
        if not lobby:
            continue
        if "Party: OnPartyCreated" in line:
            match = re.search(r"bWasSuccessful=\(True\) InPartyId:'([^']+)'", line)
            party = match[1] if match else None
            game.clear()
        member = re.search(
            r"HandleLobbyMemberStatusUpdate LobbyUID=(\S+) Members=(\d+) MemberIndex=(-?\d+) MemberID=(\S*)",
            line,
        )
        if member and member[1] == party:
            user = re.fullmatch(r"Steam\|(\d+)\|0", member[4])
            if not user or int(member[3]) < 0 or int(member[2]) > 3:
                game.clear()
                continue
            game.add(int(user[1]))
            if len(game) > int(member[2]):
                game.clear()
        event = re.search(
            r"SteamLobbyMemberUpdate: LobbyUID: (\d+), MemberUID: (\d+), .*UpdateEvent: (\d+)",
            line,
        )
        if event and event[1] == lobby:
            user_id = int(event[2])
            if event[3] == "1":
                steam.add(user_id)
            else:
                steam.discard(user_id)
        if len(game) == 3 and game == steam and me in game:
            result = game - {me}
    return result


def bind(lib, name, result, *args):
    fn = getattr(lib, "SteamAPI_" + name)
    fn.restype, fn.argtypes = result, args
    return fn


def interface(lib, version):
    ptr = bind(lib, version, c.c_void_p)()
    if not ptr:
        raise RuntimeError("Missing " + version)

    def method(name, result, *args):
        fn = bind(
            lib, "I" + version.split("_")[0] + "_" + name, result, c.c_void_p, *args
        )
        return lambda *values: fn(ptr, *values)

    return method


def current_party(lines, me):
    """Only consider a lobby created and entered by this player in this run."""
    lobby = party = None
    entered = False
    roster = {}
    size = 0
    for line in lines:
        if not line.endswith("\n"):
            break  # Proton may have flushed only part of the next event.
        if any(
            marker in line
            for marker in (
                "IsInParty=False",
                "Party Time out",
                "Log file closed",
                "SteamLobbyCreated:",
            )
        ):
            lobby = party = None
            roster.clear()
            entered = False
            size = 0
            created = re.search(
                r"SteamLobbyCreated: .*k_EResultOK .*LobbyId: (\d+)", line
            )
            if created:
                lobby = int(created[1])
        if not lobby:
            continue
        if "Party: OnPartyCreated" in line:
            created = re.search(r"bWasSuccessful=\(True\) InPartyId:'([^']+)'", line)
            party = created[1] if created else None
            roster.clear()
        if (
            "Party: HandleJoinLobby" in line
            and f"bWasSuccessful=(True) LobbyUID:'{party}'" not in line
        ):
            lobby = None
        if "SteamLobbyEnterResponse:" in line:
            entered = f"LobbyUID: {lobby}, EnterResult: 1," in line
        if "HandleLobbyMemberStatusUpdate" in line:
            member = re.search(
                r"LobbyUID=(\S+) Members=(\d+) MemberIndex=(\d+) MemberID=Steam\|(\d+)\|0\b",
                line,
            )
            if not member or member[1] != party:
                roster.clear()
                continue
            size = int(member[2])
            roster[int(member[3])] = int(member[4])
    members = set(roster.values())
    if (
        lobby
        and entered
        and me in members
        and len(members) == size
        and set(roster) == set(range(size))
    ):
        return lobby, members
    return None


def game_log_fd():
    # A closed game can leave a perfectly plausible party in Launch.log.
    pids = subprocess.run(
        ["pgrep", "-u", str(os.getuid()), "-x", r"RocketLeague\.ex"],
        capture_output=True,
        text=True,
        check=False,
    )
    for pid in pids.stdout.split():
        for fd in Path(f"/proc/{pid}/fd").glob("*"):
            try:
                if fd.samefile(LOG):
                    return fd
            except FileNotFoundError:
                continue
    sys.exit(
        "No running Rocket League process with Launch.log open. Start the game first."
    )


def previous_guests(me):
    # Warm-up matches and log rotation must not replace the tournament roster.
    saved = (
        Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
        / "rocket-league/trio"
    )
    if saved.exists():
        trio = {int(value) for value in saved.read_text().split()}
        if len(trio) != 3 or me not in trio:
            sys.exit("Saved trio does not match this Steam account")
        return trio - {me}
    for path in [LOG, *sorted(LOG.parent.glob("Launch-backup-*.log"), reverse=True)]:
        if path.exists():
            with path.open(errors="replace") as lines:
                guests = last_trio(lines, me)
            if guests:
                return guests
    return set()


def presence(lib, guests):
    if not guests:
        return "No previous trio found."
    friends = interface(lib, "SteamFriends_v018")
    friend = friends("HasFriend", c.c_bool, ID, c.c_int)
    playing = friends("GetFriendGamePlayed", c.c_bool, ID, c.POINTER(FriendGame))
    confirmed = {uid for uid in guests if friend(uid, 4)}
    game = FriendGame()
    playing_rl = {
        uid for uid in confirmed if playing(uid, c.byref(game)) and game.game == 252950
    }
    return f"Previous trio: {len(confirmed)}/2 Steam friends, {len(playing_rl)}/2 visible in Rocket League."


def rocket_league(lib, fd, watch):
    if interface(lib, "SteamUtils_v010")("GetAppID", c.c_uint32)() != 252950:
        sys.exit("Unexpected Steam app; stopping")
    user = interface(lib, "SteamUser_v023")
    me = user("GetSteamID", ID)()
    if not me or not user("BLoggedOn", c.c_bool)():
        sys.exit("Steam is not online")
    print("Rocket League running; Steam online, App ID 252950 verified.", flush=True)
    mm = interface(lib, "SteamMatchmaking_v009")
    owner = mm("GetLobbyOwner", ID, ID)
    count = mm("GetNumLobbyMembers", c.c_int, ID)
    member = mm("GetLobbyMemberByIndex", ID, ID, c.c_int)
    pump = bind(lib, "RunCallbacks", None)
    guests = previous_guests(me)
    previous = None
    deadline = time.monotonic() + 300
    while fd.exists() and fd.samefile(LOG):
        pump()
        with LOG.open(errors="replace") as lines:
            party = current_party(lines, me)
        status = "No complete hosted party in the current log. Select Create Party; log writes can lag."
        if party:
            lobby, expected = party
            size = count(lobby)
            actual = {member(lobby, i) for i in range(size)}
            if owner(lobby) != me:
                status = "Steam lobby ownership unverified or another player leads."
            elif size != len(expected) or actual != expected:
                status = f"Roster mismatch: Steam {size}, game {len(expected)}."
            elif guests and not actual.issubset(guests | {me}):
                status = "Different party from the tournament trio. Warm-up only."
            else:
                status = f"Steam confirms you own the lobby. Matching Rocket League roster: {size} player(s)."
        status = presence(lib, guests) + "\n" + status
        if status != previous:
            print(status, flush=True)
            previous = status
        if not watch or time.monotonic() >= deadline:
            return
        time.sleep(1)


def create_private(mm, utils):
    call = mm("CreateLobby", ID, c.c_int, c.c_int)(0, 3)
    complete = utils("IsAPICallCompleted", c.c_bool, ID, c.POINTER(c.c_bool))
    read = utils(
        "GetAPICallResult",
        c.c_bool,
        ID,
        c.c_void_p,
        c.c_int,
        c.c_int,
        c.POINTER(c.c_bool),
    )
    failed = c.c_bool()
    deadline = time.monotonic() + 10
    while not complete(call, c.byref(failed)):
        if not call or time.monotonic() >= deadline:
            raise RuntimeError("Steam lobby creation timed out")
        time.sleep(0.05)
    data = LobbyCreated()
    if (
        failed.value
        or not read(call, c.byref(data), c.sizeof(data), 513, c.byref(failed))
        or failed.value
    ):
        raise RuntimeError("Unable to read LobbyCreated_t")
    if data.result != 1 or not data.lobby:
        raise RuntimeError(f"CreateLobby returned EResult {data.result}")
    return data.lobby


def probe(lib, observer):
    utils = interface(lib, "SteamUtils_v010")
    if utils("GetAppID", c.c_uint32)() != 480:
        raise RuntimeError("Expected Spacewar, refusing to proceed")
    me = interface(lib, "SteamUser_v023")("GetSteamID", ID)()
    mm = interface(lib, "SteamMatchmaking_v009")
    owner = mm("GetLobbyOwner", ID, ID)
    count = mm("GetNumLobbyMembers", c.c_int, ID)
    member = mm("GetLobbyMemberByIndex", ID, ID, c.c_int)
    if observer:
        lobby = int(sys.stdin.readline())
        size = count(lobby)
        if owner(lobby) != me or size != 1 or member(lobby, 0) != me:
            raise RuntimeError("Observer cannot verify owner and roster")
        print("Observer verified owner and roster without JoinLobby")
        print(presence(lib, previous_guests(me)))
        # Resolve the real entry point, but never send a Spacewar invite.
        mm("InviteUserToLobby", c.c_bool, ID, ID)
        print("InviteUserToLobby available; sends disabled")
        return

    lobby = create_private(mm, utils)
    try:
        if owner(lobby) != me or count(lobby) != 1 or member(lobby, 0) != me:
            raise RuntimeError("Unexpected initial lobby state")
        print("Creator verified private one-person lobby", flush=True)
        subprocess.run(
            [sys.executable, __file__, "--observer"],
            input=str(lobby),
            text=True,
            timeout=15,
            check=True,
        )
        if owner(lobby) != me or count(lobby) != 1:
            raise RuntimeError("Observer exit changed the creator lobby")
    finally:
        mm("LeaveLobby", None, ID)(lobby)
    pump = bind(lib, "RunCallbacks", None)
    deadline = time.monotonic() + 3
    while owner(lobby) == me and time.monotonic() < deadline:
        pump()
        time.sleep(0.05)
    print(f"After LeaveLobby: members={count(lobby)}, still owner={owner(lobby) == me}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--rocket-league",
        action="store_true",
        help="read the current Rocket League lobby only",
    )
    mode.add_argument("--observer", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--watch", action="store_true", help="watch Rocket League for five minutes"
    )
    args = parser.parse_args()
    if args.watch and not args.rocket_league:
        parser.error("--watch requires --rocket-league")
    fd = game_log_fd() if args.rocket_league else None
    os.environ["SteamAppId"] = "252950" if args.rocket_league else "480"
    lib = c.CDLL(os.environ.get("STEAM_API_SO", str(LIBRARY)))
    error = c.create_string_buffer(1024)
    if bind(lib, "InitFlat", c.c_int, c.c_char_p)(error):
        sys.exit(error.value.decode(errors="replace"))
    try:
        if args.rocket_league:
            rocket_league(lib, fd, args.watch)
        else:
            probe(lib, args.observer)
    finally:
        bind(lib, "Shutdown", None)()
