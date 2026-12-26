import { execFile } from "node:child_process";
import { Console, DateTime, Effect, FileSystem } from "effect";
import { NodeRuntime, NodeServices } from "@effect/platform-node";
import { resolve } from "node:path";
import { parseArgs, promisify } from "node:util";

const exec = promisify(execFile);
export const cli = (...args) =>
  Effect.tryPromise(async (signal) => {
    const { stdout } = await exec("amp", ["threads", ...args], {
      signal,
      maxBuffer: 128 * 1024 * 1024,
    });
    if (args[0] !== "archive") return JSON.parse(stdout);
  }).pipe(Effect.timeout("100 seconds"));

const query = "author:me archived:false";
const search = (filter = "") => cli("search", `${query} ${filter}`, "--json", "-n", "100");

export const inventory = Effect.fn("triage.inventory")(function* (limit, find = search) {
  const seen = new Map();
  let before = "";
  for (;;) {
    const page = yield* find(before);
    for (const row of page) seen.set(row.id, row);
    if (page.length < 100 || seen.size >= limit) break;
    // Search caps pages at 100 and only accepts whole dates. Complete the split day.
    const boundary = page.at(-1);
    const day = boundary.updatedAt.slice(0, 10);
    const next = new Date(Date.parse(day) + 86400000).toISOString().slice(0, 10);
    const window = yield* find(`after:${day} before:${next}`);
    if (
      before === `before:${day}` ||
      window.length >= 100 ||
      !window.some((r) => r.id === boundary.id)
    ) {
      return yield* Effect.fail(new Error(`Cannot guarantee complete search results for ${day}`));
    }
    for (const row of window) seen.set(row.id, row);
    before = `before:${day}`;
  }
  return [...seen.values()].slice(0, limit);
});

export function skip(row, thread, started) {
  if (!Array.isArray(thread?.messages)) return "invalid export";
  const state = thread.meta?.lastKnownAgentState;
  if (row.id !== thread.id || !thread.creatorUserID || thread.meta?.deleted)
    return "invalid export";
  if (
    thread.updatedAt !== row.updatedAt ||
    !(Date.parse(row.updatedAt) <= Date.parse(started)) ||
    (state?.updatedAt && !(Date.parse(state.updatedAt) <= Date.parse(started)))
  )
    return "updated";
  if (
    state?.state === "tool_use" &&
    Array.isArray(thread.messages.at(-1)?.content) &&
    thread.messages
      .at(-1)
      .content.some(
        (b) =>
          b?.name === "ask_user_choice" ||
          (b?.name === "manage_amp" && b.input?.topic === "secrets" && b.input.operation === "set")
      )
  )
    return null;
  if (
    state?.state &&
    !["idle", "error", "awaiting_approval", "awaiting-approval"].includes(state.state)
  )
    return "working";
  return null;
}

export function waiting(thread) {
  return (
    thread.meta?.statusMessage?.waitingOnInput ||
    ["tool_use", "awaiting_approval", "awaiting-approval"].includes(
      thread.meta?.lastKnownAgentState?.state
    )
  );
}

export const confident = (value) => Number.isFinite(value) && value >= 0.7 && value <= 1;

export function complete(row) {
  return (
    confident(row.endingProbability) &&
    Array.isArray(row.intents) &&
    row.intents.length > 0 &&
    row.intents.every((i) => i?.resolved === true && confident(i.probability))
  );
}

const receipt =
  "After a successful push, end your reply with PUSHED followed by the full remote commit SHA.";

