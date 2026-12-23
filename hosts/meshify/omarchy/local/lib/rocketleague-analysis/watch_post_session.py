"""Start a private Amp Desktop review after Rocket League exits on Meshify."""

import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HOME = Path.home()
STATE = (
    Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state"))
    / "rocketleague-analysis"
)
DEMOS = HOME / (
    ".local/share/Steam/steamapps/compatdata/252950/pfx/drive_c/users/"
    "steamuser/Documents/My Games/Rocket League/TAGame/Demos"
)
INSTALL = HOME / "src/rocketleague-analysis-post-session"
CHICAGO = ZoneInfo("America/Chicago")


def has_games(start: float) -> bool:
    for path in DEMOS.glob("*.replay"):
        info = path.stat()
        if info.st_mtime >= start and info.st_size:
            return True
    for path in (STATE / "stats-api/matches").glob("*/summary.json"):
        if path.stat().st_mtime < start:
            continue
        try:
            match = json.loads(path.read_text())
        except json.JSONDecodeError:
            print(f"Skipping malformed capture: {path}")
            continue
        if match.get("match_guid_source") == "game" and match.get(
            "winner_team_num"
        ) in (0, 1):
            return True
    return False


def review(start: float, end: float) -> None:
    first = datetime.fromtimestamp(start, CHICAGO)
    last = datetime.fromtimestamp(end, CHICAGO)
    runner = json.loads((HOME / ".config/amp-desktop/runner.json").read_text())[
        "runnerID"
    ]
    prompt = f"""Review my Rocket League session from {first.isoformat()} to {last.isoformat()} (Chicago).
Run `mise -C {INSTALL} run post-session -- --no-publish --no-backup-data` in the background on Meshify, without launching the game or touching windows, monitors, refresh rate or game mode. Keep everything private. No uploads, pushes or source changes.
Verify the new run.json under ~/.local/state/rocketleague-analysis/post-session/current and use its reports to link my HTML reviews, summarize our results by mode and give me one specific adjustment for next time. Separate these games from earlier ones on the same date. Flag missing replay coverage or a failed build instead of presenting stale reports."""
    subprocess.run(
        [
            HOME / ".amp/bin/amp",
            "--executor",
            f"runner:{runner}",
            "--runner-dir",
            INSTALL,
            "--visibility",
            "private",
            "--no-archive-after-execute",
            "--title",
            f"Rocket League review · {first:%b %d, %H:%M}",
            "-x",
            prompt,
        ],
        check=True,
        timeout=90,
    )


def watch() -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    marker = STATE / "playing"
    exited = None
    while True:
        # Linux truncates RocketLeague.exe to 15 characters in /proc/*/comm.
        status = subprocess.run(
            ["pgrep", "-u", str(os.getuid()), "--quiet", "-x", "RocketLeague[.]ex"]
        ).returncode
        if status not in (0, 1):
            raise RuntimeError(f"pgrep failed with status {status}")
        if status == 0:
            if not marker.exists():
                marker.touch()
            exited = None
        elif marker.exists():
            if exited is None:
                exited = time.monotonic()
            elif time.monotonic() - exited >= 5 * 60:
                start = marker.stat().st_mtime
                ready = has_games(start)
                # Never replay a dispatch after a timeout: Amp may have accepted it.
                marker.unlink()
                if ready:
                    try:
                        review(start, time.time())
                    except (
                        OSError,
                        subprocess.SubprocessError,
                        KeyError,
                        ValueError,
                    ) as error:
                        print(f"Amp dispatch failed: {error}")
                        subprocess.run(
                            [
                                "notify-send",
                                "Check Amp for your Rocket League review",
                                "Could not confirm thread creation. Check the service journal.",
                            ]
                        )
                else:
                    print("No new replays or completed captures; skipping review.")
        time.sleep(5)


if __name__ == "__main__":
    watch()
