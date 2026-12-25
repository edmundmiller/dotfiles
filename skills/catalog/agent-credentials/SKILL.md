---
name: agent-credentials
description: Routes agent SSH keys and secrets on Edmund's Macs. Use before ssh, git push, Terraform module fetches, `op` calls or run secrets, and when 1Password prompts, "account is not signed in", or "agent refused operation" appear.
---

# Agent credentials

Agents run while Edmund is away. A credential path is **quiet** when it works
without a human: no 1Password prompt, no Apple Watch alert. Use a quiet path,
and keep the loud ones gated behind Edmund's approval.

## SSH: on-disk key first

- `~/.ssh/id_ed25519` is the **Seqera Key** (`SHA256:byS82r…`). It is GitHub
  auth, the commit signing key, and the Studio key. Use it for everything it
  opens. It is deliberately absent from the 1Password agent
  (`~/.config/1Password/ssh/agent.toml`), so using it never prompts.
- Every other key (amgen, megaqc, us-east-1, AWS, scidev, Node Red) lives only
  in 1Password and needs Edmund's approval. That is intended. Reach one only
  for a host that needs it, explicitly:
  `ssh -o IdentityAgent="~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock" HOST`.
- OpenSSH offers **agent keys before file-only keys**, even with an explicit
  `IdentityFile`. With the 1Password agent enabled, a server that accepts any
  1Password key signs with it first. `megaqc` is accepted by GitHub as a
  different account (`kbww511_azu`). So the quiet default is
  `IdentityAgent none` plus the on-disk key; 1Password is the opt-in backup.
- On Seqeratop that default is `~/.ssh/on-disk-keys.conf` (declared in
  `hosts/seqeratop/default.nix`), included first from
  `~/.ssh/1password-quiet-hours.conf` by `modules/services/ssh.nix`. Change the
  policy there, not in the generated files.
- Check what a host will use with `ssh -G HOST | grep -E '^identity(agent|file)'`.
  Prove it with `ssh -vT -o BatchMode=yes HOST` and read `Server accepts key`.
- `BatchMode=yes` does not suppress 1Password approval. A loud path stays loud.

## Secrets: load once at launch

1. At the start of a run, while Edmund is present and 1Password is unlocked,
   write the secrets the run needs to a `.env`:
   `umask 077; op inject -i .env.tpl -o .env` or `op read` per value. Prefer a
   path outside the repo, or confirm it is gitignored.
   If policy blocks the file, set only the required environment variables to
   `op://` references and use `op run -- <launcher>` to resolve them in the
   child process. Never put secret values on the command line.
2. During the run, use only the prepared file or process environment. For
   Frontier, set `FRONTIER_BENCH_SECRETS=1` when passing the keys through the
   environment so `mise run bench` skips a second 1Password lookup.
3. When the run ends, delete the run file if you created one.

Mid-run, `op` is a loud path. When a value is missing, stop that
step and report the variable name. Retrying `op signin` from an agent shell
does not help.

1Password's mounted `.env` (a named pipe) needs 1Password unlocked for every
read and has never worked reliably here. Copy it once at run start if you use
it; do not read it mid-run.

## Diagnosing `op`

- `op whoami` reports "account is not signed in" even when access works through
  the desktop app, so agent permissions deny `op whoami` and `op signin`. Test
  with a real read: `OP_ACCOUNT=seqera.1password.eu op vault list`.
- The default `op` account is personal. Seqera secrets need
  `OP_ACCOUNT=seqera.1password.eu`.
- "RequestDelegatedSession: cannot setup session" means the app refused. Grep
  `~/Library/Group Containers/2BUA8C4S2C.com.1password/Library/Application Support/1Password/Data/logs`
  for `NoRefreshOrReauthAvailable`. Ask Edmund to sign back into Seqera via
  SSO in the app. If the error persists, ask him to fully quit and reopen
  1Password. Confirm the required vaults with the read above before retrying
  the launcher.
- "you do not have the right permissions to perform this action: performing an
  Environment operation" is an access grant, not a sign-in problem.

Report a credential blocker in one line: the variable or host, the error, and
the single action Edmund must take.
