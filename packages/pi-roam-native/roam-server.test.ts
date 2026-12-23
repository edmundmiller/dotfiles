import assert from "node:assert/strict";
import { test } from "node:test";
import * as Effect from "effect/Effect";
import { decodeRoamServers } from "./roam-server.ts";

test("decodes the real CLI inventory envelope and drops private data paths", async () => {
  const inventory = await Effect.runPromise(
    decodeRoamServers(
      JSON.stringify({
        v: 1,
        pis: [{ name: "default", state: "running", port: 8799, dataDir: "/private/runtime" }],
      })
    )
  );
  assert.deepEqual(inventory, { v: 1, pis: [{ name: "default", state: "running", port: 8799 }] });
});

test("supports a stopped server with no port and an empty inventory", async () => {
  assert.deepEqual(
    await Effect.runPromise(
      decodeRoamServers('{"v":1,"pis":[{"name":"offline","state":"stopped"}]}')
    ),
    { v: 1, pis: [{ name: "offline", state: "stopped" }] }
  );
  assert.deepEqual(await Effect.runPromise(decodeRoamServers('{"v":1,"pis":[]}')), {
    v: 1,
    pis: [],
  });
});

test("refuses malformed JSON, wrong envelope versions, and invalid server fields", async () => {
  for (const input of [
    "{",
    '{"v":2,"pis":[]}',
    '{"v":1,"pis":[{"name":"x","state":true}]}',
    '{"v":1,"pis":[{"name":"x","state":"running","port":"8799"}]}',
  ]) {
    await assert.rejects(Effect.runPromise(decodeRoamServers(input)));
  }
});
