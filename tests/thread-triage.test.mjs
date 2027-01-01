import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import test from "node:test";
import { Effect, FileSystem } from "effect";
import { NodeServices } from "@effect/platform-node";
import {
  inventory,
  recheck,
  delivery,
  main,
} from "../.agents/skills/triaging-amp-threads/scripts/triage.mjs";
import { assess, review } from "../.agents/skills/triaging-amp-threads/scripts/review.mjs";
import { classify } from "../.agents/skills/triaging-amp-threads/scripts/stuck.mjs";

const stuck = {
  thread: "T-00000000-0000-0000-0000-000000000001",
  updatedAt: "2026-12-29T00:00:00Z",
  inactiveBefore: "2026-12-30T00:00:00Z",
  reversible: true,
  ci: "passed",
  pr: "open",
  work: "none",
  base: "behind",
  history: "",
};

test("daily sweep gates shipping before CI and rebase without calling Jev", async () => {
  const route = (facts) =>
    classify({}, { ...stuck, ci: "failed", ...facts }, new Date("2027-01-01T02:00:00Z"));
  for (const facts of [
    { reversible: false },
    { pr: "draft" },
    { pr: "closed" },
    { work: "unknown" },
  ])
    assert.equal((await route(facts)).action, "needs-edmund");
  assert.equal((await route({ ci: "pending" })).action, "skip");
  assert.equal((await route({ updatedAt: "2026-12-30T00:00:01Z" })).action, "skip");
  const failed = await route({});
  assert.equal(failed.send.message, "Fix the failing CI, then ship and confirm CI passes.");
  assert.equal(failed.marker, `nudge:2026-12-31:${stuck.thread}:ci`);
  for (const day of ["2026-12-30", "2026-12-31"])
    assert.equal((await route({ history: `nudge:${day}:${stuck.thread}:ci` })).action, "skip");
  for (const base of ["behind", "conflicts"])
    assert.equal(
      (await route({ ci: "passed", base, history: failed.marker })).send.message,
      "Rebase onto the latest base, then ship."
    );
});

test("daily sweep requires a clear fit and independent evidence before Ship", async () => {
  const route = (choice, probability, noul, facts = {}) =>
    classify(
      {
        decide: async () => ({
          answers: {
            progress: { choice, probabilities: { [choice]: probability } },
            fits: { noul },
          },
        }),
      },
      { ...stuck, base: "current", dialogue: [{ role: "user", text: "Fix the parser" }], ...facts },
      new Date("2027-01-01T14:00:00Z")
    );
  for (const work of ["edits", "unpushed", "unmerged"])
    assert.deepEqual((await route("finished", 0.9, 0.9, { pr: "none", work })).send, {
      thread: stuck.thread,
      prompt: "ship",
      message: "Ship this and confirm delivery.",
    });
  assert.deepEqual((await route("unfinished", 0.9, 0.9)).send, {
    thread: stuck.thread,
    message: "Finish the task and report the result.",
  });
  assert.equal((await route("finished", 0.9, 0.9, { pr: "merged" })).action, "needs-edmund");
  assert.equal((await route("finished", 0.69, 0.9)).action, "needs-edmund");
  assert.equal((await route("unfinished", 0.9, 0.69)).action, "needs-edmund");
});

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

function message(role, text) {
  return { role, content: [{ type: "text", text }], state: { stopReason: "end_turn" } };
}

test("local work is unshipped unless blocked on a decision", async () => {
  const ai = {
    generate: async () => ({ m0: ["fix the parser"] }),
    decide: async () => ({
      answers: {
        ending: { choice: "done", probabilities: { done: 1 } },
        i0: { choice: "resolved", probabilities: { resolved: 1 } },
        delivery: { choice: "unshipped", probabilities: { unshipped: 1 } },
      },
    }),
  };
  const thread = {
    messages: [message("user", "Fix the parser"), message("assistant", "Fixed. Ready to ship.")],
  };
  const review = () => Effect.runPromise(assess(ai, thread, { extract: 0, jev: 0 }));
  const result = await review();
  assert.equal(result.label, "unshipped");
  assert.match(result.delivery, /Ready to ship/);
  thread.meta = { statusMessage: { waitingOnInput: true } };
  assert.equal((await review()).label, "waiting");
  thread.meta = {};
  thread.messages[1] = message(
    "assistant",
    "Pushed. <suggested-replies>Ready to ship</suggested-replies>"
  );
  assert.equal((await review()).label, "done");
});

