import assert from "node:assert/strict";
import test from "node:test";
import { review } from "./review.mjs";

test("a Jev review keeps local identities and hard failures separate from the model's advice", async () => {
  const report = {
    healthy: false,
    hosts: {
      nas: {
        issues: ["private mount"],
        log_history: [
          { start: 1700000000, kernel_disk_errors: 3, smartd_warnings: 1, partial: true },
        ],
        disks: [
          {
            serial: "secret-a",
            issues: ["SMART failed"],
            history: [{ crc: 17 }, { crc: 17 }, { crc: null }],
          },
          { serial: "secret-b", issues: [], history: [{ crc: 19 }, { crc: 17 }] },
        ],
      },
    },
  };
  const result = await review(report, async (payload) => {
    assert.doesNotMatch(JSON.stringify(payload), /secret-|private mount/);
    assert.deepEqual(payload.state.hosts[0].log_history, report.hosts.nas.log_history);
    assert.ok(!Object.hasOwn(payload.questions.disk0.criteria, "link"));
    assert.ok(Object.hasOwn(payload.questions.disk1.criteria, "link"));
    return {
      model: "example",
      answers: { disk1: { choice: "link" }, disk0: { choice: "routine" } },
    };
  });
  assert.equal(result.healthy, false);
  assert.deepEqual(result.hosts[0].issues, ["private mount"]);
  assert.deepEqual(
    result.disks.map((d) => [d.serial, d.review, d.issues]),
    [
      ["secret-a", "routine", ["SMART failed"]],
      ["secret-b", "link", []],
    ]
  );
  await assert.rejects(
    review(report, async () => ({ model: "example", answers: { disk0: { choice: "routine" } } })),
    /Incomplete/
  );
});
