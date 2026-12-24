{
  pkgs,
  stdenvNoCC,
  unstable,
}:
# NixOS/nixpkgs#606197 is Linux-only and newer than our unstable pin.
# Use hey's pinned compiler on Macs and until the Linux pin catches up.
if stdenvNoCC.hostPlatform.isLinux && unstable ? blood then
  unstable.blood
else
  (import ../../prototypes/hey-blood { inherit pkgs; }).blood
