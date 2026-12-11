# AgentsView

Keep PostgreSQL private: workstations reach it only through an SSH Unix-socket
tunnel, e.g. `ssh -N -L 15432:/run/postgresql/.s.PGSQL.5432 nuc`. Run
`agentsview pg push --full --all-projects` only when the user has authorized
sharing.

App bearer auth is separate from Tailscale. Its 1Password reference is
`op://Agents/AgentsView/password`. Do not print the token in diagnostics.

When debugging, check the two units and their journals, and look for
`svc:agentsview` in `tailscale serve status --json`.

Run `hey check modules/services/agentsview` for module and registry changes.
After deployment, prove it works with the PostgreSQL and Serve units plus a
read-only dashboard request. Pushing workstation data is a separate write that
needs its own authorization.
