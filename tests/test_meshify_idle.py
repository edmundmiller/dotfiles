import json
import runpy
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

CHECK = (
    Path(__file__).resolve().parents[1]
    / "hosts/meshify/omarchy/local/bin/meshify-idle-check"
)


class MeshifyIdleTest(unittest.TestCase):
    def test_recent_amp_turn_survives_noisy_log(self):
        busy = runpy.run_path(str(CHECK))["runner_busy"]
        with (
            tempfile.TemporaryDirectory() as home,
            patch.object(Path, "home", return_value=Path(home)),
            patch.dict(busy.__globals__, output=lambda *_: ""),
        ):
            log = Path(home) / ".cache/amp/logs/no-tui.log"
            log.parent.mkdir(parents=True)
            for age in (60, 301):
                timestamp = datetime.now(timezone.utc) - timedelta(seconds=age)
                state = {"@timestamp": timestamp.isoformat(), "type": "agent_state"}
                log.write_text(
                    json.dumps(state, separators=(",", ":"))
                    + "\n"
                    + '{"type":"noise"}\n' * 20000
                )
                self.assertEqual(busy(), age < 300)

    def test_only_a_quiet_locked_desktop_can_suspend(self):
        blocker = runpy.run_path(str(CHECK))["blocker"]
        quiet = {
            "idle": '{"enabled":true,"stayAwake":false,"appInhibitors":[]}',
            "lock": '{"secure":true,"displayBlankingSuppressed":false}',
            "systemd-inhibit": '[{"mode":"delay","what":"sleep"}]',
            "-eww": "amp              /amp-desktop-runner.service",
            "-e": "user steam\nother conmon",
            "hyprctl": '[{"class":"steam"}]',
            "ss": "",
            "source-outputs": "[]",
            "sink-inputs": "[]",
            "nvidia-smi": "12, 0, 0",
        }

        def output(command, *args):
            if command in ("ps", "omarchy-shell"):
                return probes[args[0]]
            if command == "pactl":
                return probes[args[-1]]
            return probes[command]

        cases = [
            {},
            {"-e": quiet["-e"] + "\namp-orbs conmon"},
            {"-eww": "bash             /amp-desktop-runner.service"},
            {"-e": "user steam\nuser rsync"},
            {"hyprctl": '[{"class":"steam_app_252950"}]'},
            {"ss": "established Remote Play connection"},
            {"source-outputs": '[{"corked":false}]'},
            {"nvidia-smi": "8, 1, 0"},
            {"systemd-inhibit": '[{"mode":"block","what":"idle:sleep"}]'},
            {"lock": '{"secure":false}'},
            {"idle": '{"enabled":true,"stayAwake":true}'},
            {"player": "Playing"},
        ]
        with (
            tempfile.TemporaryDirectory() as home,
            patch.object(Path, "home", return_value=Path(home)),
            patch.dict(blocker.__globals__, output=output, workload=lambda: ({}, 0, 0)),
            patch("time.sleep"),
            patch("subprocess.run") as player,
        ):
            for change in cases:
                with self.subTest(change=change):
                    probes = quiet | change
                    player.return_value = subprocess.CompletedProcess(
                        [], 0, probes.get("player", "Paused")
                    )
                    self.assertEqual(bool(blocker()), bool(change))
            probes = quiet | {"-e": "amp-orbs systemd\namp-orbs amp\nuser steam"}
            player.return_value = subprocess.CompletedProcess([], 0, "Paused")
            self.assertIsNone(blocker())
