# Darkline

Anomaly's free, local PDF viewer and editor. Every feature is also a
`darkline` command, and `darkline mcp` serves the whole toolkit to coding
agents over stdio. No account, no ads, no built-in AI. Site:
https://anoma.ly/darkline/ — source: https://github.com/anomalyco/darkline

This package pins a **dev-channel build** (there is no stable release yet),
like `packages/spaceman`. The release service keeps every file at
`release/darkline/files/<sha256>/<name>`, so the pinned URLs survive channel
moves.

## Artifacts

- macOS: the Developer ID-signed `Darkline.app` (universal zip) plus the
  per-arch CLI tarball. Home Manager's copyApps installs the app on both Macs;
  `dontFixup` preserves the upstream signature.
- Linux: the **static musl CLI only**, not the desktop app. The glibc build's
  GUI would need a patched library closure, and no NixOS host here runs a
  desktop; the static CLI runs anywhere, including servers and containers.
  Meshify's Omarchy desktop is not packaged by this flake and takes upstream
  releases directly.

## Agent wiring

`config/agents/mcp.nix` catalogs the `darkline` stdio server, and
`modules/agents/default.nix` installs the CLI host-wide and enables the
server wherever `modules.agents.mcp.enable` is true, so every reconciled
runtime (Pi, Claude, Codex, OpenCode, Amp) gets it. `darkline mcp` defaults
to the client's roots for file access; `--allow-any-path` and
`--allow-any-scanner` stay off.

## Updating

1. Read the new channel manifest: `curl -fsSL
https://anoma.ly/release/darkline/cli/dev.json`.
2. Bump `version`, the `files/<sha256>` URLs, and the `hash` values. The
   manifest's SHA256SUMS is ed25519-signed; `nix hash convert --to sri
sha256:<hex>` converts the listed checksums. The upstream installer
   (`https://anoma.ly/release/darkline/cli/dev/install-sh`) carries the
   release key if you want to verify the signature by hand.
3. Build: `nix build .#darkline --no-link`, then rerun the CLI and MCP
   smoke checks from this README's verification notes.

## Checks and activation

- `hey check packages/darkline` for repository policy.
- `hey check --platform darwin` covers the eval assertions that both Macs
  install the package and enable the MCP server.
- Once activated, run `darkline --version`, open a PDF in Darkline.app, and
  have an agent list the MCP tools before calling one.
