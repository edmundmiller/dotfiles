"""Exercise the same stdin interface used by ssh nuc ios-publish."""

import datetime
import html
import io
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile

PUBLISH = Path(__file__).resolve().parents[1] / "publish.py"
BASE = "https://nuc.cinnamon-rooster.ts.net:8843/"


def fixture(root, build, devices=True, year=2099):
    profile = {"ExpirationDate": datetime.datetime(year, 1, 1)}
    if devices:
        profile["ProvisionedDevices"] = ["fixture"]
    cms = subprocess.check_output(
        [
            "openssl",
            "cms",
            "-sign",
            "-binary",
            "-nodetach",
            "-outform",
            "DER",
            "-signer",
            "cert",
            "-inkey",
            "key",
        ],
        cwd=root,
        input=plistlib.dumps(profile),
    )
    info = {
        "CFBundleIdentifier": "example.app",
        "CFBundleVersion": build,
        "CFBundleShortVersionString": "1.2",
    }
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("Payload/Example.app/PlugIns/Widget.appex/Info.plist", b"ignore")
        archive.writestr(
            "Payload/Example.app/Info.plist", plistlib.dumps(info, fmt=plistlib.FMT_BINARY)
        )
        archive.writestr("Payload/Example.app/embedded.mobileprovision", cms)
    return data.getvalue()


def test_publish():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        public = root / "public"
        page = public / "index.html"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-subj",
                "/CN=fixture",
                "-keyout",
                "key",
                "-out",
                "cert",
            ],
            cwd=root,
            check=True,
            stderr=subprocess.PIPE,
        )

        def run(slug, data=b"", ok=True):
            result = subprocess.run(
                [sys.executable, PUBLISH, slug], cwd=root, input=data, capture_output=True
            )
            assert (result.returncode == 0) == ok, result.stderr
            return page.read_text()

        assert run("--refresh").count("No build yet") == 3
        ipa = fixture(root, "37")
        first = run("tasknative", ipa)
        link = html.unescape(re.search('href="([^"]+)"', first)[1])
        assert link.startswith("itms-services://?action=download-manifest&url=")
        url = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)["url"][0]
        assert url.startswith(BASE) and url.endswith(".plist")
        item = plistlib.loads((public / url.removeprefix(BASE)).read_bytes())["items"][0]
        assert item["metadata"]["bundle-identifier"] == "example.app"
        assert item["metadata"]["bundle-version"] == "37"
        asset = item["assets"][0]["url"]
        assert asset == url.removesuffix(".plist") + ".ipa"
        for bad in [
            b"truncated",
            fixture(root, "38", devices=False),
            fixture(root, "39", year=2020),
        ]:
            assert run("tasknative", bad, ok=False) == first
        run("talkie", fixture(root, "40"))
        second = run("tasknative", fixture(root, "41"))
        assert "(40)" in second and "(41)" in second and "(37)" not in second
        assert run("--refresh") == second
        assert (public / asset.removeprefix(BASE)).read_bytes() == ipa


if __name__ == "__main__":
    test_publish()
