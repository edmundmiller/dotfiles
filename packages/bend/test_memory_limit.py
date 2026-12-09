"""Exercise the packaged compiler's low-memory environment policy."""

import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(os.environ.get("BEND_MEMORY_LIMIT_SCRIPT", Path(__file__).with_name("memory-limit.sh")))


class MemoryLimitTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("flock"), "compiler locking requires flock")
    def test_small_builders_wait_for_the_shared_compiler_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "membership").write_text("0::/\n")
            (root / "memory.max").write_text("max\n")
            compiler = root / "compiler"
            compiler.write_text(f"#!{shutil.which('bash')}\nprintf compiled")
            compiler.chmod(0o555)
            script = SOURCE.read_text().replace("/proc/meminfo", str(root / "meminfo"))
            script = script.replace("/proc/self/cgroup", str(root / "membership"))
            script = script.replace("/sys/fs/cgroup", str(root / "hidden-cgroups"))
            script = script.replace("/etc/nix/bend-memory-max", str(root / "budget"))
            cases = (
                (4, ["fixture.bend", "-o", "out.c"], True, ""),
                (8, ["fixture.bend", "-o", "out.c"], False, ""),
                (4, ["fixture.bend", "--", "-o"], False, ""),
                (16, ["fixture.bend", "-o", "out.c"], True, ""),
                # macOS: large hosts still queue output builds across agent sessions.
                (32, ["fixture.bend", "-o", "out.c"], True, "1"),
                (32, ["fixture.bend", "--", "-o"], False, "1"),
            )
            for gib, arguments, queued, serialize in cases:
                with self.subTest(gib=gib, arguments=arguments, serialize=serialize), compiler.open("rb") as lock:
                    (root / "budget").unlink(missing_ok=True)
                    (root / "meminfo").write_text(f"MemTotal: {gib * 1024 ** 2} kB\n")
                    if gib == 16:
                        (root / "budget").write_text(f"{3 * 1024 ** 3}\n")
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    process = subprocess.Popen(
                        ["bash", "-eu", "-c", script + "\nprintf unlocked", "bend", *arguments],
                        env=os.environ | {
                            "BUN_JSC_forceRAMSize": "",
                            "bend_compiler": str(compiler),
                            "bend_flock": shutil.which("flock"),
                            "bend_serialize": serialize,
                        },
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                    )
                    try:
                        if queued:
                            with self.assertRaises(subprocess.TimeoutExpired):
                                process.communicate(timeout=0.2)
                        else:
                            stdout, stderr = process.communicate(timeout=10)
                            self.assertEqual((process.returncode, stdout), (0, "unlocked"), stderr)
                        fcntl.flock(lock, fcntl.LOCK_UN)
                        stdout, stderr = process.communicate(timeout=10)
                        expected = "compiled" if queued else "unlocked"
                        self.assertEqual((process.returncode, stdout), (0, expected), stderr)
                    finally:
                        if process.poll() is None:
                            process.kill()
                        process.communicate()

    def test_effective_memory_and_explicit_overrides(self):
        gib = 1024 ** 3
        cases = (
            ("small host", 4 * gib, "max", "max", "", "1073741824"),
            ("large host", 8 * gib, "max", "max", "", ""),
            ("ancestor limit", 16 * gib, "max", str(3 * gib), "", "1073741824"),
            ("child limit", 16 * gib, str(3 * gib), "max", "", "1073741824"),
            ("large cgroup", 16 * gib, str(8 * gib), "max", "", ""),
            ("explicit override", 4 * gib, "max", "max", "2147483648", "2147483648"),
        )
        # Without /proc (macOS), the script must not fail or hint the GC.
        result = subprocess.run(
            ["bash", "-eu", "-c",
             SOURCE.read_text().replace("/proc/", "/nonexistent-proc/") + '\nprintf "%s" "${BUN_JSC_forceRAMSize:-}"'],
            env=os.environ | {"BUN_JSC_forceRAMSize": "", "bend_serialize": "1"},
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(result.stdout, "", result.stderr)
        for name, physical, child, parent, override, expected in cases:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "group/child").mkdir(parents=True)
                (root / "meminfo").write_text(f"MemTotal: {physical // 1024} kB\n")
                (root / "membership").write_text("0::/group/child\n")
                (root / "group/child/memory.max").write_text(child + "\n")
                (root / "group/memory.max").write_text(parent + "\n")
                (root / "memory.max").write_text("max\n")
                script = SOURCE.read_text().replace("/proc/meminfo", str(root / "meminfo"))
                script = script.replace("/proc/self/cgroup", str(root / "membership"))
                script = script.replace("/sys/fs/cgroup", str(root))
                result = subprocess.run(
                    ["bash", "-eu", "-c", script + '\nprintf "%s" "${BUN_JSC_forceRAMSize:-}"'],
                    env=os.environ | {"BUN_JSC_forceRAMSize": override},
                    capture_output=True, text=True, check=True,
                )
                self.assertEqual(result.stdout, expected, result.stderr)

    def test_sandbox_budget_without_cgroupfs(self):
        cases = (
            (str(3 * 1024 ** 3), "", "1073741824"),
            (str(8 * 1024 ** 3), "", ""),
            ("0", "", ""),
            ("invalid", "", ""),
            (str(3 * 1024 ** 3), "2147483648", "2147483648"),
        )
        for budget, override, expected in cases:
            with self.subTest(budget=budget, override=override), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "meminfo").write_text(f"MemTotal: {16 * 1024 ** 2} kB\n")
                (root / "membership").write_text("0::/group/child\n")
                (root / "budget").write_text(budget + "\n")
                script = SOURCE.read_text().replace("/proc/meminfo", str(root / "meminfo"))
                script = script.replace("/proc/self/cgroup", str(root / "membership"))
                script = script.replace("/sys/fs/cgroup", str(root / "hidden-cgroups"))
                script = script.replace("/etc/nix/bend-memory-max", str(root / "budget"))
                result = subprocess.run(
                    ["bash", "-eu", "-c", script + '\nprintf "%s" "${BUN_JSC_forceRAMSize:-}"'],
                    env=os.environ | {"BUN_JSC_forceRAMSize": override},
                    capture_output=True, text=True, check=True,
                )
                self.assertEqual(result.stdout, expected, result.stderr)


if __name__ == "__main__":
    unittest.main()
