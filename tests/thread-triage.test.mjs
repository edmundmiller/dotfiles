import assert from "node:assert/strict";
import test from "node:test";
import { inventory, recheck } from "../.agents/skills/triaging-amp-threads/scripts/triage.mjs";
import { assess } from "../.amp/plugins/thread-triage.js";

test("a split day keeps the unseen threads and removes duplicate hits", async () => {
  const page = Array.from({ length: 100 }, (_, id) => ({ id, updatedAt: "2026-01-02T12:00:00Z" }));
  const rows = await inventory(
    Infinity,
    async (filter) =>
      ({
        "": page,
        "after:2026-01-02 before:2026-01-03": [page[99], { id: 100 }],
        "before:2026-01-02": [{ id: 101 }],
      })[filter]
  );
  assert.deepEqual(
    rows.map((r) => r.id),
    Array.from({ length: 102 }, (_, i) => i)
  );
  await assert.rejects(
    inventory(Infinity, async () => page),
    /complete search/
  );
});

test("an earlier open request vetoes a done ending even across Jev batches", async () => {
  const requests = Array.from({ length: 20 }, (_, i) => `review file ${i}`);
  const ai = {
    generate: async () => ({ m0: requests, m2: ["send summary"] }),
    decide: async ({ state, questions }) => {
      assert.equal(state.firstPrompt, requests.join(", "));
      assert.equal(state.lastReply, "Summary sent");
      assert.ok(Object.keys(questions).length <= 20);
      const answers = { ending: { choice: "done", probabilities: { done: 1 } } };
      for (const [key, q] of Object.entries(questions)) {
        if (key === "ending") continue;
        const open = q.instructions.endsWith("review file 19");
        answers[key] = {
          choice: open ? "open" : "resolved",
          probabilities: { resolved: open ? 0 : 1 },
        };
      }
      return { answers, model: "jev-test" };
    },
  };
  const messages = [requests.join(", "), "Reviewed files 0–18", "Send summary", "Summary sent"].map(
    (text, i) => ({
      role: i % 2 ? "assistant" : "user",
      state: { stopReason: "end_turn" },
      content: [{ type: "text", text }],
    })
  );
  const result = await assess(ai, { messages }, { extract: 0, jev: 0 });
  assert.equal(result.label, "abandoned");
  assert.deepEqual(result.unresolved, ["review file 19"]);
});

test("only an unchanged idle owned completion reaches archive", async () => {
  const started = "2026-01-02T12:00:00Z";
  const row = {
    id: "T-00000000-0000-0000-0000-000000000001",
    updatedAt: "2026-01-01T12:00:00Z",
    mode: "puck",
    owner: "me",
    label: "done",
    intents: [{ resolved: true }],
  };
  const archived = [];
  for (const state of [
    "working",
    "streaming",
    "running_tools",
    "tool_use",
    "unknown",
    undefined,
    "idle",
  ]) {
    const live = {
      ...row,
      creatorUserID: "me",
      agentMode: "puck",
      meta: { lastKnownAgentState: { state } },
      messages: [{ content: [], state: { stopReason: "end_turn" } }],
    };
    const fake = async (op, id) => {
      if (op === "search") return [row];
      if (op === "export") return live;
      if (op === "archive") archived.push([id, state, live.updatedAt]);
    };
    await recheck(row, started, fake);
    await recheck({ ...row, intents: [{ resolved: false }] }, started, fake);
    live.meta.statusMessage = { waitingOnInput: true };
    await recheck(row, started, fake);
    live.meta.statusMessage = {};
    live.updatedAt = "2026-01-02T12:00:01Z";
    await recheck(row, started, fake);
  }
  assert.deepEqual(archived, [[row.id, "idle", row.updatedAt]]);
});
