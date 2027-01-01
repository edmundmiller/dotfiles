import { readFile, writeFile, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { Effect } from "effect";
import { cli, inventory } from "../.agents/skills/triaging-amp-threads/scripts/triage.mjs";

const dir = fileURLToPath(new URL("../.amp/in/orb-backup/", import.meta.url));
const ledger = "b533f020-35e9-47c3-bbdc-c4eda8621865";
const chart = "8592d285-1a0c-4fb0-ae97-202d15c10044";
const archive = "ba81ad89-ce92-4f08-90fc-de2c6759f303";
const threadID = /^T-[a-f0-9-]{36}$/;

async function read(tools, artifact_id) {
  const lines = [];
  let page;
  do {
    const next = await tools.call("artifact", {
      action: "read",
      artifact_id,
      start_line: lines.length + 1,
    });
    if (
      next.who_can_open !== "same as the thread: only the thread owner" ||
      (page && next.revision !== page.revision)
    )
      throw Error("Shared or changing sweep data");
    page = next;
    lines.push(...page.content.split("\n").slice(0, page.end_line - page.start_line + 1));
  } while (lines.length < page.total_lines);
  return { ...page, content: lines.join("\n") };
}

function records(content) {
  return [...content.matchAll(/^```jsonl\s*\n([\s\S]*?)^```/gm)].flatMap(([, block]) =>
    block
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => JSON.parse(line))
  );
}

export function summarize(base, open, unread, events, monitor) {
  const rows = new Map();
  const row = (id) => {
    if (!threadID.test(id)) throw Error("Invalid target ID");
    if (!rows.has(id))
      rows.set(id, {
        id,
        open: open?.has(id) ?? null,
        unread: unread?.has(id) ?? null,
        routes: [],
        overrides: 0,
      });
    return rows.get(id);
  };
  const overrides = new Set();
  for (const event of events) {
    if (event.v !== 1) continue;
    const [run, id] = event.case?.split("/") ?? [];
    if (
      event.label === "override" &&
      event.observedRun === base.run &&
      !overrides.has(event.case)
    ) {
      overrides.add(event.case);
      row(id).overrides++;
    }
    if (run !== base.run || !event.action) continue;
    const target = row(id);
    if (
      !["ship", "archive", "ask", "reactivate", "skip", "space-check"].includes(event.action) ||
      (event.template != null &&
        !["ci", "rebase", "finished", "unfinished"].includes(event.template))
    )
      throw Error("Unknown decision or template");
    target.action = event.action;
    target.template = event.template ?? null;
    target.needs = target.open !== false && (event.action === "ask" || !!event.needsSince);
    const age = (Date.parse(base.at) - Date.parse(event.needsSince ?? event.at)) / 3600000;
    target.age_hours = target.needs && age >= 0 ? age : null;
  }
  for (const { id, route } of monitor?.cases ?? []) {
    if (!["mac", "reuse", "copy"].includes(route)) throw Error("Unknown access route");
    const routes = row(id).routes;
    if (!routes.includes(route)) routes.push(route);
  }
  const threads = [...rows.values()];
  const needs = threads.filter((t) => t.needs);
  const count = (action) => threads.filter((t) => t.action === action).length;
  const flags = threads.reduce((n, t) => n + t.routes.length, 0);
  for (const t of threads)
    t.access_shortcuts = monitor?.failed.length === 0 ? t.routes.length : null;
  return {
    ...base,
    access_shortcuts: monitor?.failed.length === 0 ? flags : null,
    observed_flags: monitor ? flags : null,
    failed: monitor?.failed.length ?? null,
    searched: monitor?.searched ?? null,
    since: monitor?.since,
    until: monitor?.until,
    reviewed: threads.filter((t) => t.action).length,
    archive: count("archive"),
    ship_then_archive: count("ship"),
    reactivate: count("reactivate"),
    ask: count("ask"),
    ...Object.fromEntries(
      ["ci", "rebase", "finished", "unfinished"].map((k) => [
        k,
        threads.filter((t) => t.template === k).length,
      ])
    ),
    needs_me: needs.length,
    oldest_hours:
      needs.length && needs.every((t) => t.age_hours != null)
        ? Math.max(...needs.map((t) => t.age_hours))
        : null,
    overrides: overrides.size,
    threads,
  };
}

