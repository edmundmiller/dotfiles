import contextlib
import io
import json
import runpy
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "hosts/meshify/omarchy/local/bin/rocket-league-memory-sample"
)
MAIN = runpy.run_path(str(SCRIPT))["main"]


class RocketLeagueMemoryTest(unittest.TestCase):
    def test_records_session_growth_without_retaining_private_game_log_fields(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            proc = home / "proc"
            proc.mkdir()
            groups = home / "cgroups"

            def sample():
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    MAIN(proc=proc, cgroups=groups, home=home)
                return output.getvalue()

            self.assertEqual(sample(), "")
            (proc / "meminfo").write_text(
                "MemAvailable: 16777216 kB\nSwapTotal: 8192 kB\nSwapFree: 3072 kB\n"
            )
            boot_id = proc / "sys/kernel/random/boot_id"
            boot_id.parent.mkdir(parents=True)
            boot_id.write_text("test-boot\n")
            for pid, name, rss, pss, anonymous, swap in (
                (123, "RocketLeague.ex", 6144, 4096, 3072, 512),
                (456, "BakkesMod.exe", 500, 321, 256, 7),
                (789, "EpicGamesLaunch", 8192, 7000, 6000, 0),
            ):
                process = proc / str(pid)
                process.mkdir()
                (process / "comm").write_text(name + "\n")
                (process / "status").write_text(f"VmRSS: {rss} kB\n")
                (process / "smaps_rollup").write_text(
                    f"Pss: {pss} kB\nPss_Anon: {anonymous} kB\nSwap: {swap} kB\n"
                )
            game = proc / "123"
            (game / "stat").write_text(
                "123 (Rocket League) S " + " ".join(["0"] * 18 + ["99"] + ["0"] * 10)
            )
            (game / "cgroup").write_text("0::/game.scope\n")
            group = groups / "game.scope"
            group.mkdir(parents=True)
            for name, value in {
                "memory.current": "12345678",
                "memory.stat": "anon 10000000\nfile 2345678\n",
                "memory.swap.current": "4321",
            }.items():
                (group / name).write_text(value)
            game_home = (
                home
                / ".local/share/Steam/steamapps/compatdata/252950/pfx/drive_c/users/steamuser"
            )
            config = game_home / "AppData/Roaming/bakkesmod/bakkesmod/cfg/plugins.cfg"
            config.parent.mkdir(parents=True)
            config.write_text("plugin load rconplugin\nplugin load carl\n")
            log = game_home / "Documents/My Games/Rocket League/TAGame/Logs/Launch.log"
            log.parent.mkdir(parents=True)
            for encoding in ("utf-8", "utf-16"):
                with self.subTest(encoding=encoding):
                    log.write_text(
                        "[001.0] Log: LoadMap: MENU_Main_p\n"
                        "[002.0] Log: LoadMap: 203.0.113.9:7777/NeoTokyo_P"
                        "?Name=PRIVATE-NAME?Auth=PRIVATE-TOKEN\n",
                        encoding=encoding,
                    )
                    output = sample()
                    record = json.loads(output)
                    self.assertEqual(record["last_seen_map"], "NeoTokyo_P")
                    self.assertNotIn("PRIVATE", output)
                    self.assertNotIn("203.0.113", output)
            self.assertEqual(record["session"], "test-boot:123:99")
            self.assertEqual(
                record["game"],
                {"pid": 123, "pss_kib": 4096, "anonymous_kib": 3072, "swap_kib": 512},
            )
            self.assertEqual(record["bakkesmod_injectors"][0]["pss_kib"], 321)
            self.assertEqual(record["configured_plugins"], ["rconplugin", "carl"])
            self.assertEqual(record["group"]["anonymous_bytes"], 10000000)
            self.assertEqual(record["group"]["file_bytes"], 2345678)
            self.assertEqual(record["system"]["swap_used_kib"], 5120)
            self.assertEqual(record["other_top_rss"][0]["name"], "EpicGamesLaunch")
            (game / "smaps_rollup").write_text(
                "Pss: 5120 kB\nPss_Anon: 4096 kB\nSwap: 1024 kB\n"
            )
            later = json.loads(sample())
            self.assertEqual(later["game"]["anonymous_kib"], 4096)
            self.assertEqual(later["game"]["swap_kib"], 1024)
            (game / "stat").write_text(
                "123 (Rocket League) S " + " ".join(["0"] * 18 + ["199"] + ["0"] * 10)
            )
            self.assertNotEqual(json.loads(sample())["session"], record["session"])
            (game / "smaps_rollup").unlink()
            self.assertEqual(sample(), "")


if __name__ == "__main__":
    unittest.main()
