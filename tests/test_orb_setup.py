"""Exercise Orb lifecycle scripts with an existing single-user Nix install."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class OrbSetupTests(unittest.TestCase):
    def test_gatus_pilot_is_opt_in_and_keeps_identity_out_of_snapshots(self):
        bash = shutil.which("bash")
        pilot = ROOT / ".agents/gatus-pilot"
        disabled = subprocess.run(
            [bash, str(pilot), "resume"],
            env={"PATH": "", "DOTFILES_ORB_GATUS": "0"},
            capture_output=True, text=True,
        )
        self.assertEqual(disabled.returncode, 0, disabled.stderr)
        self.assertEqual(disabled.stdout + disabled.stderr, "")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            tokens = root / "tokens"
            tokens.mkdir()
            for name in ("etc/apt/sources.list.d", "usr/share/keyrings", "usr/sbin"):
                (root / name).mkdir(parents=True)
            release = root / "etc/os-release"
            release.write_text("ID=debian\nVERSION_CODENAME=trixie\n")
            script = pilot.read_text()
            for prefix in ("/etc/", "/usr/share/", "/usr/sbin/", "/var/lib/"):
                script = script.replace(prefix, f"{root}{prefix}")
            local = root / "pilot"
            local.write_text(script)

            def tool(name, body):
                path = tools / name
                path.write_text(f"#!{bash}\nset -eu\n{body}\n")
                path.chmod(0o755)

            # Keep an installed host tailscale out of the cold-install fixture.
            for name in "cat chmod cp env install mktemp stat tee test".split():
                (tools / name).symlink_to(shutil.which(name))
            tool("sudo", 'export AS_ROOT=1; exec "$@"')
            tool("rm", f'''
if [[ -f "$FIXTURE/usr/sbin/policy-rc.d" && -z "${{AS_ROOT:-}}" && "$2" == "$TMPDIR/"* ]]; then
  exit 1
fi
exec {shutil.which('rm')} "$@"
''')
            tool("systemd-detect-virt", 'exit "${CONTAINER:-1}"')
            tool("systemctl", 'printf "%s\\n" "$*" > "$FIXTURE/unit"')
            tool("apt-get", 'exit "${INSTALL_STATUS:-0}"')
            tool("curl", "echo signed-repository-fixture")
            tool("amp", '''
[[ "$*" == "orb id-token --audience fixture-audience --subject-scope project" ]]
printf fixture-token
exit "${TOKEN_STATUS:-0}"
''')
            env = {
                **os.environ, "PATH": str(tools),
                "DOTFILES_ORB_GATUS": "1", "AMP_ORB": "1",
                "AMP_PROJECT_ID": "fixture-project", "AMP_THREAD_ID": "fixture-thread",
                "TAILSCALE_CLIENT_ID": "fixture-client", "TAILSCALE_AUDIENCE": "fixture-audience",
                "TMPDIR": str(tokens), "FIXTURE": str(root),
            }

            def run(phase, **overrides):
                return subprocess.run(
                    [bash, str(local), phase], env={**env, **overrides},
                    capture_output=True, text=True,
                )

            policy = root / "usr/sbin/policy-rc.d"
            policy.write_text("existing-policy\n")
            policy.chmod(0o751)
            failed = run("setup", INSTALL_STATUS="42")
            self.assertEqual(failed.returncode, 42, failed.stderr)
            self.assertEqual(policy.read_text(), "existing-policy\n")
            self.assertEqual(policy.stat().st_mode & 0o777, 0o751)
            self.assertEqual(list(tokens.iterdir()), [])
            installed = run("setup")
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertEqual(policy.read_text(), "existing-policy\n")
            self.assertEqual((root / "unit").read_text().strip(), "disable --now tailscaled.service")

            policy.unlink()
            failed = run("setup", INSTALL_STATUS="42")
            self.assertEqual(failed.returncode, 42, failed.stderr)
            self.assertFalse(policy.exists())
            tool("tailscale", "exit 0")
            for _ in range(2):
                warm = run("setup", INSTALL_STATUS="42")
                self.assertEqual(warm.returncode, 0, warm.stderr)
                self.assertFalse(policy.exists())

            state = root / "var/lib/tailscale/tailscaled.state"
            state.parent.mkdir(parents=True)
            state.write_text("existing-identity")
            refused = run("setup")
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("use a clean Orb snapshot", refused.stderr)
            self.assertEqual(state.read_text(), "existing-identity")

            tool("tailscale", '''
[[ "$1" == up ]]
for arg in "$@"; do
  if [[ "$arg" == --id-token=file:* ]]; then
    file=${arg#--id-token=file:}
    [[ "$(stat -c %a "$file")" == 600 && "$(cat "$file")" == fixture-token ]]
  fi
done
printf '%s\\n' "$@" > "$FIXTURE/enrollment"
''')
            for _ in range(2):
                resumed = run("resume")
                self.assertEqual(resumed.returncode, 0, resumed.stderr)
                self.assertNotIn("fixture-token", resumed.stdout + resumed.stderr)
                self.assertEqual(list(tokens.iterdir()), [])
            flags = (root / "enrollment").read_text().splitlines()
            for flag in (
                "--client-id=fixture-client?ephemeral=true&preauthorized=true",
                "--advertise-tags=tag:amp-orb-gatus",
                "--accept-routes=false", "--exit-node=", "--ssh=false", "--shields-up=true",
            ):
                self.assertIn(flag, flags)
            self.assertIn("TS_ASSUME_NETWORK_UP_FOR_TEST=true", (root / "etc/systemd/system/tailscaled.service.d/amp-orb.conf").read_text())
            failed = run("resume", TOKEN_STATUS="43")
            self.assertEqual(failed.returncode, 43, failed.stderr)
            self.assertEqual(list(tokens.iterdir()), [])
            missing = run("resume", TAILSCALE_CLIENT_ID="")
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("TAILSCALE_CLIENT_ID", missing.stderr)
            container = run("resume", CONTAINER="0")
            self.assertNotEqual(container.returncode, 0)
            self.assertIn("container-based", container.stderr)

    @unittest.skipIf(
        Path("/nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh").exists(),
        "system Nix profile takes precedence over store discovery",
    )
    def test_recovers_nix_from_store_when_profile_is_broken(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            home = root / "home"
            home.mkdir()
            (home / ".nix-profile").symlink_to(root / "missing-profile")
            store = root / "store"
            tools = root / "tools"
            tools.mkdir()
            for tool in ("readlink", "sort", "tail", "cut"):
                (tools / tool).symlink_to(shutil.which(tool))
            bash = shutil.which("bash")
            nix = store / "example-nix-2.35.3/bin/nix"
            nix.parent.mkdir(parents=True)
            nix.write_text(f'#!{bash}\necho "fixture Nix"\n')
            nix.chmod(0o755)
            env = {
                "HOME": str(home),
                "PATH": str(tools),
                "NIX_STORE_DIR": str(store),
            }
            command = (
                'source "$1" && test "$(command -v nix)" = "$nix_bin" '
                '&& nix --version'
            )
            result = subprocess.run(
                [bash, "-c", command, "bash", str(ROOT / ".agents/nix-env.sh")],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "fixture Nix")

            other = store / "another-nix-2.36/bin/nix"
            other.parent.mkdir(parents=True)
            other.write_text(f'#!{bash}\necho "newer fixture Nix"\n')
            other.chmod(0o755)
            result = subprocess.run(
                [bash, "-c", command, "bash", str(ROOT / ".agents/nix-env.sh")],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "newer fixture Nix")

    def test_single_user_setup_resume_and_login_are_repeatable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            home = root / "home"
            home.mkdir()
            repo = root / "repo"
            (repo / ".agents").mkdir(parents=True)
            for name in ("setup", "resume", "nix-env.sh", "orb-tools.nix", "mise-binary.nix"):
                shutil.copy2(ROOT / ".agents" / name, repo / ".agents" / name)
            nix_config = root / "nix"
            nix_config.mkdir()
            (nix_config / "nix.conf").touch()
            setup = repo / ".agents/setup"
            setup.write_text(setup.read_text().replace("/etc/nix/", f"{nix_config}/"))
            detector = repo / "packages/bend/memory-limit.sh"
            detector.parent.mkdir(parents=True)
            (root / "meminfo").write_text(f"MemTotal: {16 * 1024 ** 2} kB\n")
            (root / "membership").write_text("0::/\n")
            (root / "memory.max").write_text(f"{3 * 1024 ** 3}\n")
            detector.write_text(
                (ROOT / "packages/bend/memory-limit.sh").read_text()
                .replace("/proc/meminfo", str(root / "meminfo"))
                .replace("/proc/self/cgroup", str(root / "membership"))
                .replace("/sys/fs/cgroup", str(root))
            )
            tools = root / "tools"
            tools.mkdir()
            bash = shutil.which("bash")

            def script(path, body):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"#!{bash}\nset -eu\n{body}\n")
                path.chmod(0o755)

            # Keep privileged operations and downloads out of the test.
            script(
                tools / "sudo",
                """case "$*" in
  *'/swapfile'*)
    if [[ "${ORB_TEST_CONTAINER:-0}" == 1 ]]; then
      echo 'Container cannot provision host swap' >&2
      exit 255
    fi ;;