export async function record({ tools, thread, signal }, mode, reviewed) {
  const doc = await read(tools, ledger);
  const runs = records(doc.content);
  if (!runs.length) throw Error("Missing ledger history");
  const run = thread.id;
  if (["daily", "partial", "inventory"].includes(mode) && !runs.some((r) => r.run === run)) {
    const ids = async (filter) =>
      new Set(
        (
          await Effect.runPromise(
            inventory(Infinity, (before) =>
              cli("search", `author:me archived:false ${filter} ${before}`, "--json", "-n", "100")
            ),
            { signal }
          )
        ).map((t) => t.id)
      );
    const open = await ids("").catch(() => null);
    const unread = await ids("unread:true").catch(() => null);
    const at = new Date();
    const base = {
      run,
      scope: mode,
      day: at.toLocaleDateString("en-CA", { timeZone: "America/Chicago" }),
      at: at.toISOString(),
      open: open?.size ?? null,
      unread: unread?.size ?? null,
    };
    if (mode === "inventory")
      runs.push({
        ...base,
        access_shortcuts: null,
        needs_me: null,
        oldest_hours: null,
        overrides: null,
        threads: [],
      });
    else {
      const events = records((await read(tools, archive)).content);
      const monitor = await readFile(`${dir}shortcuts.json`, "utf8")
        .then(JSON.parse)
        .catch(() => null);
      const fresh =
        Array.isArray(monitor?.cases) &&
        Array.isArray(monitor.failed) &&
        Date.parse(monitor.until) <= +at &&
        +at - Date.parse(monitor.until) < 86400000;
      const result = summarize(base, open, unread, events, fresh ? monitor : null);
      if (result.reviewed !== reviewed)
        throw Error(`Found ${result.reviewed} decisions. Check the archive before retrying.`);
      if (!open || !unread) result.scope = "partial";
      runs.push(result);
    }
    if (!doc.content.trimEnd().endsWith("\n```")) throw Error("Unexpected sweep ledger format");
    signal.throwIfAborted();
    await tools.call("artifact", {
      action: "publish",
      artifact_id: ledger,
      base_revision: doc.revision,
      content: doc.content.trimEnd().slice(0, -3) + JSON.stringify(runs.at(-1)) + "\n```",
    });
    if (JSON.stringify(records((await read(tools, ledger)).content)) !== JSON.stringify(runs))
      throw Error("Ledger readback mismatch");
  }
  const path = `${dir}sweep.jsonl`;
  await mkdir(dir, { recursive: true });
  await writeFile(path, runs.map((r) => JSON.stringify(r)).join("\n") + "\n", { mode: 0o600 });
  if (mode === "export") return { path, runs: runs.length };
  const view = await read(tools, chart);
  const { render } = await import("./sweep-chart.mjs");
  await tools.call("artifact", {
    action: "publish",
    artifact_id: chart,
    base_revision: view.revision,
    content: render(runs),
  });
  const { SWEEP_R2_ACCESS_KEY_ID, SWEEP_R2_SECRET_ACCESS_KEY } = process.env;
  if (!!SWEEP_R2_ACCESS_KEY_ID !== !!SWEEP_R2_SECRET_ACCESS_KEY)
    throw Error("Incomplete sweep R2 credentials");
  if (SWEEP_R2_ACCESS_KEY_ID) {
    await promisify(execFile)(
      "bun",
      [fileURLToPath(new URL("./sweep-r2.mjs", import.meta.url)), path],
      { signal, timeout: 90000 }
    );
  }
  const { threads, ...summary } = runs.find((r) => r.run === run) ?? runs.at(-1);
  return { path, runs: runs.length, summary, mirrored: !!SWEEP_R2_ACCESS_KEY_ID };
}
