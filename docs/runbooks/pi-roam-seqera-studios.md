---
purpose: Run Pi Roam sessions inside a Seqera Studio by adding the Studio as an SSH machine.
applies_to: Seqera Platform Studios with SSH enabled, reached from Pi Roam on a Mac.
entrypoint: Make or start an SSH-enabled Studio, write its alias, add it in Pi Settings.
verification: A Pi session on the Studio machine runs `whoami` (root) and `nextflow run`.
update_when: Pi Roam's SSH host flow, the Studio SSH gateway, or the Seqera MCP changes.
---

# Pi Roam on Seqera Studios

A Seqera Studio with SSH enabled works as a Pi Roam **SSH host**. Once added, a
session's agent, terminals and Files run inside the Studio container. No custom
Studio image is needed; any template works. This is the same SSH model as
[Rex](../../config/rex/studios/README.md) and `bin/herdr-studios`.

## 1. Get an SSH-enabled Studio

Use the Seqera MCP (`https://mcp.seqera.io/mcp`) from Pi. Add it as an MCP
server and sign in with OAuth (no token in config), then ask the agent to call
`platform_manage_studio`:

```json
{
  "action": "create",
  "workspace": "scidev/testing",
  "name": "pi-roam-demo",
  "template": "public.cr.seqera.io/platform/data-studio-vscode:1.105.1-0.16",
  "computeEnv": "florian-studios-demo",
  "cpu": 2,
  "memory": 8192,
  "isPrivate": true,
  "sshEnabled": true,
  "lifespanHours": 8,
  "autoStart": true
}
```

- Always set `lifespanHours`. When it runs out, `{"action": "start", "studio":
"<sessionId>", "lifespanHours": 8}` brings it back with `/workspace` intact.
- Studios reject AWS Fargate and Google Batch compute environments; pick an
  `aws-cloud` or Studio-capable one.
- Your SSH public key (`~/.ssh/id_ed25519`, the Seqera key) must be on your
  Seqera Platform profile.

## 2. Write the SSH alias

`herdr-studios sync` writes every SSH Studio you own into
`~/.ssh/seqera-studios.conf`, already included from `~/.ssh/config`. For one
Studio, append a block by hand:

```sshconfig
Host seqera-studio-a<sessionId>
    HostName connect.connect.cloud.seqera.io
    Port 2222
    User <seqera-username>@a<sessionId>
    ServerAliveInterval 30
    ServerAliveCountMax 3
```

The `User` is a gateway routing name, not a Unix account: it tells Seqera's
connect gateway which Studio to reach. Check with
`ssh -o BatchMode=yes seqera-studio-a<sessionId> whoami`, which prints `root`.

## 3. Add it in Pi (a person does this)

Pi lets agents use SSH machines but not create them: trusting a host key and
choosing a sign-in stay with a person.

1. Settings of Root (or a project): **New**, then **SSH host** under Machines.
2. **Host**: pick `seqera-studio-a<sessionId>` from the suggestions.
3. **How Pi signs in**: **This machine's SSH setup**.
4. Leave **Port** and **User** empty. `~/.ssh/config` supplies both, and the
   Studio logs you in as `root` with `HOME=/workspace` anyway. Don't type `root`:
   the gateway needs the `<user>@a<sessionId>` name to find the Studio.
5. **Test connection**. The gateway's host key is
   `RSA SHA256:fJ8/jMyjhUFQgk1hSb8W+MhD0d5BWuS2Nnj2thHuZnY`, shared by every
   Studio. **Trust this key**, then **Make**.

Pi copies its daemon to the Studio on first connect. Ubuntu x86_64 images work.

## 4. Use it

Move a session there (`location: { machine: "seqera-studio-a<sessionId>",
folder: "/workspace/..." }`), or spawn a subagent with that location. The
Studio's VS Code image ships Nextflow at `/workspace/.nextflow-bin/nextflow`:

```sh
cd /workspace && git clone --depth 1 https://github.com/nextflow-io/hello.git
cd hello && PATH=/workspace/.nextflow-bin:$PATH nextflow run main.nf
```

## Limits

- Stopping the Studio ends Pi's daemon and terminals there. A restart keeps the
  session ID, alias, host key and `/workspace`; run **Test connection** if Pi
  doesn't reconnect by itself (not yet observed).
- A new Studio has a new session ID, so it needs a new alias and a new SSH host.
- Everyone who can SSH into the Studio is root there and can read whatever
  credentials an agent leaves in it.