test("only successful workspace edits without a linked commit or PR count", async () => {
  const run = { status: "done", result: { files: [{ uri: "file:///repo/foo.ts" }] } };
  const thread = {
    id: "test",
    updatedAt: "now",
    messages: [{ content: [{ type: "tool_result", run }] }, message("assistant", "Tests passed.")],
  };
  const unlinked = (_, query) =>
    Effect.succeed(query.includes("commit:false pr:false") ? [thread] : []);
  const check = (find = unlinked) => Effect.runPromise(delivery(thread, find));
  assert.match(await check(), /no commit or PR/);
  assert.equal(await check(() => Effect.succeed([])), undefined);
  run.status = "error";
  assert.equal(await check(), undefined);
  run.status = "done";
  run.result.files[0].uri = "file:///repo/.amp/in/artifacts/test.png";
  assert.equal(await check(), undefined);
});

test("ship shares archive guards, sends the built-in prompt and needs a subsequent push report", async () => {
  const started = "2026-01-02T00:00:00Z";
  const row = {
    id: "T-00000000-0000-0000-0000-000000000001",
    owner: "me",
    mode: "high",
    updatedAt: "2026-01-01T00:00:00Z",
    label: "unshipped",
    endingProbability: 0.95,
    intents: [{ resolved: true, probability: 0.9 }],
    delivery: "Final reply: Not pushed",
  };
  const live = {
    ...row,
    creatorUserID: "me",
    agentMode: "high",
    messages: [message("assistant", "Not pushed yet.")],
    meta: { lastKnownAgentState: { state: "idle" } },
  };
  const writes = [];
  const run = (op) =>
    Effect.sync(() => (op === "search" ? [row] : op === "export" ? live : writes.push(op)));
  const tools = { call: async (name, args) => writes.push({ name, ...args }) };
  await assert.rejects(
    Effect.runPromise(
      main(["--archive", "a", "--ship", "b"], tools).pipe(Effect.provide(NodeServices.layer))
    ),
    /one mode/
  );
  await Effect.runPromise(recheck(row, started, run));
  for (const change of [
    { creatorUserID: "other" },
    { updatedAt: started },
    { meta: { lastKnownAgentState: { state: "working" } } },
    { meta: { ...live.meta, statusMessage: { waitingOnInput: true } } },
  ]) {
    await Effect.runPromise(
      recheck(
        row,
        started,
        (op) => (op === "export" ? Effect.succeed({ ...live, ...change }) : run(op)),
        tools
      )
    );
  }
  assert.deepEqual(writes, []);
  await Effect.runPromise(recheck(row, started, run, tools));
  assert.equal(writes.length, 1);
  assert.equal(writes[0].name, "send_thread_message");
  assert.equal(writes[0].prompt, "ship");
  assert.equal(writes[0].thread, row.id);
  live.messages.push(message("user", writes[0].message), message("assistant", "Push failed."));
  const fresh = { ...row, label: "done", updatedAt: "2026-01-01T13:00:00Z" };
  live.updatedAt = fresh.updatedAt;
  const after = (op) => (op === "search" ? Effect.succeed([fresh]) : run(op));
  assert.equal(await Effect.runPromise(recheck(fresh, started, after)), "unshipped");
  live.messages.push(message("assistant", `PUSHED ${"a".repeat(40)}`));
  assert.equal(await Effect.runPromise(recheck(fresh, started, after)), "archived");
  assert.equal(writes.length, 2);
});