esac
case "$*" in
  *'/nix/bend-memory-max')
    if [[ "$1" == tee && -e "${@: -1}" ]]; then chmod u+w "${@: -1}"; fi
    exec "$@" ;;
  *'/nix/nix.conf') exec "$@" ;;
  'sysctl -w vm.overcommit_memory=1')
    echo 'sysctl: permission denied on key "vm.overcommit_memory"' >&2
    exit 1 ;;
  '/usr/sbin/swapon /swapfile') exit "${ORB_TEST_SWAP_STATUS:-0}" ;;
  systemctl*) exit 99 ;;
esac""",
            )
            # Model Linux kernel reads without touching the test host's settings.
            bash_env = root / "bash-env"
            script(
                bash_env,
                """function /usr/sbin/sysctl { echo 0; }
function /usr/sbin/swapon { :; }""",
            )
            # Model a multi-user host without reading its real Nix profile.
            host_profile = root / "host-profile/nix-daemon.sh"
            script(host_profile, "export ORB_TEST_HOST_PROFILE=loaded")
            nix_env = repo / ".agents/nix-env.sh"
            nix_env.write_text(
                nix_env.read_text().replace(
                    "/nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh",
                    str(host_profile),
                )
            )
            script(tools / "systemctl", "exit 1")
            script(
                tools / "systemd-detect-virt",
                'test "${ORB_TEST_CONTAINER:-0}" = 1',
            )
            script(tools / "curl", "echo 'Unexpected Nix install' >&2; exit 99")
            script(tools / "gh", "exit 1")
            profile = home / ".nix-profile"
            script(
                profile / "etc/profile.d/nix.sh",
                'export ORB_TEST_PROFILE=loaded\nexport PATH="$HOME/.nix-profile/bin:$PATH"',
            )
            script(
                profile / "bin/nix",
                """test "${ORB_TEST_PROFILE:-}" = loaded
