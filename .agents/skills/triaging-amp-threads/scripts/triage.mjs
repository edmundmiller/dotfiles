import { execFile } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { resolve } from "node:path";
import { parseArgs, promisify } from "node:util";

export async function cli(...args) {
  const { stdout } = await promisify(execFile)("amp", ["threads", ...args], {
    timeout: 100_000,
    maxBuffer: 128 * 1024 * 1024,
  });
  if (args[0] !== "archive") return JSON.parse(stdout);
}

const query = "author:me archived:false";
const search = (filter = "") => cli("search", `${query} ${filter}`, "--json", "-n", "100");

export async function inventory(limit, find = search) {
  const seen = new Map();
  let before = "";
  for (;;) {
    const page = await find(before);
    for (const row of page) seen.set(row.id, row);
    if (page.length < 100 || seen.size >= limit) break;
    // Search caps pages at 100 and only accepts whole dates. Complete the split day.
    const boundary = page.at(-1);
    const day = boundary.updatedAt.slice(0, 10);
    const next = new Date(Date.parse(day) + 86400000).toISOString().slice(0, 10);
    const window = await find(`after:${day} before:${next}`);
    if (
      before === `before:${day}` ||
      window.length >= 100 ||
      !window.some((r) => r.id === boundary.id)
    ) {
      throw new Error(`Cannot guarantee complete search results for ${day}`);
    }
    for (const row of window) seen.set(row.id, row);
    before = `before:${day}`;
  }
  return [...seen.values()].slice(0, limit);
}

export function skip(row, thread, started) {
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
    thread.messages
      .at(-1)
      ?.content.some(
        (b) =>
          b.name === "ask_user_choice" ||
          (b.name === "manage_amp" && b.input?.topic === "secrets" && b.input.operation === "set")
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

export async function recheck(row, started, run = cli) {
  if (
    row.label !== "done" ||
    !row.intents?.length ||
    !row.intents.every((i) => i.resolved === true) ||
    row.mode === "project-puck" ||
    !/^T-[\da-f-]{36}$/.test(row.id)
  )
    return "ineligible";
  const matches = await run("search", `${query} id:${row.id}`, "--json");
  if (matches.length !== 1 || matches[0].id !== row.id || matches[0].updatedAt !== row.updatedAt)
    return "changed or archived";
  const live = await run("export", row.id);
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
  await run("archive", row.id);
  return "archived";
}

if (import.meta.main) {
  const {
    values: { limit, archive },
  } = parseArgs({ options: { limit: { type: "string" }, archive: { type: "string" } } });
  if (archive) {
    if (limit) throw new Error("Use --limit when creating the snapshot");
    const { started, rows, remaining } = JSON.parse(readFileSync(archive, "utf8"));
    if (remaining !== 0) throw new Error("Finish the snapshot before archiving");
    for (const row of rows.filter((r) => r.label === "done")) {
      const result = await recheck(row, started).catch(
        () => "unknown: check live thread before retrying"
      );
      appendFileSync(`${archive}.log`, `${row.id} ${result}\n`, { mode: 0o600 });
      console.log(row.id, result);
    }
  } else {
    if (limit !== undefined && !/^[1-9]\d*$/.test(limit))
      throw new Error("Expected a positive --limit");
    const started = new Date().toISOString();
    const rows = await inventory(limit ? Number(limit) : Infinity);
    const base = resolve(".amp/in/orb-backup");
    mkdirSync(base, { recursive: true });
    const dir = mkdtempSync(`${base}/triage-`);
    writeFileSync(`${dir}/snapshot.json`, JSON.stringify({ started, rows }));
    console.log(dir);
  }
}
