import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
AUTOSTART = (
    REPO_ROOT
    / "hosts"
    / "meshify"
    / "omarchy"
    / "local"
    / "bin"
    / "rocket-league-autostart"
)


class RocketLeagueAutostartTest(unittest.TestCase):
    def test_retries_when_steam_drops_the_first_launch_request(self) -> None:
        self._check_launch_attempts(steam_running=True, expected_attempts=2)

    def test_does_not_reopen_steam_after_it_exits(self) -> None:
        self._check_launch_attempts(steam_running=False, expected_attempts=1)

    def test_automatic_launch_only_during_the_central_evening_window(self) -> None:
        for time, expected in [
            ("0859", 0),
            ("1659", 0),
            ("1700", 2),
            ("2159", 2),
            ("2200", 0),
        ]:
            with self.subTest(time=time):
                self._check_launch_attempts(
                    steam_running=True,
                    expected_attempts=expected,
                    automatic=True,
                    time=time,
                )

    def _check_launch_attempts(
        self,
        *,
        steam_running: bool,
        expected_attempts: int,
        automatic: bool = False,
        time: str = "1200",
    ) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            bin_dir = root / "bin"
            attempts = root / "attempts"
            bin_dir.mkdir()
            attempts.write_text("0\n")

            self._write_command(
                bin_dir / "date",
                "[[ $TZ == America/Chicago && $1 == +%H%M ]] || exit 2\n"
                f'printf "%s\\n" "{time}"\n',
            )
            self._write_command(
                bin_dir / "pgrep",
                f"if [[ $1 == -x ]]; then exit {0 if steam_running else 1}; fi\n"
                f'[[ $(<"{attempts}") -ge 2 ]]\n',
            )
            self._write_command(
                bin_dir / "uwsm-app",
                f'count=$(<"{attempts}")\nprintf "%s\\n" "$((count + 1))" >"{attempts}"\n',
            )
            self._write_command(bin_dir / "sleep", ":\n")

            env = os.environ.copy()
            env["PATH"] = f"{bin_dir}:{env['PATH']}"
            env["ROCKET_LEAGUE_MAX_ATTEMPTS"] = "3"
            env["ROCKET_LEAGUE_RETRY_SECONDS"] = "0"
            result = subprocess.run(
                [AUTOSTART, *(["--auto"] if automatic else [])],
                check=False,
                capture_output=True,
                text=True,
                env=env,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(attempts.read_text(), f"{expected_attempts}\n")

    def _write_command(self, path: Path, body: str) -> None:
        path.write_text("#!/usr/bin/env bash\n" + body)
        path.chmod(0o755)


if __name__ == "__main__":
    unittest.main()
