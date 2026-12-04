# Mapping of hostnames to SSH public keys.
# Used by modules/agenix/ to filter shared secrets per-host
# and by secrets.nix for encryption targets.
{
  "MacTraitor-Pro" =
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPBsb81evtCCcWSZcLbFaXWrAeCWFrPXPjUvjH4ZKbQC";
  "Seqeratop" = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKLH5ywipRADaxVcZ/kK2Pg9kwRZyj/ABEurj+5KXHty";
  # Dedicated Hex identity; private key is ~/.ssh/hex_words_ed25519 on Meshify.
  "meshify" =
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBLvTy8opQYnSrmpvl6IAiLFC9etazA3WYGyYCg6SOyL hex-personal@meshify";
  "nuc" = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICBPG2vvh8XkVObXANO9/CBfczftZrmpbjg2w5onK/Tv";
  # No shared recipients yet; avoid the legacy load-all fallback on this NAS.
  "unas" = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKfGBELSwvbD0Q0zboqKwP6Cq37a418aeU+LJYWTCvp2";
}
