// PR status: a pill in each session's header (and a sidebar section for open tabs) saying
// whether the session's PR merged and whether its commits reached the default branch.
//
// Where the PR comes from, first match wins:
//   1. the session's `metadata.pr` (a PR URL or `owner/repo#123`), set through the OpenCode API;
//   2. the PR for the session folder's current branch (`gh pr view`);
//   3. the newest GitHub PR link in the session's messages.
// "On main" comes from git: commits made since the session started that are missing from the
// remote default branch, compared by patch so rebased commits still count as landed.

const plugin = require("@opencode/plugin");
const ui = require("@opencode/ui");
const status = require("./status");

const RECHECK_OPEN_SECONDS = 120; // how often open tabs are looked at
const STALE_MS = 5 * 60 * 1000; // a pending result older than this is rechecked
const SETTLED_STALE_MS = 30 * 60 * 1000; // a landed result is rechecked this rarely
const ROUTED_STALE_MS = 60 * 1000; // opening a session rechecks a result older than this

module.exports = plugin.defineWindow((ctx) => {
  const Sessions = ctx.GetService("Sessions");
  const Server = ctx.GetService("Server");
  const Process = ctx.GetService("Process");
  const System = ctx.GetService("System");
  const Tabs = ctx.GetService("Tabs");
  const Store = ctx.GetService("Store");
  const Console = ctx.GetService("Console");

  /** @type {SessionStoreValue<{ checked: number, pills: any[] } | null>} */
  const results = Store.SessionValue("status", null);
  const inflight = {};
  const wasBusy = {};
  const resolved = {};
  const defaultBranches = {};

  // GUI apps start with a bare PATH, so look for Nix and Homebrew installs by full path.
  // The plugin API has no environment lookup, so ask printenv once.
  let env = null;
  let envLoading = null;
  function loadEnv() {
    envLoading =
      envLoading ||
      Process.RunAsync({ program: "/usr/bin/printenv", args: ["HOME", "USER"], timeout: 5 }).then(
        (out) => {
          const [home, user] = out.ok ? out.stdout.split("\n") : [];
          env = { home: home || null, user: user || null };
        }
      );
    return envLoading;
  }
  function candidates(tool) {
    const list = [];
    if (env && env.user) list.push(`/etc/profiles/per-user/${env.user}/bin/${tool}`);
    if (env && env.home) list.push(`${env.home}/.nix-profile/bin/${tool}`);
    list.push(
      `/run/current-system/sw/bin/${tool}`,
      `/opt/homebrew/bin/${tool}`,
      `/usr/local/bin/${tool}`,
      `/usr/bin/${tool}`,
      tool
    );
    return list;
  }

  async function run(tool, args, cwd) {
    await loadEnv();
    const programs = resolved[tool] ? [resolved[tool]] : candidates(tool);
    for (const program of programs) {
      const out = await Process.RunAsync({
        program,
        args,
        cwd,
        timeout: 20,
        env: { GH_PROMPT_DISABLED: "1", GIT_TERMINAL_PROMPT: "0" },
      });
      if (out.error && !out.timedOut) continue; // could not start: try the next path
      resolved[tool] = program;
      return out;
    }
    return { ok: false, code: undefined, stdout: "", stderr: `${tool} not found`, timedOut: false };
  }

  async function git(args, cwd) {
    const out = await run("git", args, cwd);
    return out.ok ? out.stdout.trim() : null;
  }

  async function defaultRef(cwd) {
    const head = await git(["rev-parse", "--abbrev-ref", "origin/HEAD"], cwd);
    if (head && head !== "origin/HEAD") return head;
    for (const ref of ["origin/main", "origin/master"]) {
      if ((await git(["rev-parse", "--verify", "--quiet", ref], cwd)) != null) return ref;
    }
    return null;
  }

  async function gitState(session) {
    const cwd = session.directory;
    const branch = await git(["rev-parse", "--abbrev-ref", "HEAD"], cwd);
    if (branch == null) return { branch: null, pill: null };
    const ref = await defaultRef(cwd);
    if (ref == null || session.created == null) return { branch, ref, pill: null };
    const since = `--since=@${Math.floor(session.created / 1000)}`;
    const count = Number(
      (await git(["rev-list", "--count", "--no-merges", since, "HEAD"], cwd)) || "0"
    );
    const cherry =
      (await git(
        [
          "log",
          "--cherry-mark",
          "--right-only",
          "--no-merges",
          since,
          "--format=%m",
          `${ref}...HEAD`,
        ],
        cwd
      )) || "";
    return { branch, ref, pill: status.gitPill(count, cherry, ref) };
  }

  async function serverJson(path, session) {
    const res = await Server.RequestAsync("GET", path, undefined, {
      server: session.serverId,
      timeout: 15,
    });
    return res.ok && res.json ? res.json : null;
  }

  async function findPr(session, git) {
    const info = await serverJson(`/api/session/${Server.EncodeUri(session.id)}`, session);
    const fromMetadata = status.metadataPr(info && info.data && info.data.metadata);
    if (fromMetadata) return fromMetadata;

    if (
      git.branch &&
      git.branch !== "HEAD" &&
      (!git.ref || git.branch !== status.shortRef(git.ref))
    ) {
      const out = await run(
        "gh",
        ["pr", "view", "--json", "url", "--jq", ".url"],
        session.directory
      );
      if (out.ok && out.stdout.trim()) return out.stdout.trim();
    }

    const messages = await serverJson(
      `/api/session/${Server.EncodeUri(session.id)}/message?order=desc&limit=60`,
      session
    );
    return status.latestPrUrl(messages && messages.data);
  }

  async function defaultBranchOf(url, cwd) {
    const repo = url
      .replace(/^https:\/\/github\.com\//, "")
      .split("/")
      .slice(0, 2)
      .join("/");
    if (defaultBranches[repo] !== undefined) return defaultBranches[repo];
    const out = await run(
      "gh",
      ["repo", "view", repo, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"],
      cwd
    );
    defaultBranches[repo] = out.ok && out.stdout.trim() ? out.stdout.trim() : null;
    return defaultBranches[repo];
  }

  async function prState(url, cwd) {
    const out = await run(
      "gh",
      ["pr", "view", url, "--json", "number,url,state,isDraft,baseRefName"],
      cwd
    );
    if (!out.ok) return null;
    try {
      return status.prPill(JSON.parse(out.stdout), await defaultBranchOf(url, cwd));
    } catch (_) {
      return null;
    }
  }

  async function check(session) {
    if (session == null || session.parentId || inflight[session.id]) return;
    inflight[session.id] = true;
    try {
      const gitInfo = await gitState(session);
      const url = await findPr(session, gitInfo);
      const pr = url ? await prState(url, session.directory) : null;
      results.Set(session.id, { checked: Date.now(), pills: status.combine(pr, gitInfo.pill) });
    } catch (err) {
      Console.Warn(`pr-status: ${session.id}: ${err}`);
    } finally {
      delete inflight[session.id];
    }
  }

  function stale(session, maxAge) {
    const entry = results.Get(session.id);
    if (entry == null) return true;
    const settled = entry.pills.length > 0 && entry.pills.every((p) => p.landed);
    return Date.now() - entry.checked > (settled ? Math.max(maxAge, SETTLED_STALE_MS) : maxAge);
  }

  function recheck(session, maxAge) {
    if (session && !session.busy && stale(session, maxAge)) task.spawn(() => check(session));
  }

  // A turn ending is when a PR gets opened or commits get pushed.
  Sessions.Changed.Connect((session) => {
    const busy = !!session.busy;
    if (wasBusy[session.id] && !busy) task.spawn(() => check(session));
    wasBusy[session.id] = busy;
  });
  Sessions.RoutedChanged.Connect((session) => recheck(session, ROUTED_STALE_MS));
  recheck(Sessions.Routed(), ROUTED_STALE_MS);

  task.spawn(async () => {
    for (;;) {
      for (const session of Sessions.Open()) recheck(session, STALE_MS);
      await task.wait(RECHECK_OPEN_SECONDS);
    }
  });

  function press(session, pill) {
    return () => {
      if (pill.url) System.OpenExternal(pill.url);
      else task.spawn(() => check(session));
    };
  }

  function pillNodes(session, compact) {
    const entry = results.Get(session.id);
    if (entry == null) return [];
    return entry.pills.map((pill) =>
      ui.pill({
        key: pill.kind,
        text: compact ? pill.short : pill.text,
        icon: pill.icon,
        tone: pill.tone,
        help: pill.help,
        onPress: press(session, pill),
      })
    );
  }

  ctx.AddSlot({
    id: "header",
    at: "session.header",
    order: 50,
    render: (view, props) => {
      const session = props.sessionId ? Sessions.Get(props.sessionId) : null;
      if (session == null) return null;
      return view.Memo("header", `${session.id}:${results.Version()}:${!!props.compact}`, () => {
        const pills = pillNodes(session, !!props.compact);
        return pills.length ? ui.row({ gap: 4, align: "center" }, pills) : null;
      });
    },
  });

  ctx.AddSlot({
    id: "sidebar",
    at: "sidebar.section",
    order: 50,
    render: (view) => {
      const open = Sessions.Open().filter((s) => !s.parentId);
      const key = open.map((s) => `${s.id}:${s.title}`).join("|");
      return view.Memo("sidebar", `${key}:${results.Version()}`, () => {
        const rows = [];
        for (const session of open) {
          const pills = pillNodes(session, true);
          if (!pills.length) continue;
          rows.push(
            ui.row(
              {
                key: session.id,
                gap: 6,
                px: 8,
                h: 26,
                align: "center",
                cursor: "pointer",
                onPress: () => Tabs.Open({ server: session.serverId, sessionId: session.id }),
              },
              [
                ui.text(session.title || session.id, {
                  size: 12,
                  color: "text-muted",
                  noWrap: true,
                  shrink: true,
                  grow: 1,
                }),
                ...pills,
              ]
            )
          );
        }
        if (!rows.length) return null;
        return ui.col({ gap: 2, py: 6 }, [
          ui.text("Shipping", { size: 11, color: "text-weak", px: 8, pb: 2 }),
          ...rows,
        ]);
      });
    },
  });

  ctx.AddCommand({
    id: "recheck",
    title: "PR status: Recheck this session",
    run: () => {
      const session = Sessions.Routed();
      if (session) task.spawn(() => check(session));
    },
  });
});
