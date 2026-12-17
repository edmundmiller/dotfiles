{ lib, pkgs, ... }:
{
  # Keep the unpacked directory out of the store: Chrome hashes its absolute path.
  home.activation.bouncer = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    run ${pkgs.bash}/bin/bash ${./setup-bouncer} restore ${./patches/bouncer-nemotron.patch}
  '';
}
