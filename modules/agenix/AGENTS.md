# Agenix wiring

Secret options default to `config.user.name` as owner; when a service user needs
access, override `owner` rather than widening the file mode. Encryption and
re-keying belong to agenix, not plaintext Nix expressions. For shared-secret
recipients, see [shared secrets](../../hosts/shared/secrets/AGENTS.md).

Run `hey check modules/agenix hosts/shared/secrets` for wiring or recipient-map
changes. Do not decrypt secrets merely to validate Nix evaluation; runtime
decryption happens on the target host as part of applying the requested change.
