# Install iPhone builds from the NUC

Connect to Tailscale and open [iPhone apps](https://nuc.cinnamon-rooster.ts.net:8843/)
in Safari. Tap the build, confirm Install, and check the Home Screen. Keep
Tailscale connected until the download completes. The Mac can be asleep.

## Publish from MacTraitor-Pro

1. Use a paid Apple Developer team. Register the iPhone's UDID under Devices
   in [Certificates, Identifiers & Profiles](https://developer.apple.com/account/resources/devices/list).
   If replacing a profile, include the phone in the new profile for the app
   and each extension. A new device needs a fresh export of the archive.
2. In Xcode select the app scheme and Any iOS Device, then Product → Archive.
   In Organizer choose Distribute App → Release Testing (Ad Hoc in older
   Xcode), automatic signing, and export locally. Debugging (Development)
   also works with Developer Mode enabled. Skip App Store Connect, TestFlight
   and Xcode's distribution manifest. The NUC generates the manifest.
3. Run the matching command with the exported file path. The `nuc` SSH alias
   uses `emiller`. No signing keys or Apple account credentials go to the NUC.

```sh
ssh -T nuc ios-publish tasknative < TaskNative.ipa
ssh -T nuc ios-publish workout-platform < workout-platform.ipa
ssh -T nuc ios-publish talkie < Talkie.ipa
```

For scripted releases, save the export's `ExportOptions.plist` and reuse it
with the same project and team. Use `method=release-testing`, `destination=export`
and `signingStyle=automatic` for automatically signed archives. For example:

```sh
xcodebuild -exportArchive -archivePath TaskNative.xcarchive \
  -exportOptionsPlist ExportOptions.plist -exportPath export \
  -allowProvisioningUpdates && ssh -T nuc ios-publish tasknative < export/TaskNative.ipa
```

Increment the build number before archiving updates. The publisher checks the
main profile for registered devices and expiry. It cannot tell whether this
particular phone is listed. If installation fails, check the exported profiles,
signing identity, iOS deployment target and device storage. An expired app
needs a freshly signed export. No pairing or USB connection is needed to install.

## Access and verification

Tailscale Serve exposes the installer only on tailnet port 8843. Leave port 443
to Audiobookshelf's public Funnel. Caddy listens only on 127.0.0.1:8791.
Anyone allowed to reach that port on the tailnet can download the IPAs,
including their embedded provisioning profiles and device IDs. Only publish
builds suitable for that audience. Never commit exports or profiles.

```sh
ssh nuc 'systemctl is-active ios-install ios-install-https; tailscale serve status'
curl -fsS https://nuc.cinnamon-rooster.ts.net:8843/
```

The service checks the loopback page at startup. Check HTTPS from another tailnet device.
The publisher stages uploads outside `/var/lib/ios-install/public`, then swaps
the index after the IPA and XML manifest are in place. Old content-addressed
files remain downloadable by URL for in-flight installations. Monitor disk
usage with `ssh nuc 'du -sh /var/lib/ios-install'`. To roll back an app,
republish a previous signed export. To withdraw the site, disable
`modules.services.ios-install.enable` and redeploy the NUC. This preserves builds.

Run `python3 modules/services/ios-install/_tests/publish.py` with Python 3.11+
and OpenSSL to test the publishing flow with synthetic archives.
