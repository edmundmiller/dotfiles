import plistlib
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


if __name__ == "__main__":
    unittest.main()
