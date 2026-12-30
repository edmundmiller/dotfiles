"""Receive a device export on stdin from the Mac over SSH."""

import datetime
import fcntl
import hashlib
import html
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote
import zipfile

BASE = f"https://{os.environ.get('IOS_INSTALL_HOST', 'nuc')}.cinnamon-rooster.ts.net:8843/"
APPS = {"tasknative": "TaskNative", "workout-platform": "workout-platform", "talkie": "Talkie"}
PUBLIC = Path("public")


def inspect_export(path):
    with zipfile.ZipFile(path) as archive:
        [info_path] = [
            p for p in archive.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info.plist", p)
        ]
        info = plistlib.loads(archive.read(info_path))
        profile = archive.read(info_path.removesuffix("Info.plist") + "embedded.mobileprovision")
        if archive.testzip():
            raise ValueError("Corrupt IPA")

    # Check the CMS signature, not certificate trust. iOS verifies the app.
    decoded = subprocess.run(
        ["openssl", "cms", "-verify", "-inform", "DER", "-noverify"],
        input=profile,
        capture_output=True,
        check=True,
    )
    provisioning = plistlib.loads(decoded.stdout)
    if not provisioning.get("ProvisionedDevices"):
        raise ValueError("Export for registered devices, not the App Store")
    if provisioning["ExpirationDate"] <= datetime.datetime.now(datetime.UTC).replace(tzinfo=None):
        raise ValueError("Expired profile")
    return info


def publish(slug, stage):
    ipa = stage / "app.ipa"
    with ipa.open("wb") as out:
        shutil.copyfileobj(sys.stdin.buffer, out)
    info = inspect_export(ipa)
    with ipa.open("rb") as source:
        name = slug + "-" + hashlib.file_digest(source, "sha256").hexdigest()
    metadata = {
        "bundle-identifier": info["CFBundleIdentifier"],
        "bundle-version": str(info["CFBundleVersion"]),
        "kind": "software",
        "title": APPS[slug],
    }
    asset = {"kind": "software-package", "url": BASE + name + ".ipa"}
    manifest = stage / "manifest.plist"
    manifest.write_bytes(plistlib.dumps({"items": [{"assets": [asset], "metadata": metadata}]}))
    version = f"{info['CFBundleShortVersionString']} ({metadata['bundle-version']})"
    ipa.replace(PUBLIC / (name + ".ipa"))
    manifest.replace(PUBLIC / (name + ".plist"))
    return [name, version]


def index(builds):
    lines = [
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta name="color-scheme" content="light dark"><title>iPhone apps</title><h1>iPhone apps</h1>',
    ]
    for slug, title in APPS.items():
        lines.append(f"<h2>{title}</h2>")
        if slug not in builds:
            lines.append("<p>No build yet</p>")
            continue
        name, version = builds[slug]
        url = quote(BASE + name + ".plist", safe="")
        lines.append(
            f'<p><a href="itms-services://?action=download-manifest&amp;url={url}">Install {html.escape(version)}</a></p>'
        )
    return "\n".join(lines)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*APPS, "--refresh"):
        sys.exit("Usage: ios-publish tasknative|workout-platform|talkie < app.ipa")
    slug = sys.argv[1]
    os.umask(0o027)
    PUBLIC.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=".") as tmp, open("publish.lock", "w") as lock:
        stage = Path(tmp)
        build = None if slug == "--refresh" else publish(slug, stage)
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = Path("builds.json")
        builds = json.loads(state.read_text()) if state.exists() else {}
        if build:
            builds[slug] = build
            (stage / state).write_text(json.dumps(builds))
            (stage / state).replace(state)
        page = stage / "index.html"
        page.write_text(index(builds))
        page.replace(PUBLIC / page.name)
    print(BASE)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        sys.exit(f"Cannot publish device export: {error}")
