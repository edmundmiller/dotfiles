import { expect, test } from "bun:test";
import { checkBash, checkSdk, created, type Owned } from "./guard.js";

const MINE = "session:01a2-mine";
const HOST = "session:01a2-host";
const owned = (): Owned => ({ sessions: new Set([MINE]), windows: new Set(["window:tab-mine"]) });
const blocked = (command: string) => checkBash(command, owned(), HOST)?.block === true;

test("blocks every rename spelling, wherever rex appears in the command", () => {
  for (const command of [
    "rex session rename fix-login",
    "rex rename fix-login",
    "rex window rename window:tab-mine Review",
    "rex block rename block:abc Logs",
    "rex -S devbox session rename x",
    "cd /tmp && rex --timeout 5s window rename w x",
    "FOO=1 rex session rename x",
    "rex do session.set_label label=x",
    "rex api call session.set_window_label window_id=w label=x",
    "rex do -e 'rex.session.set_block_label{label=\"x\"}'",
  ]) {
    expect({ command, blocked: blocked(command) }).toEqual({ command, blocked: true });
  }
});

test("allows killing and closing only what this Pi created, by literal ID", () => {
  for (const command of [
    `rex kill ${MINE}`,
    `rex session kill ${MINE} && echo done`,
    "rex window close window:tab-mine",
    `rex window close -s ${MINE} window:someone-else`,
    "rex block close block:abc",
    "rex run --wait -- make test",
    "grep -n 'rex kill' docs/*.md",
  ]) {
    expect({ command, blocked: blocked(command) }).toEqual({ command, blocked: false });
  }
  for (const command of [
    "rex kill session:user-work",
    `rex kill ${MINE} session:user-work`,
    "rex kill work",
    'rex kill "$s"',
    "rex kill $(rex ls --json | jq -r '.[0].id')",
    "rex ls -q | xargs rex kill",
    `rex kill ${HOST}`,
    "rex window close window:user-tab",
    "rex window close",
    "rex window close -s session:user-work",
    "rex server stop",
    "rex api call session.destroy session_id=session:user-work",
  ]) {
    expect({ command, blocked: blocked(command) }).toEqual({ command, blocked: true });
  }
});

test("refuses the host session even if it was somehow recorded as owned", () => {
  const ledger = owned();
  ledger.sessions.add(HOST);
  expect(checkBash(`rex kill ${HOST}`, ledger, HOST)?.block).toBe(true);
  expect(
    checkSdk("rex_sessions_destroy", JSON.stringify({ sessionId: HOST }), ledger, HOST)?.block
  ).toBe(true);
});

test("gates SDK tools that bypass Bash", () => {
  type SdkArgs = Partial<
    Record<"sessionId" | "windowId" | "blockId" | "label" | "method" | "note" | "text", string>
  > & {
    x?: SdkArgs;
  };
  const check = (tool: string, input: SdkArgs = {}) =>
    checkSdk(tool, JSON.stringify(input), owned(), HOST)?.block === true;
  expect(check("rex_sessions_setLabel", { sessionId: MINE, label: "x" })).toBe(true);
  expect(check("rex_windows_setLabel", { sessionId: MINE, windowId: "window:tab-mine" })).toBe(
    true
  );
  expect(check("rex_blocks_setLabel", { blockId: "block:a" })).toBe(true);
  expect(check("rex_server_stop")).toBe(true);
  expect(check("rex_sessions_destroy", { sessionId: "session:user-work" })).toBe(true);
  expect(check("rex_sessions_destroy", { sessionId: MINE })).toBe(false);
  expect(check("rex_windows_close", { sessionId: "session:user-work" })).toBe(true);
  expect(
    check("rex_windows_close", { sessionId: "session:user-work", windowId: "window:tab-mine" })
  ).toBe(false);
  expect(check("rex_blocks_callMethod", { blockId: "b", method: "set_block_label" })).toBe(true);
  // A nested or repeated ID is ambiguous, so it cannot smuggle in an owned one.
  expect(
    check("rex_sessions_destroy", { x: { sessionId: MINE }, sessionId: "session:user-work" })
  ).toBe(true);
  expect(
    check("rex_sessions_destroy", { note: `"sessionId":"${MINE}"`, sessionId: "session:user-work" })
  ).toBe(true);
  expect(check("rex_blocks_close", { blockId: "block:a" })).toBe(false);
  expect(check("rex_terminals_writeLine", { text: "rex kill session:x" })).toBe(false);
});

test("records ownership only from creation output", () => {
  expect(
    created(
      "bash",
      "rex new build --json",
      '{"session_id":"session:n1","initial_windows":[{"window_id":"window:w1"}]}'
    )
  ).toEqual({
    sessions: ["session:n1"],
    windows: ["window:w1"],
  });
  expect(
    created(
      "bash",
      "rex window new Tests --json",
      '{"window_id":"window:w2","session_id":"session:user"}'
    )
  ).toEqual({
    sessions: [],
    windows: ["window:w2"],
  });
  expect(created("bash", "rex run --json -- make", '{"window_id":"window:w3"}')?.windows).toEqual([
    "window:w3",
  ]);
  // A placed block joins an existing tab; listings print other people's IDs.
  expect(
    created("bash", "rex run --split=right --json -- make", '{"window_id":"window:user"}')
  ).toBeUndefined();
  expect(created("bash", "rex new x; rex ls --json", "session:a session:user")).toBeUndefined();
  expect(created("bash", "rex ls --json", "session:user")).toBeUndefined();
  expect(
    created(
      "rex_sessions_create",
      "",
      '{"sessionId":"session:s","initialWindows":[{"windowId":"window:t"}]}'
    )
  ).toEqual({
    sessions: ["session:s"],
    windows: ["window:t"],
  });
  expect(created("rex_sessions_list", "", "session:user")).toBeUndefined();
});
