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

    def test_sign_in_reports_failed_start_and_clears_setup_without_sudo(self):
        self.sandbox("""
            systemctl() { [[ $3 == meshify-gaming.path ]]; }
            sudo() { touch /tmp/unexpected-sudo; return 1; }
            sleep() {
                test -e /run/meshify-deck/setup
                mv /run/meshify-deck/start /tmp/requested
            }
            journalctl() { echo "attempt: $*"; }
            export -f systemctl sudo sleep journalctl
            if ./sign-in >/tmp/output 2>&1; then exit 1; fi
            test -e /tmp/requested
            test ! -e /run/meshify-deck/setup
            test ! -e /tmp/unexpected-sudo
            grep -q 'attempt: .*meshify-gaming.service --since' /tmp/output
        """)

    def test_setup_checks_lan_dns_before_releasing_entrypoint(self):
        self.sandbox("""
            touch /run/meshify-deck/setup
            arping() { :; }
            nsenter() { cat >/tmp/firewall; }
            docker() {
                case $1 in
                    run) [[ " $* " == *' --dns 192.168.1.254 '* ]] || return 1; echo example;;
                    inspect) echo 123;;
                    exec) echo "$*" >> /tmp/exec; return 1;;
                    stop) touch /tmp/stopped;;
                esac
            }
            export -f docker nsenter arping
            if ./session 2>/tmp/error; then exit 1; fi
            grep -q 'failed to resolve' /tmp/error
            grep -q 'getent ahostsv4 download.nvidia.com' /tmp/exec
            if grep -q firewall-ready /tmp/exec; then exit 1; fi
            test -e /tmp/stopped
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
                    top)
                        shift 2
                        # Docker filters the host ps output by PID before returning rows.
                        ps "$@" | head -1 | grep -qw PID || return 1
                        if [[ -f /tmp/playing ]]; then echo '123 PathOfExileSteam.exe'; fi;;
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
