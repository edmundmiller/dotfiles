import assert from "node:assert/strict";
import test from "node:test";
import { summarize } from "../scripts/sweep-metrics.mjs";

const base = { run: "today", at: "2027-01-02T14:00:00Z" };
const id = "T-00000000-0000-0000-0000-000000000001";
const other = "T-00000000-0000-0000-0000-000000000002";

test("shortcut trends count thread/route pairs and exclude incomplete scans", () => {
  const cases = [
    { id, route: "mac", message: "private" },
    { id, route: "mac" },
    { id, route: "reuse" },
    { id: other, route: "mac" },
  ];
  const run = (monitor) => summarize(base, new Set(), null, [], monitor);
  const result = run({ cases, failed: [] });
  assert.equal(result.access_shortcuts, 3);
  assert.deepEqual(
    result.threads.map((t) => t.access_shortcuts),
    [2, 1]
  );
  assert.ok(!JSON.stringify(result).includes("private"));
  assert.equal(run({ cases, failed: [other] }).access_shortcuts, null);
  assert.equal(run(null).access_shortcuts, null);
  assert.equal(run({ cases: [], failed: [] }).access_shortcuts, 0);
});

test("count decisions once, carry original wait, attribute corrections to discovery run", () => {
  const ask = { v: 1, case: `today/${id}`, action: "ask", needsSince: "2027-01-01T10:30:00Z" };
  const correction = { v: 1, case: `before/${other}`, observedRun: "today", label: "override" };
  const stats = summarize(
    base,
    new Set([id]),
    new Set(),
    [
      ask,
      ask,
      correction,
      correction,
      { ...correction, case: `before/${id}`, observedRun: "before" },
      { v: 1, case: `today/${other}`, action: "ship", template: "rebase" },
    ],
    null
  );
  assert.equal(stats.reviewed, 2);
  assert.equal(stats.overrides, 1);
  assert.equal(stats.needs_me, 1);
  assert.equal(stats.oldest_hours, 27.5);
  assert.equal(stats.ship_then_archive, 1);
  assert.equal(stats.archive, 0);
  assert.equal(stats.rebase, 1);
});
