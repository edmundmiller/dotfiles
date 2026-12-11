# Shared agenix secrets

Key strings in `host-keys.nix` and `secrets.nix` must match exactly, including
comments, or the host silently loses its shared secrets. Adding a host requires
its key in both mappings and re-keying. New `.nix` and `.age` files must be
tracked for flake evaluation to see them.

Darwin secrets are declared in `modules/agenix`'s Home Manager block, except
`hex-vocabulary-*.age`, which Hex's activation decrypts itself
(`config/hex/README.md`).

From this directory, `agenix -e <name>.age -i ~/.ssh/id_ed25519` edits a
secret; after recipient changes, `agenix -r -i ~/.ssh/id_ed25519` re-keys. The
operator needs an identity that can decrypt the existing ciphertext.

Editing or re-keying ciphertext is a secret-state change and needs explicit
authorization. For mapping-only changes, run
`hey check hosts/shared/secrets modules/agenix` without decrypting any secret.
