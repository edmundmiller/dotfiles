# SparkyFitness

Keep the API encryption key and Better Auth secret in
`hosts/nuc/secrets/sparkyfitness-env.age` stable: rotating them invalidates
integrations or sessions/two-factor state. Re-encryption must preserve the
existing secret values; rotation is a separate decision.

Run `hey check modules/services/sparkyfitness` for image, Compose, backup, or
registry changes. After applying, verify the unit, private HTTPS endpoint,
backup, and Gatus status.
