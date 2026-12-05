let
  edmundmiller = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPBsb81evtCCcWSZcLbFaXWrAeCWFrPXPjUvjH4ZKbQC edmundmiller";
  nuc = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICBPG2vvh8XkVObXANO9/CBfczftZrmpbjg2w5onK/Tv";
in
{
  "restic/repo.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "restic/password.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "restic/audiobooks-r2-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "restic/nuc-r2-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "rex-netrc.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "emiller_password.age".publicKeys = [ nuc ];
  "opencode-api-key.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "openai-api-key.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "telegram-bot-token.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "gatus-email-ingest.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "gatus-email-worker.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "gatus-notion-api.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "gatus-notion-ingest.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "homepage-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "homebox-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "lubelogger-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "latitude-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "speedtest-tracker-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "sparkyfitness-env.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "hass-secrets.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "ha-service-token.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "nut-monitor-password.age".publicKeys = [
    edmundmiller
    nuc
  ];
  # Healthchecks.io keys (for automation)
  "healthchecks-ping-key.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "healthchecks-api-key.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "healthchecks-api-key-readonly.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "openrouter-api-key.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "note4c-openrouter-api-key.age".publicKeys = [
    edmundmiller
    nuc
  ];
  "buzz-mill-docs-agent-env.age".publicKeys = [
    edmundmiller
    nuc
  ];

  # TODO: create these .age files to re-enable vault-sync
  # "cubox-api-key.age".publicKeys = [
  #   edmundmiller
  #   nuc
  # ];
  # "snipd-api-key.age".publicKeys = [
  #   edmundmiller
  #   nuc
  # ];
}
