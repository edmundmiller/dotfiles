import os
import shutil
import subprocess
import unittest
from pathlib import Path

GAMING = Path(__file__).resolve().parents[1] / "hosts/meshify/gaming"


@unittest.skipUnless(shutil.which("bwrap"), "requires private /run and /dev")
class GamingTests(unittest.TestCase):
    def sandbox(self, script):
        subprocess.run(
            [
                "bwrap",
                "--ro-bind",
                "/",
                "/",
                "--tmpfs",
                "/run",
                "--tmpfs",
                "/tmp",
                "--dev",
                "/dev",
                "--proc",
                "/proc",
                "--tmpfs",
                "/usr/local/lib",
                "--ro-bind",
                str(GAMING),
                "/usr/local/lib/meshify-gaming",
                "bash",
                "-e",
            ],
            cwd=GAMING,
            input="mkdir /run/meshify-gaming /run/meshify-deck\n" + script,
            text=True,
            check=True,
            timeout=10,
            env={"PATH": os.environ["PATH"]},
        )

    def test_only_start_requests_a_session(self):
        self.sandbox("""
            systemctl() { return 3; }
            export -f systemctl
            for cmd in stop 'start now' ''; do
                if SSH_ORIGINAL_COMMAND="$cmd" ./request; then exit 1; else test $? -eq 2; fi
            done
            test ! -e /run/meshify-deck/start
            touch /run/meshify-gaming/ready
            SSH_ORIGINAL_COMMAND=start ./request
            test -e /run/meshify-deck/start
        """)

    def test_game_resets_idle_timeout_and_firewall_precedes_start(self):
        self.sandbox("""
            arping() { :; }
            nsenter() {
                case $4 in nft) cat >/tmp/firewall;; ss) echo LISTEN;; *) return 1;; esac
            }
            docker() {
                echo "$1 ${*: -1}" >>/tmp/log
                case $1 in
                    run) echo example;;
                    inspect) if [[ $3 == *Pid* ]]; then echo 123; else echo true; fi;;
                    top) if [[ -f /tmp/playing ]]; then echo PathOfExileSteam.exe; fi;;
                    exec) test -s /tmp/firewall;;
                    stop) test "$4" = example;;
                esac
            }
            sleep() {
                case ${tick:-0} in
                    0) touch /tmp/playing; SECONDS=910;;
                    1) rm /tmp/playing; SECONDS=1800;;
                    2) SECONDS=1820;;
                    3) test "$1" = 15;;
                    *) exit 5;;
                esac
                tick=$(( ${tick:-0} + 1 ))
            }
            export -f docker nsenter arping sleep
            ./session
            test -e /run/meshify-gaming/ready
            test ! -d /dev/meshify-gaming
            grep -q 'stop example' /tmp/log
            grep -q 'exec -shutdown' /tmp/log
            test "$(grep -c '^top ' /tmp/log)" = 4
        """)
