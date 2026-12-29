import unittest

from scripts.steam_lobby_probe import current_party

SOLO = [
    "DevOnline: SteamLobbyCreated: Result: '1' k_EResultOK (success), LobbyId: 42\n",
    "Party: OnPartyCreated bWasSuccessful=(True) InPartyId:'PsyNet-A'\n",
    "Party: HandleJoinLobby bWasSuccessful=(True) LobbyUID:'PsyNet-A'\n",
    "Party: HandleLobbyMemberStatusUpdate LobbyUID=PsyNet-A Members=1 MemberIndex=0 MemberID=Steam|101|0\n",
    "DevOnline: SteamLobbyEnterResponse: LobbyUID: 42, EnterResult: 1, UserPermissions: 0, bInviteOnly: 1\n",
]


class CurrentPartyTest(unittest.TestCase):
    def test_waits_for_matching_steam_entry(self):
        self.assertEqual(current_party(SOLO, 101), (42, {101}))
        self.assertIsNone(current_party(SOLO, 102))
        for end in [SOLO[-1].replace("42", "43"), SOLO[-1].rstrip(), ""]:
            self.assertIsNone(current_party(SOLO[:-1] + [end], 101))

    def test_requires_complete_distinct_roster(self):
        second = "Party: HandleLobbyMemberStatusUpdate LobbyUID=PsyNet-A Members=2 MemberIndex=1 MemberID=Steam|202|0\n"
        self.assertEqual(current_party(SOLO + [second], 101), (42, {101, 202}))
        for wrong in [
            second.replace("202", "101"),
            second.replace("Members=2", "Members=3"),
            second.replace("PsyNet-A", "PsyNet-B"),
        ]:
            self.assertIsNone(current_party(SOLO + [wrong], 101))

    def test_stale_lobby_is_not_live(self):
        for event in [
            "Party: Party Time out occurred",
            "Log: Log file closed",
            "Party: IsInParty=False",
            "DevOnline: SteamLobbyCreated: failed",
            "Party: HandleLobbyMemberStatusUpdate LobbyUID=PsyNet-A Members=1 MemberIndex=-1 MemberID= Status=Left",
        ]:
            self.assertIsNone(current_party(SOLO + [event + "\n"], 101))
