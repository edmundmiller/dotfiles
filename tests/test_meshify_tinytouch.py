import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1] / "hosts/meshify/omarchy/tinytouch/prepare-ccid"
)


class TinyTouchDriverTest(unittest.TestCase):
    def test_preserves_other_readers_and_follows_packaged_driver_updates(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "packaged"
            target = Path(directory) / "runtime"
            contents = source / "ifd-ccid.bundle/Contents"
            (contents / "Linux").mkdir(parents=True)
            library = contents / "Linux/libccid.so"
            library.write_bytes(b"original driver")
            other = source / "other.bundle"
            other.mkdir()
            config = {
                "CFBundleExecutable": "libccid.so",
                "ifdVendorID": ["0x303A", "0x1234"],
                "ifdProductID": ["0x9999", "0x4001"],
                "ifdFriendlyName": ["Another Espressif reader", "Another vendor"],
            }
            info = contents / "Info.plist"
            info.write_bytes(plistlib.dumps(config))

            def run():
                subprocess.run(
                    [sys.executable, str(SCRIPT), str(source), str(target)],
                    check=True,
                )
                return plistlib.loads(
                    (target / "ifd-ccid.bundle/Contents/Info.plist").read_bytes()
                )

            for _ in range(2):
                result = run()
                self.assertEqual(
                    list(zip(result["ifdVendorID"], result["ifdProductID"])),
                    [("0x303A", "0x9999"), ("0x1234", "0x4001"), ("0x303A", "0x4001")],
                )
                self.assertEqual(
                    result["ifdFriendlyName"][:2], config["ifdFriendlyName"]
                )
                self.assertEqual(result["CFBundleExecutable"], "libccid.so")
            self.assertEqual(plistlib.loads(info.read_bytes()), config)
            self.assertEqual((target / "other.bundle").resolve(), other)
            runtime_library = target / "ifd-ccid.bundle/Contents/Linux/libccid.so"
            self.assertEqual(runtime_library.read_bytes(), b"original driver")

            # A CCID update gains native support. Keep its entry, without duplicates,
            # and load the updated library rather than a stale private copy.
            config["ifdVendorID"].append("0x303a")
            config["ifdProductID"].append("0x4001")
            config["ifdFriendlyName"].append("Upstream TinyTouch")
            info.write_bytes(plistlib.dumps(config))
            library.write_bytes(b"updated driver")
            self.assertEqual(run(), config)
            self.assertEqual(runtime_library.read_bytes(), b"updated driver")


class TinyTouchSetupTest(unittest.TestCase):
    @unittest.skipUnless(
        sys.platform == "linux" and shutil.which("unshare"),
        "installer isolation requires Linux user and mount namespaces",
    )
    def test_sudo_only_preserves_password_stack_and_requires_patched_package(self):
        root = SCRIPT.parents[4]
        installer = SCRIPT.parent.parent / "setup-tinytouch"
        original = (
            "#%PAM-1.0\n"
            "auth optional pam_pkcs11.so config_file=/etc/other-reader.conf\n"
            "auth include system-auth\naccount include system-auth\n"
        )
        with tempfile.TemporaryDirectory(prefix="tinytouch-setup-") as directory:
            fixture = Path(directory)
            (fixture / "original").write_text(original)
            for name in ("etc/pam.d", "run", "var", "local", "bin"):
                (fixture / name).mkdir(parents=True)
            for service in ("sudo", "greetd", "polkit-1", "omarchy-lock-password"):
                (fixture / "etc/pam.d" / service).write_text(original)
            mapping = (SCRIPT.parent / "digest_mapping").read_text().splitlines()[-1]
            commands = {
                "hostname": "echo meshify",
                "pacman": 'echo "pam_pkcs11 ${FIXTURE_PAM_VERSION:-0.6.13-1.2}"',
                "systemctl": "exit 0",
                "pkcs11-tool": "exit 0",
                "openssl": f"echo 'sha256 Fingerprint={mapping.split(' -> ')[0]}'",
            }
            for name, body in commands.items():
                path = fixture / "bin" / name
                path.write_text(f"#!/bin/sh\n{body}\n")
                path.chmod(0o755)
            # All writable system paths are private mounts. No host PAM files,
            # package database, services, or hardware are changed by this test.
            result = subprocess.run(
                [
                    "unshare",
                    "--user",
                    "--map-root-user",
                    "--mount",
                    "bash",
                    "-euc",
                    r"""
                    mount --make-rprivate /
                    mount --bind "$1/etc" /etc
                    mount --bind "$1/run" /run/lock
                    mount --bind "$1/var" /var/lib
                    mount --bind "$1/local" /usr/local
                    export PATH="$1/bin:$PATH"
                    if FIXTURE_PAM_VERSION=0.6.13-1 bash "$2"; then
                      echo 'Unpatched package was accepted' >&2
                      exit 1
                    fi
                    test ! -e /etc/tinytouch
                    bash "$2"
                    bash "$2"
                    # Upgrade from the old installer, including an existing sudo entry.
                    for service in greetd polkit-1 omarchy-lock-password; do
                      cmp /etc/pam.d/"$service" "$1/original"
                      {
                        echo 'auth sufficient pam_pkcs11.so config_file=/etc/tinytouch/pam_pkcs11.conf'
                        cat "$1/original"
                      } > /etc/pam.d/"$service"
                      cp /etc/pam.d/"$service" "$1/$service.before"
                    done
                    bash "$2"
                    bash "$2"
                    """,
                    "test-tinytouch-setup",
                    str(fixture),
                    str(installer),
                ],
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            pam_line = (
                "auth sufficient pam_pkcs11.so "
                "config_file=/etc/tinytouch/pam_pkcs11.conf\n"
            )
            self.assertEqual(
                (fixture / "etc/pam.d/sudo").read_text(),
                original.replace("auth include", pam_line + "auth include", 1),
            )
            for service in ("greetd", "polkit-1", "omarchy-lock-password"):
                self.assertEqual(
                    (fixture / "etc/pam.d" / service).read_text(), original
                )
                self.assertTrue(
                    any(
                        backup.read_bytes()
                        == (fixture / f"{service}.before").read_bytes()
                        for backup in (fixture / "var/tinytouch").glob(
                            f"backup.*/{service}"
                        )
                    ),
                    f"Missing original PAM backup for {service}",
                )


if __name__ == "__main__":
    unittest.main()
