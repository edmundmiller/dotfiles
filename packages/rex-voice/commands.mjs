import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { createConnection } from "node:net";
import { homedir } from "node:os";
import { join } from "node:path";

const spaces = join(homedir(), ".local/share/rex/spaces");
function commandOutput(executable, ...args) {
  return execFileSync(executable, args, {
    encoding: "utf8",
    timeout: 3000,
    stdio: ["ignore", "pipe", "ignore"],
  }).trim();
}
function rex(...args) {
  return JSON.parse(commandOutput("rex", "--autostart=false", ...args));
}
function currentSession() {
  const id = commandOutput(
    "/usr/bin/osascript",
    "-e",
    `tell application "Rex"
    if frontmost and not remote of current session then return id of current session
  end tell`
  )
    .split("/")
    .at(-1);
  if (!/^session:[a-f0-9-]{36}$/.test(id)) throw Error("No local Rex focus");
  return id;
}
function focusedTab() {
  const session = currentSession();
  const view = rex("session", "inspect", session, "--json");
  const index = view.windows.findIndex((w) => w.window_id === view.active_window_id);
  const block = view.windows[index].focused_block_id;
  if (view.session_id !== session || !/^block:[a-f0-9-]{36}$/.test(block))
    throw Error("Invalid focus");
  return { session, block, index, windows: view.windows };
}
function recordedHead(session) {
  if (!existsSync(spaces)) return null;
  const matches = readdirSync(spaces, { withFileTypes: true }).flatMap((dir) => {
    if (!dir.isDirectory()) return [];
    const path = join(spaces, dir.name, "space.json");
    if (!existsSync(path)) return [];
    const state = JSON.parse(readFileSync(path, "utf8"));
    if (state.session_id !== session) return [];
    if (
      state.endpoint !== rex("whoami", "--json").endpoint ||
      state.head_launch === "launching" ||
      !/^block:[a-f0-9-]{36}$/.test(state.head_block)
    )
      throw Error("Stale head");
    return [{ block: state.head_block, file: join(spaces, dir.name, "head.jsonl") }];
  });
  if (matches.length > 1) throw Error("Ambiguous head");
  return matches[0] ?? null;
}
function agentSocket(session, block) {
  const pid = rex("block", "call", "-s", session, "-b", block, "process").foreground?.pid;
  if (!Number.isSafeInteger(pid) || pid <= 0) throw Error("No running process");
  return join(homedir(), ".cache/rex-voice", `${pid}.sock`);
}
function target() {
  const { session, block } = focusedTab();
  const head = recordedHead(session);
  if (head && head.block !== block) throw Error("Worker pane");
  const { records } = rex("block", "call", "-s", session, "-b", block, "program_status");
  const pi = records?.filter((record) => record.app === "pi");
  if (pi?.length !== 1 || !["idle", "done"].includes(pi[0].state)) throw Error("Pi not ready");
  return { session, block, file: head?.file, path: agentSocket(session, block) };
}
function request(destination, action, text) {
  return new Promise((resolve, reject) => {
    const socket = createConnection(destination.path);
    let answer = "";
    socket.setTimeout(1500, () => socket.destroy(Error("Pi timeout")));
    socket.on("error", reject);
    socket.setEncoding("utf8").on("data", (part) => {
      answer += part;
    });
    socket.on("end", () => resolve(answer));
    socket.end(JSON.stringify({ ...destination, action, text }));
  });
}
async function navigate(command) {
  const { session, windows, index } = focusedTab();
  if (command === "open head") {
    const head = recordedHead(session);
    if (!head) return;
    const path = agentSocket(session, head.block);
    if ((await request({ ...head, path }, "identify")) === "pi" && currentSession() === session) {
      commandOutput("rex", "focus", "-s", session, head.block);
    }
    return;
  }
  for (const tab of [...windows.slice(index + 1), ...windows.slice(0, index)]) {
    const block = tab.focused_block_id;
    if (!block) continue;
    const { records } = rex("block", "call", "-s", session, "-b", block, "program_status");
    if (
      records?.some((r) => ["pi", "claude", "codex", "amp", "opencode"].includes(r.app)) &&
      currentSession() === session
    ) {
      commandOutput("rex", "focus", "-s", session, tab.window_id);
      return;
    }
  }
}

/** Only the speaker verifier can submit a recognized command. */
export class VoiceSession {
  awakeUntil = 0;
  draft;
  async cancel() {
    this.awakeUntil = 0;
    const old = this.draft;
    this.draft = undefined;
    if (old) {
      clearTimeout(old.timer);
      await request(old.destination, "cancel").catch(() => {});
    }
  }
  async hear({ text, command, front }) {
    if (command === "yo rex") {
      await this.cancel();
      commandOutput("rex", "app");
      this.awakeUntil = Date.now() + 30000;
      return;
    }
    if (!front || command === "cancel") {
      this.awakeUntil = 0;
      return this.cancel();
    }
    if (this.draft) return this.dictate(command, text);
    if (Date.now() >= this.awakeUntil) return;
    if (command === "next" || command === "open head") return navigate(command);
    if (command !== "dictate") return;
    this.awakeUntil = 0;
    const destination = target();
    const token = await request(destination, "start");
    if (!token) return;
    this.draft = {
      destination: { ...destination, token },
      parts: [],
      expires: Date.now() + 90000,
      timer: setTimeout(() => this.cancel(), 90000),
    };
  }
  async dictate(command, text) {
    const { destination, parts, expires } = this.draft;
    const active = target();
    if (Object.keys(active).some((key) => active[key] !== destination[key])) return this.cancel();
    if (command === "send") {
      const focus = focusedTab();
      if (
        parts.length &&
        Date.now() < expires &&
        focus.session === destination.session &&
        focus.block === destination.block
      ) {
        const result = await request(destination, "send", parts.join(" "));
        if (result !== "sent") throw Error("Pi rejected dictation");
      }
      return this.cancel();
    }
    parts.push(text.trim());
  }
}
