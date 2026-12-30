let
  owner = builtins.head (import ../../nuc/secrets/secrets.nix)."hass-secrets.age".publicKeys;
  home = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIImdBQnJJfXjIeHWtR6g/iZL4X2ndSx61uOYVrIWfPcl";
in
builtins.listToAttrs (
  map
    (name: {
      name = "${name}.age";
      value.publicKeys = [
        owner
        home
      ];
    })
    [
      "audiobooks-r2-env"
      "gatus-email-worker"
      "gatus-email-ingest"
      "gatus-notion-api"
      "gatus-notion-ingest"
      "healthchecks-api-key-readonly"
      "homepage-env"
      "qb-tailscale-auth"
      "qb-webui"
      "latitude-env"
      "apple-health-sync-ping-url"
      "sparkyfitness-env"
    ]
)
// {
  "ha-service-token.age".publicKeys = [
    owner
    home
  ];
  "homebox-env.age".publicKeys = [
    owner
    home
  ];
  "lubelogger-env.age".publicKeys = [
    owner
    home
  ];
  "speedtest-tracker-env.age".publicKeys = [
    owner
    home
  ];
  "nuc-r2-env.age".publicKeys = [
    owner
    home
  ];
  "hass-secrets.age".publicKeys = [
    owner
    home
  ];
  "nut-monitor-password.age".publicKeys = [
    owner
    home
  ];
}