export const delivery = Effect.fn("triage.delivery")(function* (thread, run = cli) {
  const text = (m) =>
    m.content
      .filter((b) => b.type === "text")
      .map((b) => b.text)
      .join("\n")
      .split("<suggested-replies>")[0]
      .trim();
  const last = thread.messages.at(-1);
  if (last?.role !== "assistant") return;
  const reply = text(last);
  const request = thread.messages.findLastIndex(
    (m) => m.role === "user" && text(m).includes(receipt)
  );
  if (
    request >= 0 &&
    !thread.messages
      .slice(request + 1)
      .some(
        (m) =>
          m.role === "assistant" &&
          m.state?.stopReason === "end_turn" &&
          /^PUSHED [a-f0-9]{40}$/m.test(text(m))
      )
  )
    return "Ship requested without a confirmed push";

  const local = reply.match(
    /\b(?:ready to (?:ship|push)|not (?:yet )?(?:pushed|shipped|committed)|nothing (?:was |has been )?pushed|(?:haven['’]t|didn['’]t) (?:push(?:ed)?|ship(?:ped)?|commit(?:ted)?)|unpushed(?!-)|unshipped(?!-)|local only|no push yet|still local|committed locally|changes (?:are|remain) local|local and uncommitted)\b/i
  );
  if (local) return `Final reply: ${local[0]}`;
  if (reply.includes("amp-changes:commit/")) return "Final reply links a local commit";
  const edit = thread.messages.findLastIndex((m) =>
    m.content.some(
      (b) =>
        b.type === "tool_result" &&
        b.run?.status === "done" &&
        b.run.result?.files?.some?.(
          (f) => f.uri?.startsWith("file://") && !/\/(?:\.amp\/in|tmp)\//.test(f.uri)
        )
    )
  );
  if (
    edit < 0 &&
    !/\b(?:implemented|fixed|updated|added|changed)\b[^.\n]{0,80}(?:file:\/\/|`[^`]+\.\w+`)/i.test(
      reply
    )
  )
    return;
  if (
    thread.messages
      .slice(edit < 0 ? -1 : edit + 1)
      .some(
        (m) =>
          m.role === "assistant" &&
          /\b(?:pushed|shipped|merged)\b|\/(?:commit|pull|merge_requests)\/|temporary .* was removed/i.test(
            text(m)
          )
      )
  )
    return;
  const matches = yield* run("search", `${query} id:${thread.id} commit:false pr:false`, "--json");
  if (matches.some((m) => m.id === thread.id && m.updatedAt === thread.updatedAt))
    return "File edits succeeded; Amp links no commit or PR";
});

export const recheck = Effect.fn("triage.recheck")(function* (row, started, run = cli, tools) {
  if (
    row.label !== (tools ? "unshipped" : "done") ||
    (tools ? !row.intents?.length : !complete(row)) ||
    row.mode === "project-puck" ||
    !/^T-[\da-f-]{36}$/.test(row.id)
  )
    return "ineligible";
  const matches = yield* run("search", `${query} id:${row.id}`, "--json");
  if (
    !Array.isArray(matches) ||
    matches.length !== 1 ||
    matches[0]?.id !== row.id ||
    matches[0].updatedAt !== row.updatedAt
  )
    return "changed or archived";
  const live = yield* run("export", row.id);
  const reason = skip(row, live, started);
  if (reason) return reason;
  if (
    live.creatorUserID !== row.owner ||
    !live.agentMode ||
    live.agentMode !== row.mode ||
    waiting(live) ||
    live.meta?.lastKnownAgentState?.state !== "idle" ||
    live.messages.at(-1)?.state?.stopReason !== "end_turn"
  )
    return "unsafe ending";
  const evidence = yield* delivery(live, run);
  if (tools) {
    if (
      !evidence ||
      evidence !== row.delivery ||
      evidence.startsWith("Ship requested") ||
      row.ending === "waiting" ||
      row.ending === "hub"
    )
      return "check delivery manually";
    yield* Effect.tryPromise(() =>
      tools.call("send_thread_message", { thread: row.id, prompt: "ship", message: receipt })
    );
    return "ship requested; awaiting push";
  }
  if (evidence) return "unshipped";
  yield* run("archive", row.id);
  return "archived";
});

export const main = Effect.fn("triage.main")(function* (args, tools) {
  const fs = yield* FileSystem.FileSystem;
  const {
    values: { limit, archive, ship },
  } = parseArgs({
    args,
    options: { limit: { type: "string" }, archive: { type: "string" }, ship: { type: "string" } },
  });
  if (ship !== undefined || archive !== undefined) {
    if (limit !== undefined || (ship !== undefined && archive !== undefined))
      throw new Error("Choose one mode");
    if (ship !== undefined && !tools)
      throw new Error(
        "Run --ship through the connected triage_threads plugin for built-in prompt access"
      );
    const report = ship ?? archive;
    const { started, rows, remaining } = JSON.parse(yield* fs.readFileString(report));
    if (remaining !== 0) throw new Error("Finish the snapshot before acting");
    const outcomes = [];
    for (const row of rows.filter((r) => r.label === (ship ? "unshipped" : "done"))) {
      const result = yield* recheck(row, started, cli, ship ? tools : undefined).pipe(
        Effect.catch(() => Effect.succeed("unknown: check live thread before retrying"))
      );
      yield* fs.writeFileString(`${report}.log`, `${row.id} ${result}\n`, {
        flag: "a",
        mode: 0o600,
      });
      outcomes.push(`${row.id} ${result}`);
    }
    return outcomes.join("\n");
  } else {
    if (limit !== undefined && !/^[1-9]\d*$/.test(limit))
      throw new Error("Expected a positive --limit");
    const started = DateTime.formatIso(yield* DateTime.now);
    const rows = yield* inventory(limit ? Number(limit) : Infinity);
    const base = resolve(".amp/in/orb-backup");
    yield* fs.makeDirectory(base, { recursive: true });
    const dir = yield* fs.makeTempDirectory({ directory: base, prefix: "triage-" });
    yield* fs.writeFileString(`${dir}/snapshot.json`, JSON.stringify({ started, rows }));
    return dir;
  }
});

if (import.meta.main)
  NodeRuntime.runMain(
    main(process.argv.slice(2)).pipe(
      Effect.flatMap((result) => Console.log(result)),
      Effect.provide(NodeServices.layer)
    )
  );
