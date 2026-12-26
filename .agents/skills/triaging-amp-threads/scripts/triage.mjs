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

export const recheck = Effect.fn("triage.recheck")(function* (row, started, run = cli) {
  if (
    row.label !== "done" ||
    !complete(row) ||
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
  yield* run("archive", row.id);
  return "archived";
});

if (import.meta.main) {
  const main = Effect.gen(function* () {
    const fs = yield* FileSystem.FileSystem;
    const {
      values: { limit, archive },
    } = parseArgs({ options: { limit: { type: "string" }, archive: { type: "string" } } });
    if (archive) {
      if (limit) throw new Error("Use --limit when creating the snapshot");
      const { started, rows, remaining } = JSON.parse(yield* fs.readFileString(archive));
      if (remaining !== 0) throw new Error("Finish the snapshot before archiving");
      for (const row of rows.filter((r) => r.label === "done")) {
        const result = yield* recheck(row, started).pipe(
          Effect.catch(() => Effect.succeed("unknown: check live thread before retrying"))
        );
        yield* fs.writeFileString(`${archive}.log`, `${row.id} ${result}\n`, {
          flag: "a",
          mode: 0o600,
        });
        yield* Console.log(row.id, result);
      }
    } else {
      if (limit !== undefined && !/^[1-9]\d*$/.test(limit))
        throw new Error("Expected a positive --limit");
      const started = DateTime.formatIso(yield* DateTime.now);
      const rows = yield* inventory(limit ? Number(limit) : Infinity);
      const base = resolve(".amp/in/orb-backup");
      yield* fs.makeDirectory(base, { recursive: true });
      const dir = yield* fs.makeTempDirectory({ directory: base, prefix: "triage-" });
      yield* fs.writeFileString(`${dir}/snapshot.json`, JSON.stringify({ started, rows }));
      yield* Console.log(dir);
    }
  });
  NodeRuntime.runMain(main.pipe(Effect.provide(NodeServices.layer)));
}
