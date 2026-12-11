# ErgoDox EZ

Firmware sources live in `packages/ergodox-firmware/src/`; this directory holds
only the visualization. Do not edit `layout.svg` by hand; change `keymap.yaml`,
run `hey ergodox-draw`, and review the regenerated SVG.

Flash with `hey ergodox-flash` (Keymapp GUI); the macOS CLI has a USB driver
conflict. For upstream ZSA QMK updates, follow the header in
`packages/ergodox-firmware/default.nix`. Oryx source exports replace firmware
sources, not the visualization alone.

Run `hey ergodox-build` for firmware changes; drawing alone checks only the
visualization path.
