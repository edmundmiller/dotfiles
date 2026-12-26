import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import test from "node:test";
import { Effect, FileSystem } from "effect";
import { NodeServices } from "@effect/platform-node";
import { inventory, recheck } from "../.agents/skills/triaging-amp-threads/scripts/triage.mjs";
import { assess, review } from "../.agents/skills/triaging-amp-threads/scripts/review.mjs";

test("done requires valid confidence for the ending and each intent", async () => {
  const messages = [
    { role: "user", content: [{ type: "text", text: "Check CI" }] },
    {
      role: "assistant",
      content: [{ type: "text", text: "CI passed" }],
      state: { stopReason: "end_turn" },
    },
  ];
  for (const [done, resolved, expected] of [
    [undefined, 1, false],
    [Infinity, 1, false],
    [1, "0.9", false],
    [1, 1.1, false],
    [0.7, 0.7, true],
  ]) {
    const ai = {
      generate: async () => ({ m0: ["Check CI"] }),
      decide: async () => ({
        answers: {
          ending: { choice: "done", probabilities: { done } },
          i0: { choice: "resolved", probabilities: { resolved } },
        },
      }),
    };
    const result = await Effect.runPromise(assess(ai, { messages }, { extract: 0, jev: 0 }));
    assert.equal(result.label === "done", expected, `${done}, ${resolved}`);
  }
});

test("resume ignores a truncated cache entry and preserves the last report on interruption", async (t) => {
  mkdirSync(".amp/in/orb-backup", { recursive: true });
  const dir = mkdtempSync(".amp/in/orb-backup/triage-");
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const row = { id: "T-00000000-0000-0000-0000-000000000001", updatedAt: "2026-01-01T00:00:00Z" };
  const snapshot = { started: "2026-01-02T00:00:00Z", rows: [row] };
  writeFileSync(`${dir}/snapshot.json`, JSON.stringify(snapshot));
  writeFileSync(`${dir}/${row.id}.json`, '{"id":');
  const previous = '{"remaining":1}';
  writeFileSync(`${dir}/report.json`, previous);
  const run = () =>
    review({}, dir, 1, () =>
      Effect.succeed({
        ...row,
        creatorUserID: "me",
        messages: [],
        meta: { lastKnownAgentState: { state: "working" } },
      })
    );
  const interruptReport = Effect.updateService(FileSystem.FileSystem, (fs) => ({
    ...fs,
    writeFileString: (path, data) =>
      data.includes('"remaining"')
        ? fs.writeFileString(path, data.slice(0, 4)).pipe(Effect.andThen(Effect.interrupt))
        : fs.writeFileString(path, data),
  }));
  await assert.rejects(
    Effect.runPromise(run().pipe(interruptReport, Effect.provide(NodeServices.layer)))
  );
  assert.equal(readFileSync(`${dir}/report.json`, "utf8"), previous);
  assert.equal(JSON.parse(readFileSync(`${dir}/${row.id}.json`, "utf8")).reason, "working");
  await Effect.runPromise(run().pipe(Effect.provide(NodeServices.layer)));
  const report = JSON.parse(readFileSync(`${dir}/report.json`, "utf8"));
  assert.equal(report.remaining, 0);
  assert.deepEqual(report.counts, { skipped: 1 });
});

test("a split day keeps the unseen threads and removes duplicate hits", async () => {
  const page = Array.from({ length: 100 }, (_, id) => ({ id, updatedAt: "2026-01-02T12:00:00Z" }));
  const rows = await Effect.runPromise(
    inventory(Infinity, (filter) =>
      Effect.succeed(
        {
          "": page,
          "after:2026-01-02 before:2026-01-03": [page[99], { id: 100 }],
          "before:2026-01-02": [{ id: 101 }],
        }[filter]
      )
    )
  );
  assert.deepEqual(
    rows.map((r) => r.id),
    Array.from({ length: 102 }, (_, i) => i)
  );
  await assert.rejects(
    Effect.runPromise(inventory(Infinity, () => Effect.succeed(page))),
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
  const result = await Effect.runPromise(assess(ai, { messages }, { extract: 0, jev: 0 }));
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
    endingProbability: 0.95,
    intents: [{ resolved: true, probability: 0.9 }],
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
    const fake = (op, id) =>
      Effect.sync(() => {
        if (op === "search") return [row];
        if (op === "export") return live;
        if (op === "archive") archived.push([id, state, live.updatedAt]);
      });
    const check = (candidate = row) => Effect.runPromise(recheck(candidate, started, fake));
    if (state === "idle") {
      assert.equal(await check({ ...row, endingProbability: undefined }), "ineligible");
      const messages = live.messages;
      delete live.messages;
      assert.equal(await check(), "invalid export");
      live.messages = messages;
    }
    await check();
    await check({ ...row, intents: [{ resolved: false, probability: 0.9 }] });
    live.meta.statusMessage = { waitingOnInput: true };
    await check();
    live.meta.statusMessage = {};
    live.updatedAt = "2026-01-02T12:00:01Z";
    await check();
  }
  assert.deepEqual(archived, [[row.id, "idle", row.updatedAt]]);
});
