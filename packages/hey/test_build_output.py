"""Exercise build presentation through native hey effects and disposable Nix tools."""

import errno
import fcntl
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import struct
import sys
import termios
import tempfile
import threading
import unittest

SOURCE = Path(__file__).resolve().parent


class NativeBuildOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = tempfile.TemporaryDirectory(prefix="hey build output ")
        cls.addClassCleanup(cls.build.cleanup)
        cls.source = Path(cls.build.name)
        for path in SOURCE.iterdir():
            if path.suffix in (".bend", ".c", ".h"):
                shutil.copy2(path, cls.source)
        cls.monitor = cls.source / "rom"
        cls.monitor.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "if os.environ.get('HEY_TEST_REAL_ROM'):\n"
            "    os.execv(os.environ['HEY_TEST_REAL_ROM'], ['rom', *sys.argv[1:]])\n"
            "assert sys.argv[1:5] == ['--platform', 'nix', 'build', '--']\n"
            "sys.stderr.write('ROM selected\\n')\n"
            "os.execvp('nix', ['nix', 'build', '--log-format', 'internal-json', *sys.argv[5:]])\n"
        )
        cls.monitor.chmod(0o755)
        if drivers := os.environ.get("HEY_TEST_DRIVERS"):
            cls.binary = Path(drivers) / "build-output"
            return
        shutil.copy2(SOURCE / "build", cls.source)
        (cls.source / "build-output-driver.bend").write_text(
            'import Base\n'
            'import ./build-output.bend as BuildOutput\n'
            'import ./os.bend as OS\n'
            'def main() -> IO(Unit):\n'
            '  do IO<Unit>:\n'
            '    result : OS.ProcessResult <- BuildOutput.run_build_output(["--json", "--no-link", "literal argument"], "child-only-config")\n'
            '    out : String <- OS.output_value(result)\n'
            '    IO.print(out)\n'
            '    IO.exit(0)\n'
        )
        cls.binary = cls.source / "build-output-driver"
        subprocess.run(
            ["bash", str(cls.source / "build"), str(cls.binary), "/unused/mise", "build-output-driver.bend"],
            env=os.environ | {"HEY_BUILD_ROM": str(cls.monitor)}, check=True,
        )

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="hey build output fixture ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = {key: value for key, value in os.environ.items() if key not in (
            "AGENT", "PI_CODING_AGENT", "CLAUDECODE", "HEY_BUILD_OUTPUT", "HEY_TEST_REAL_ROM",
        )} | {
            "PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
            "NIX_CONFIG": "parent-config", "XDG_CONFIG_HOME": str(self.root),
            "XDG_STATE_HOME": str(self.root), "HEY_PROGRAM_STATUS": "0",
        }
        self.expected = '[{"drvPath":"/nix/store/example.drv","outputs":{"out":"/nix/store/example"}}]'
        self.nix = self.root / "nix"
        self.nix.write_text(
            f"#!{sys.executable}\n"
            "import os, sys\n"
            "assert os.environ['NIX_CONFIG'] == 'child-only-config'\n"
            "args = sys.argv[1:]\n"
            "assert args[0] == 'build'\n"
            "assert args[-3:] == ['--json', '--no-link', 'literal argument']\n"
            "assert '--log-format' in args\n"
            "raw = args[args.index('--log-format') + 1] == 'raw'\n"
            "sys.stderr.write('build diagnostic\\n' if raw else '@nix {\"action\":\"msg\",\"level\":0,\"msg\":\"build diagnostic\"}\\n')\n"
            "sys.stderr.flush()\n"
            "if os.environ.get('HEY_TEST_WAIT_INPUT'): sys.stdin.readline()\n"
            f"print({self.expected!r})\n"
            "raise SystemExit(int(os.environ.get('HEY_TEST_BUILD_EXIT', '0')))\n"
        )
        self.nix.chmod(0o755)
        if os.environ.get("HEY_TEST_DRIVERS"):
            (self.root / "hey-fixture-rom").symlink_to(self.monitor)

    def run_build(self):
        return subprocess.run([self.binary], env=self.env, capture_output=True, text=True, timeout=15)

    def run_terminal_build(self):
        controller, terminal = pty.openpty()
        fcntl.ioctl(terminal, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))

        def attach_terminal():
            os.setsid()
            fcntl.ioctl(2, termios.TIOCSCTTY, 0)

        written = bytearray()
        errors = []

        def drain_terminal():
            try:
                while chunk := os.read(controller, 65536):
                    written.extend(chunk)
            except OSError as error:
                if error.errno != errno.EIO:
                    errors.append(error)

        # Drain while the child runs: a session leader can block on tty teardown.
        reader = threading.Thread(target=drain_terminal, daemon=True)
        reader.start()
        try:
            with subprocess.Popen([self.binary], env=self.env, stdout=subprocess.PIPE,
                                  stderr=terminal, preexec_fn=attach_terminal) as child:
                os.close(terminal)
                terminal = -1
                try:
                    out, _ = child.communicate(timeout=15)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.communicate()
                    raise
                result = subprocess.CompletedProcess(child.args, child.returncode, out)
            reader.join(timeout=5)
            self.assertFalse(reader.is_alive(), "terminal reader did not finish")
            self.assertEqual(errors, [])
            return result, bytes(written)
        finally:
            os.close(controller)
            if terminal >= 0:
                os.close(terminal)

    def test_redirected_build_preserves_json_and_uses_plain_logs(self):
        result = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.expected + "\n")
        self.assertEqual(result.stderr, "build diagnostic\n")

    def test_interactive_build_selects_rom_but_never_for_agents(self):
        result, written = self.run_terminal_build()
        self.assertEqual(result.returncode, 0, written)
        self.assertIn(b"ROM selected", written)
        self.assertEqual(result.stdout, (self.expected + "\n").encode())
        for name, value in (("AGENT", "1"), ("PI_CODING_AGENT", "true"), ("CLAUDECODE", "1")):
            with self.subTest(agent=name):
                self.env[name] = value
                result, written = self.run_terminal_build()
                self.env.pop(name)
                self.assertEqual(result.returncode, 0, written)
                self.assertEqual(written, b"build diagnostic\r\n")

    def test_explicit_plain_overrides_terminal_and_invalid_mode_never_builds(self):
        self.env["HEY_BUILD_OUTPUT"] = "plain"
        result, written = self.run_terminal_build()
        self.assertEqual(result.returncode, 0, written)
        self.assertEqual(written, b"build diagnostic\r\n")
        self.env["HEY_BUILD_OUTPUT"] = "typo"
        result = self.run_build()
        self.assertEqual(result.returncode, 2)
        self.assertIn("HEY_BUILD_OUTPUT must be", result.stderr)
        self.assertNotIn("build diagnostic", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_build_failure_remains_failure_even_with_valid_json(self):
        for mode in ("plain", "rom"):
            with self.subTest(mode=mode):
                self.env |= {"HEY_BUILD_OUTPUT": mode, "HEY_TEST_BUILD_EXIT": "37"}
                result = self.run_build()
                self.assertEqual(result.returncode, 37, result.stderr)
                self.assertIn("build diagnostic", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_diagnostics_arrive_before_build_finishes(self):
        self.env["HEY_TEST_WAIT_INPUT"] = "1"
        with subprocess.Popen([self.binary], env=self.env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            try:
                self.assertTrue(select.select([child.stderr], [], [], 5)[0], "build logs were buffered")
                self.assertEqual(child.stderr.readline(), b"build diagnostic\n")
                self.assertIsNone(child.poll())
                out, err = child.communicate(b"continue\n", timeout=5)
                self.assertEqual(child.returncode, 0, err)
                self.assertEqual(out, (self.expected + "\n").encode())
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate()

    def test_packaged_rom_preserves_json_and_failure_status(self):
        rom = os.environ.get("HEY_TEST_ROM")
        if not rom:
            self.skipTest("set HEY_TEST_ROM to exercise the packaged ROM executable")
        self.env |= {"HEY_BUILD_OUTPUT": "rom", "HEY_TEST_REAL_ROM": rom}
        for status in ("0", "37"):
            with self.subTest(status=status):
                self.env["HEY_TEST_BUILD_EXIT"] = status
                result = self.run_build()
                self.assertEqual(result.returncode, int(status), result.stderr)
                self.assertIn("build diagnostic", result.stderr)
                self.assertEqual(result.stdout, self.expected + "\n" if status == "0" else "")
                self.assertNotIn("\x1b[", result.stderr)
        self.env["HEY_TEST_BUILD_EXIT"] = "0"
        result, written = self.run_terminal_build()
        self.assertEqual(result.returncode, 0, written)
        self.assertEqual(result.stdout, (self.expected + "\n").encode())
        self.assertIn(b"build diagnostic", written)
        self.assertNotIn(b"@nix", written)


if __name__ == "__main__":
    unittest.main()
