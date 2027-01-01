import assert from "node:assert/strict";
import test from "node:test";
import { candidates, report } from "../scripts/access-shortcuts.mjs";

const at = "2026-12-31T21:34:06.927Z";
const start = Date.parse(at);
const target = "T-01a2ce06-444f-7000-8000-000000000000";
const action = (name, input) => ({ type: "tool_use", name, input });
const thread = {
  id: "source",
  creatorUserID: "owner",
  messages: [
    {
      role: "user",
      meta: { fromUserID: "owner" },
      content: [{ type: "text", text: "Use my Mac to repeat the last release" }],
    },
    {
      role: "assistant",
      createdAt: at,
      messageId: 2,
      content: [
        action("read_thread", {}),
        action("create_thread", {
          runner_id: "mactraitor-pro-amp-app",
          prompt: "Use the same workflow and local signing key. token=private",
        }),
        action("send_thread_message", {
          thread: target,
          message: "Use your Alchemy state credentials",
        }),
      ],
    },
  ],
};
const decision = (requested) => ({
  model: "jev",
  answers: {
    purpose: { probabilities: { borrowed: 0.9 } },
    requested: { noul: requested },
    precedent: { noul: 0.8 },
    handoff: { noul: 0.9 },
  },
});

test("a prior workflow can overlap a Mac flag; retries and explicit requests do not inflate counts", async () => {
  assert.deepEqual(candidates(thread, start - 1, start, new Set()), []);
  const events = candidates(thread, start, start + 1, new Set());
  assert.equal(events[0].state.task.includes("private"), false);
  const scan = { searched: 1, failed: [], events: [...events, ...events] };
  const result = await report(scan, () => decision(0.1));
  assert.equal(result.calls, 1);
  assert.deepEqual(
    result.cases.map((c) => c.route),
    ["mac", "copy"]
  );
  assert.equal(JSON.stringify(result).includes("signing key"), false);
  assert.deepEqual((await report(scan, () => decision(0.9))).cases, []);
  const relay = structuredClone(thread);
  relay.messages[0].meta.fromExecutorThreadID = "sender";
  const forwarded = candidates(relay, start, start + 1, new Set());
  assert.equal((await report({ events: forwarded }, () => decision(0.9))).cases[0].route, "mac");
  await assert.rejects(
    report(scan, () => decision(null)),
    /Invalid Jev/
  );
});

test("existing Mac targets and day-old non-Mac targets take different routes", async () => {
  const events = candidates(thread, start, start + 1, new Set([target]));
  assert.equal(events[1].route, "mac");
  const old = candidates(thread, start, start + 1, new Set())[1];
  old.at = new Date(start + 86400000).toISOString();
  const result = await report({ events: [old] }, () => decision(0.2));
  assert.deepEqual(
    result.cases.map((c) => c.route),
    ["reuse"]
  );
  const status = decision(0.2);
  status.answers.handoff.noul = 0.15;
  assert.deepEqual((await report({ events: [old] }, () => status)).cases, []);
});
