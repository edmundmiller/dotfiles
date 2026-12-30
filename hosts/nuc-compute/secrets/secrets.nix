let
  owner = builtins.head (import ../../nuc/secrets/secrets.nix)."hass-secrets.age".publicKeys;
  compute = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDpDkvAJB9u788ShxR8As6UuuxbHn3UvyVC1mdYTpO9k";
in
builtins.listToAttrs (
  map
    (name: {
      name = "${name}.age";
      value.publicKeys = [
        owner
        compute
      ];
    })
    [
      "nuc-r2-env"
      "rex-netrc"
      "openai-api-key"
      "buzz-mill-docs-agent-env"
    ]
)
