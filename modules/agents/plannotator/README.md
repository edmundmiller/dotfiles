---
purpose: Own the pinned Plannotator binary, agent setup, and Inbox host routing.
applies_to: Managed agents and Plannotator services on Macs and NUC.
entrypoint: modules/agents/plannotator/default.nix
verification: plannotator-tests, Darwin evaluation, then host runtime checks.
update_when: Releases, integration switches, or machine-link contracts change.
---

# Plannotator

Nix pins the CLI and Pi extension to the same release by default.
`modules.agents.plannotator.enable` defaults on when a supported agent or Herdr
is enabled. Seqeratop uses the native CLI instead, with Nix retaining its agent
integrations, pinned Pi extension, and launchd service.

## Agent setup and prompts

- Pi gets its pinned extension and lazy registrar, with the Inbox tool loaded
  at session start. Disabling its integration removes both.
- Claude, Codex, OpenCode, and Amp get a local `plannotator-inbox` stdio MCP
  server through the host-owned MCP catalog. Their runtime must be enabled;
  Amp uses `modules.agents.mcp.agents.amp` because its app is managed separately.
- Codex gets Inbox MCP, never the retired global Stop hook or plan plugin.
  Activation still removes old Plannotator hooks without touching other hooks.
- Herdr inherits the shared CLI. It is not an agent with its own adapter.

The managed Inbox note lives in `config/agents/plannotator-inbox.md`, from
upstream's v9 note. It is included only for enabled, connected integrations:
Claude's rules file, Pi/Codex/OpenCode's existing global instructions, and Amp's
`~/.config/amp/AGENTS.md`. The shared `core.md` stays unchanged.

```nix
modules.agents.plannotator = {
  enable = true;
  prompts.enable = true; # false keeps tools but omits managed notes
  agents.codex.enable = false; # optional per-agent opt-out
};
```

The same per-agent switch exists for `pi`, `claude`, `opencode`, and `amp`.
Disabling Plannotator removes its package, Pi registrar, managed notes, and MCP
registration. Hosts tie their Inbox service to this master switch. Disabling
an agent or its integration removes only that agent's setup. MCP opt-outs also
suppress the corresponding note. Normal Home Manager activation removes old
managed files; it does not delete Inbox data.

The existing stock Claude Inbox note is backed up under
`~/.local/state/plannotator/notes-backup/` before Nix adopts or retires it.
Edited notes are preserved; an edited file at the managed path needs the
owner's resolution rather than being overwritten.

Nix disables upstream's automatic agent connection and note writing. Binary
updates are disabled only for the Nix-packaged CLI. MCP-only clients read replies with `read_thread`; they are not promised
Pi's native automatic reply wake. Start a fresh agent session after activation.

### Native Claude sessions and routines

Starting Claude from the Inbox requires Plannotator's native Claude plugin, not
just the MCP connection. Install it through Claude's runtime-managed marketplace:

```bash
claude plugin marketplace add backnotprop/plannotator
claude plugin install plannotator@plannotator --scope user
claude plugin enable plannotator@plannotator --scope user
```

The companion `plannotator-run@plannotator` supports current Claude Code's tool
hooks and can be installed from the same marketplace. These plugin installations
are mutable Claude state, separate from the Nix-pinned CLI and Pi extension. The
Claude settings bootstrap preserves their installed marketplace and enabled state;
it still removes retired DuckDB and WakaTime entries. An explicit plugin disable
is preserved too. Disabling the Nix integration does not uninstall these plugins.

Check that Claude appears among the Inbox's launch-ready agents before choosing
it for a routine. Existing sessions need a restart to load newly installed plugins.
Changing a routine's agent resets its approval and requires Turn on in the Inbox.

## Native CLI on Seqeratop

Seqeratop sets `modules.agents.plannotator.package = null`. This removes the
Nix CLI from the user profile and routes both MCP and the Inbox service to
`~/.local/bin/plannotator`. Other hosts keep the pinned package. Native mode
permits upstream binary updates, while Nix still owns integrations and service
supervision.

Install or update only the native binary with upstream's minimal installer:

```sh
curl -fsSL https://plannotator.ai/install.sh -o /tmp/plannotator-install.sh
bash /tmp/plannotator-install.sh --minimal --non-interactive
```

Minimal mode records its install flags so subsequent updates preserve that
scope. It does not replace the Nix-owned hooks, skills, or MCP configuration.
After updating, restart the supervised Inbox and verify both `plannotator
--version` and `plannotator inbox status --json`. Do not install over a Nix store
binary. Before switching back to Nix, back up mutable Inbox state; a generation
rollback does not restore it.

## Host services

`modules.services.plannotator` supervises `plannotator inbox --no-open` with
launchd on Darwin and systemd on NixOS. It shares `~/.plannotator` with local
agents, starts without a browser, and restarts after failure.

- Seqeratop runs a separate local Inbox with Tailscale explicitly off. It has no
  access to the personal tailnet and must remain unlinked.
- NUC is the always-on personal Inbox. MacTraitor-Pro runs its own local Inbox
  so its agents and files stay local and work independently of NUC.
- Both personal services publish through Tailscale, permitting only
  `edmundmiller@github`. `allowedLogins` is merged atomically into existing
  settings; malformed settings fail without being overwritten.

MCP stays on each machine. No remote MCP URL, LAN listener, Funnel, or shared
network state directory is configured. Pairing credentials belong to mutable
Inbox state, never Nix or Git.

## Link personal machines

After activating both personal hosts, pair MacTraitor-Pro and NUC in
Settings → Machines. This is a one-time authenticated operation, not a code
checked into the module. Both Inboxes then show both machines' threads. Threads,
files, and agent wakes stay on their original machine; NUC is the always-on view,
not a central database. Keep Seqeratop out of this pairing.

The supported CLI equivalent is `plannotator inbox link --offer --tailscale`
on one personal machine, then `plannotator inbox link <code>` on the other.
Codes expire after ten minutes and contain secrets. Keep them out of command
logs, agent transcripts, and checked-in configuration. Existing links survive
rebuilds and upgrades.

Read-only checks after activation:

```bash
plannotator --version
plannotator inbox status --json
plannotator inbox link --list
ssh nuc 'systemctl status plannotator-inbox.service --no-pager'
```

The local status command reports the browser address. On Macs, the job uses
Plannotator's own login-item label, so agents start a stopped Inbox through it
instead of spawning their own copy. With routines on, Plannotator rewrites that
plist at each start; the next activation restores it and restarts the Inbox.
Inspect `launchctl print gui/$(id -u)/ai.plannotator.inbox`; logs live in
`~/Library/Logs/plannotator-inbox{,.err}.log` or, after Plannotator's rewrite,
`~/.plannotator/inbox/inbox.log`. If upgrading an Inbox previously
started by hand, stop that old process once after activation so the supervisor
can take ownership. Back up Inbox state before the new version starts; rolling
back a Nix generation does not roll back mutable data.

## Grok Bot pairing

The release supports Grok Bot's cloud-agent relay. In the NUC Inbox, use
Settings → Cloud agents to pair Grok Bot. Pairing and the routine's approval
rule need the owner's interactive setup. Add the routine's POST wake address
and key there, keeping both out of the repository and logs. In Grok Bot, allow
`plannotator inbox call` for that routine. Without a webhook it can check on its
own schedule. NUC must stay online. This does not connect Seqeratop.