test -z "${ORB_TEST_HOST_PROFILE:-}"
case "$*" in
  'config show eval-cores') exit 1 ;;
  'eval --raw --impure --file '*'orb-tools.nix paths --apply '*)
    echo '/nix/store/fixture-hey /nix/store/fixture-blood /nix/store/fixture-verify' ;;
  path-info*)
    [[ "$#" == 4 && "$2" == /nix/store/fixture-hey &&
       "$3" == /nix/store/fixture-blood && "$4" == /nix/store/fixture-verify ]]
    exit "${ORB_TEST_LOCAL_STATUS:-1}" ;;
  'copy --from https://nix-cache.edmundmiller.dev '*)
    [[ "$#" == 6 && "$4" == /nix/store/fixture-hey &&
       "$5" == /nix/store/fixture-blood && "$6" == /nix/store/fixture-verify ]]
    exit "${ORB_TEST_CACHE_STATUS:-0}" ;;
  'build '*'/orb-tools.nix --arg withHey '*' --out-link '*)
    if [[ -n "${ORB_TEST_BUILD_SIGNAL:-}" ]]; then
      kill -s "$ORB_TEST_BUILD_SIGNAL" "$PPID"
      exit 0
    fi
    if [[ "${ORB_TEST_BUILD_STATUS:-0}" != 0 ]]; then
      exit "$ORB_TEST_BUILD_STATUS"
    fi
    if [[ "$*" == *'--arg withHey true '* ]]; then
      printf '#!%s\\necho hey\\n' "$BASH" > "$HOME/agent-env/bin/hey"
      chmod +x "$HOME/agent-env/bin/hey"
    else
      rm -f "$HOME/agent-env/bin/hey"
    fi
    ln -sfn "$HOME/agent-env" "${@: -1}" ;;
  --version) echo 'fixture Nix' ;;
  *) exit 98 ;;
