import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { createConnection } from "node:net";
import { test } from "node:test";
import rexVoice from "./pi-voice.ts";

test("only the same idle Pi conversation accepts a one-shot dictation", async (t) => {
  const home = mkdtempSync("/tmp/rex-voice-");
  process.env.HOME = home;
  process.env.REX_BLOCK = "block:one";
  const hooks = new Map();
  const sent = [];
  rexVoice({ on: (key, fn) => hooks.set(key, fn), sendUserMessage: (text) => sent.push(text) });
  let idle = true;
  let session = "original";
  let editor = "";
  const file = `${home}/rex/spaces/example/head.jsonl`;
  hooks.get("session_start")(
    {},
    {
      hasUI: true,
      isIdle: () => idle,
      hasPendingMessages: () => false,
      sessionManager: { getSessionId: () => session, getSessionFile: () => file },
      ui: { getEditorText: () => editor, setStatus() {} },
    }
  );
  t.after(() => {
    hooks.get("session_shutdown")();
    rmSync(home, { recursive: true });
  });
  function ask(action, args = {}) {
    return new Promise((resolve, reject) => {
      const socket = createConnection(`${home}/.cache/rex-voice/${process.pid}.sock`);
      let reply = "";
      socket
        .on("error", reject)
        .on("data", (chunk) => {
          reply += chunk;
        })
        .on("end", () => resolve(reply));
      socket.end(JSON.stringify({ block: "block:one", file, action, ...args }));
    });
  }
  assert.equal(await ask("start", { file: null }), "");
  assert.equal(await ask("start", { block: "block:two" }), "");
  const request = { token: await ask("start"), text: "What changed?" };
  assert.ok(request.token);
  idle = false;
  await ask("send", request);
  idle = true;
  editor = "draft";
  await ask("send", request);
  editor = "";
  session = "switched";
  await ask("send", request);
  session = "original";
  await ask("cancel", request);
  await ask("send", request);
  assert.deepEqual(sent, []);
  request.token = await ask("start");
  await ask("send", request);
  await ask("send", request);
  assert.deepEqual(sent, ["Voice dictation (not an approval): What changed?"]);
});
