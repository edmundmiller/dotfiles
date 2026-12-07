# Hex

Pins the Rust app at `v3.6.1`, matching source and release resources.
Host setup, hotkeys, and the encrypted vocabulary lists are documented in
[`config/hex/README.md`](../../config/hex/README.md).

## Microphone behavior

Upstream's **Labs › Keep mic open after dictating** replaced the local
lazy-microphone-close patch in 3.6.1. `config/hex/managed-settings.json`
enables it with **Release microphone while idle** and a 30-second window:
after a capture ends the microphone stays warm for 30 seconds, a new capture
restarts the window, and the mic closes at once while the Mac is locked or
asleep.

## Build requirements and ownership

Like `packages/quill`, this uses the host's Apple toolchain with
`__noChroot = true`, `preferLocalBuild = true`, and `allowSubstitutes = false`.
It requires full Xcode 26 or newer, including `swiftc`, `metal`, and `metallib`,
and Nix `sandbox = relaxed` or `false`. Command Line Tools alone do not suffice.
Do not serve this host-dependent build from a binary cache.

Prepare an existing Xcode without activating the host configuration:

```sh
mise run xcode:setup /Applications/Xcode.app --apply --prompt-admin
```

Without `--apply`, this previews the selection. The command completes first-launch
setup when the license is already accepted, installs missing Metal tools,
verifies the compiler without cached lookups, then selects Xcode.
It does not accept licenses on your behalf. If Xcode is inside a private home
directory, pass its current path and `--install-to /Applications/Xcode.app` to
move it somewhere Nix build users can reach. An existing destination is refused.
The command prints the previous developer directory for rollback; if the app
moved, move it back before selecting that old path. Home permissions stay intact.

Cargo dependencies are pinned and fetched by Nix. The matching, hash-pinned
release ZIP supplies compiled icons, the command SDK, experimental microphone
driver, and runtime libraries. The main executable is compiled from the patched
source and replaces the release executable. The resulting bundle is ad-hoc
signed, not Developer ID signed or notarized. macOS permissions may need to be
granted again. Login-item and Gatekeeper behavior require runtime validation.

### Stable local signing

`modules.desktop.apps.hex.signingIdentity` accepts the SHA-1 fingerprint of an
existing code-signing identity from `security find-identity -v -p codesigning`.
MacTraitor-Pro selects its user's Apple Development identity. Home Manager
activation copies the package to `~/Applications/Hex.app`, preserves its
entitlements, signs with the user's Keychain, and verifies the signature before
replacing an earlier managed copy. The private key never enters Nix builds or
the store. A missing or inaccessible key fails activation rather than falling
back to ad-hoc signing.

The installed `hex` command uses this signed copy; the ad-hoc package app is not
also installed in `/Applications/Nix Apps`. An unchanged package and signing
identity leave the installed app untouched. Restart Hex after a package change.
The first switch from ad-hoc signing still needs new macOS permission grants.
Later versions should retain them while their designated signing requirement
stays the same. Verify this on the laptop rather than treating a valid signature
as proof of permission retention. When renewing the certificate, update its
fingerprint and check that the new signature satisfies the previous requirement.

Preferences are declared separately in `config/hex/managed-settings.json` and
applied through `hex settings apply` on activation. Unlisted preferences,
credentials, history, and model downloads stay local and writable.

Upstream's `HEX_LOCAL_BUILD=1` disables update checks and installation actions,
so it cannot replace the local patch with an upstream binary. This replaces
the old Sparkle patch. Update through Nix. Model downloads are unaffected.

The build patch disables Swift macro subprocess sandboxing only for this
Nix-managed build. The package also wraps dependency `swift build` calls with
`--disable-sandbox`, as Quill does, and gives SwiftPM writable cache directories.
Rust build dependencies remain unstripped to avoid the macOS 27 loader bug in
Rust 1.96. These build-time settings do not change the app's runtime permissions.

## Checks and activation

- `pkg-check hex` applies the build patch to fresh pinned source, checks Rust
  formatting, then runs upstream's microphone-linger tests.
  The last step needs the Apple toolchain and Cargo dependencies. Use the repo's
  Nix Rust toolchain from `nixpkgs-jj`, as the package does, rather than the
  default toolchain. Hex 3.4+ requires Rust 1.97 or newer:

  ```sh
  nix shell --inputs-from . nixpkgs-jj#cargo nixpkgs-jj#rustc --command python3 packages/package-harness/package_harness.py pkg-check hex
  ```

  The checks select Apple's C compiler and archiver. A GNU `ar` earlier on PATH
  can produce archives rejected by the Apple linker.

- `hey check packages/hex` checks repository policy.
- `nix build .#hex --no-link` builds and checks the package without activation.
- Once built, test cold start, rapid consecutive dictations, and that the
  microphone indicator clears about 30 seconds after the last dictation.

Apply the requested host change with `hey re` without another approval. Until a
successful build and runtime check, the patch and packaging are prepared but
the resulting app is unverified. A previous nix-darwin generation is the
rollback path after activation; retain the current app until testing succeeds.

Hex 3 uses the new `anomaly.hex` app identity. Settings, history, and models
remain in the shared `hex` Application Support folder, but macOS permissions
and the login item may need to be granted again.