esac""",
            )
            for command in ("agent-run", "hey", "jj", "prek"):
                script(home / "agent-env/bin" / command, f"echo {command}")
            (home / "agent-env/bin/mise").symlink_to(shutil.which("mise"))
            config = "[env]\nORB_TRUST_PROBE = \"{{ 'trusted' }}\"\n"
            (repo / "mise.toml").write_text(config)
            unrelated = root / "unrelated"
            unrelated.mkdir()
            (unrelated / "mise.toml").write_text(config)
            env = {
                **os.environ,
                "HOME": str(home),
                # Select the fixture profile even after setup links ~/.local/bin/nix.
                "PATH": f"{profile / 'bin'}:{home / '.local/bin'}:{tools}:{os.environ['PATH']}",
                "AMP_ORB": "1",
                "DOTFILES_ORB_GATUS": "0",
                "XDG_STATE_HOME": str(home / ".local/state"),
                "MISE_DATA_DIR": str(root / "mise-data"),
                "MISE_STATE_DIR": str(root / "mise-state"),
                "MISE_CONFIG_DIR": str(root / "mise-config"),
                "MISE_CACHE_DIR": str(root / "mise-cache"),
                "MISE_PARANOID": "1",
                "BASH_ENV": str(bash_env),
            }
            env.pop("DOTFILES_AGENT_ENV_ACTIVE", None)
            env.pop("MISE_TRUSTED_CONFIG_PATHS", None)
            for name in ("ORB_TEST_PROFILE", "ORB_TEST_HOST_PROFILE", "ORB_TEST_SHELL"):
                env.pop(name, None)

            def assert_untrusted(cwd):
                result = subprocess.run(
                    [shutil.which("mise"), "env", "--json"],
                    cwd=cwd,
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("not trusted", result.stderr)

            def run(*args):
                result = subprocess.run(
                    args, cwd=repo, env=env, capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if args == (bash, ".agents/setup"):
                    self.assertIn("permission denied", result.stderr)
                    self.assertIn("Warning: cannot set vm.overcommit_memory=1", result.stderr)
                    if env["ORB_TEST_CONTAINER"] == "1":
                        self.assertIn("swap is host-managed", result.stderr)
                    else:
                        self.assertNotIn("skipping swap provisioning", result.stderr)
                return result.stdout

            run("git", "init", "--quiet")
            assert_untrusted(repo)
            assert_untrusted(unrelated)
            # Cache misses must still produce working core tools on containers
            # and VMs. Later runs can add cached Hey or remove its stale link.
            for container, cache_status, local_status in (
                ("1", "1", "1"), ("1", "0", "1"),
                ("0", "1", "1"), ("0", "0", "1"), ("0", "1", "0"),
            ):
                env["ORB_TEST_CONTAINER"] = container
                env["ORB_TEST_CACHE_STATUS"] = cache_status
                env["ORB_TEST_LOCAL_STATUS"] = local_status
                env["ORB_TEST_BUILD_STATUS"] = "0"
                has_hey = cache_status == "0" or local_status == "0"
                output = run(bash, ".agents/setup")
                self.assertRegex(output, r"Orb setup complete in \d+s\.")
                self.assertEqual("core tools only" in output, not has_hey)
                self.assertEqual((nix_config / "bend-memory-max").read_text(), f"{3 * 1024 ** 3}\n")
                self.assertEqual((nix_config / "bend-memory-max").stat().st_mode & 0o777, 0o444)
                self.assertEqual(
                    (nix_config / "nix.conf").read_text().count(
                        f"extra-sandbox-paths = {nix_config}/bend-memory-max\n"
                    ),
                    1,
                )
                self.assertEqual(
                    (nix_config / "nix.conf").read_text().count(
                        "extra-substituters = https://nix-cache.edmundmiller.dev\n"
                    ),
                    1,
                )
                # Model a shared snapshot dropping shell profiles, then prove
                # resume restores them without building or fetching anything.
                (home / ".bash_profile").unlink(missing_ok=True)
                env["ORB_TEST_BUILD_STATUS"] = "99"
                self.assertIn("agent commands are ready.", run(bash, ".agents/resume"))
                self.assertIn("agent commands are ready.", run(bash, ".agents/resume"))
                self.assertEqual(
                    json.loads(run(str(home / ".local/bin/mise"), "env", "--json"))[
                        "ORB_TRUST_PROBE"
                    ],
                    "trusted",
                )
                assert_untrusted(unrelated)
                self.assertEqual(
                    (home / ".local/bin/nix").resolve(), profile / "bin/nix"
                )
                for command in ("agent-run", "jj", "prek"):
                    self.assertEqual(
                        run(str(home / ".local/bin" / command)).strip(), command
                    )
                if has_hey:
                    self.assertEqual(run(str(home / ".local/bin/hey")).strip(), "hey")
                else:
                    self.assertFalse((home / ".local/bin/hey").is_symlink())
                self.assertEqual(
                    run(
                        bash,
                        "-c",
                        'source "$HOME/.bash_profile"; '
                        'test "$DOTFILES_AGENT_ENV_ACTIVE" = 1; '
                        'test "$(command -v jj)" = "$HOME/.local/state/dotfiles-orb-tools/bin/jj"; '
                        'nix --version',
                    ).strip(),
                    "fixture Nix",
                )
            self.assertEqual(
                (home / ".bash_profile")
                .read_text()
                .count("# dotfiles orb agent shell"),
                1,
            )

            failed_swap = subprocess.run(
                [bash, ".agents/setup"],
                cwd=repo,
                env={**env, "ORB_TEST_SWAP_STATUS": "42"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(failed_swap.returncode, 42, failed_swap.stderr)
            self.assertNotIn("Prepare public Orb commands", failed_swap.stdout)
            self.assertNotIn("Orb setup complete", failed_swap.stdout)
            self.assertRegex(
                failed_swap.stderr,
                r'Orb setup failed during "Provide swap for full Nix evaluation" '
                r'\(exit 42, step \d+s, total \d+s\)\.',
            )

            failed_build = subprocess.run(
                [bash, ".agents/setup"],
                cwd=repo,
                env={**env, "ORB_TEST_BUILD_STATUS": "37"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(failed_build.returncode, 37, failed_build.stderr)
            self.assertNotIn("Orb setup complete", failed_build.stdout)
            self.assertRegex(
                failed_build.stderr,
                r'Orb setup failed during "Prepare public Orb commands for the snapshot" '
                r'\(exit 37, step \d+s, total \d+s\)\.',
            )

            interrupted = subprocess.run(
                [bash, ".agents/setup"],
                cwd=repo,
                env={**env, "ORB_TEST_BUILD_SIGNAL": "TERM"},
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(interrupted.returncode, 143, interrupted.stderr)
            self.assertNotIn("Orb setup complete", interrupted.stdout)
            self.assertRegex(
                interrupted.stderr,
                r'Orb setup failed during "Prepare public Orb commands for the snapshot" '
                r'\(exit 143, step \d+s, total \d+s\)\.',
            )

            missing_tools = home / ".local/state/dotfiles-orb-tools"
            missing_tools.unlink()
            failed_resume = subprocess.run(
                [bash, ".agents/resume"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(failed_resume.returncode, 0)
            self.assertIn("rerun .agents/setup", failed_resume.stderr)
            self.assertNotIn("commands are ready", failed_resume.stdout)
            missing_tools.symlink_to(home / "agent-env")

            host_profile.unlink()
            store_nix = root / "store/example-nix-2.35.3/bin/nix"
            store_nix.parent.mkdir(parents=True)
            shutil.copy2(profile / "bin/nix", store_nix)
            shutil.rmtree(profile)
            profile.symlink_to(root / "missing-profile")
            (home / ".local/bin/nix").unlink()
            for tool in (
                "git", "readlink", "sort", "tail", "cut", "mkdir", "ln",
                "dirname", "cat", "grep",
            ):
                (tools / tool).symlink_to(shutil.which(tool))
            env.update(
                PATH=str(tools),
                NIX_STORE_DIR=str(root / "store"),
                ORB_TEST_PROFILE="loaded",
            )
            for _ in range(2):
                self.assertIn("agent commands are ready.", run(bash, ".agents/resume"))
                self.assertEqual((home / ".local/bin/nix").resolve(), store_nix)


if __name__ == "__main__":
    unittest.main()
