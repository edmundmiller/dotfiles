import assert from "node:assert/strict";
import test from "node:test";
import { transition } from "./policy.mjs";

test("a failure alerts once and only a successful job recovers it", () => {
  const healthy = transition(null, "replication", "success", 1000).state;
  const failed = transition(healthy, "replication", "fail", 2000);
  assert.equal(failed.notification, "FAILED");
  assert.equal(transition(failed.state, "replication", "fail", 3000).notification, null);
  const started = transition(failed.state, "replication", "start", 4000);
  assert.equal(started.state.incident, true);
  assert.equal(started.notification, null);
  const recovered = transition(started.state, "replication", "success", 5000);
  assert.equal(recovered.notification, "RECOVERED");
  assert.equal(recovered.state.lastSuccess, 5000);
  assert.equal(recovered.state.deadline, 7_205_000);
});

test("missed hourly snapshots alert at the deadline, not before", () => {
  const state = transition(null, "snapshots", "success", 10_000).state;
  assert.equal(transition(state, "snapshots", "timeout", 5_409_999).notification, null);
  const missed = transition(state, "snapshots", "timeout", 5_410_000);
  assert.equal(missed.notification, "MISSED");
  assert.equal(missed.state.lastSuccess, 10_000);
  assert.equal(transition(missed.state, "snapshots", "timeout", 5_500_000).notification, null);
});

test("repeated starts cannot postpone a hung snapshot job", () => {
  const initial = transition(null, "snapshots", "arm", 0).state;
  const started = transition(initial, "snapshots", "start", 1000).state;
  const restarted = transition(started, "snapshots", "start", 800_000).state;
  assert.equal(restarted.deadline, 901_000);
  assert.equal(transition(restarted, "snapshots", "timeout", 901_000).notification, "MISSED");
});

test("daily backups have a separate silence and runtime allowance", () => {
  const armed = transition(null, "restic", "arm", 1000).state;
  assert.equal(armed.lastSuccess, null);
  assert.equal(armed.deadline, 108_001_000);
  assert.deepEqual(transition(armed, "restic", "arm", 10_000).state, armed);
  const started = transition(armed, "restic", "start", 50_000).state;
  assert.equal(started.deadline, 21_650_000);
  assert.equal(transition(started, "restic", "success", 60_000).state.deadline, 108_060_000);
});
