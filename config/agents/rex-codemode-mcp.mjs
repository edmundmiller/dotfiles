#!/usr/bin/env node
// Serves rex-sdk's Pi codemode tools (rex_search, rex_terminals_writeLine, …) over MCP stdio,
// so Claude Code's Code Mode scripts can call them as tools.mcp__rex__<name>.
// shortcut: reuses Pi's git checkout of rex-sdk (pinned in config/pi/settings.jsonc) for source
// and node_modules; package rex-sdk in Nix if Pi stops installing it.
import { homedir } from "node:os";
import { createInterface } from "node:readline";

const sdkDir = process.env.REX_SDK_DIR ?? `${homedir()}/.pi/agent/git/github.com/dmmulroy/rex-sdk`;
const [{ registerRexCodemodeTools }, { rexSdkLayerFromOptions }] = await Promise.all([
  import(`${sdkDir}/pi/index.ts`),
  import(`${sdkDir}/src/index.ts`),
]).catch((error) => {
  process.stderr.write(
    `rex MCP: cannot load rex-sdk from ${sdkDir} (${error.message}). Start Pi once so it installs the pinned rex-sdk package, or set REX_SDK_DIR.\n`
  );
  process.exit(1);
});

const definitions = [];
const shutdown = [];
const { tools } = registerRexCodemodeTools(
  { registerTool: (d) => definitions.push(d), on: (_e, h) => shutdown.push(h) },
  {
    makeLayer: () =>
      rexSdkLayerFromOptions({
        client: { kind: "agent", name: "claude-rex-codemode", version: "0.1.0" },
      }),
  }
);

const CLAUDE_NOTE =
  "Claude Code Mode: call these as tools.mcp__rex__<name>; each resolves to a JSON string, so JSON.parse it before reading fields. here is the session and block Claude runs in.";
const pending = new Map();
const send = (msg) => process.stdout.write(`${JSON.stringify({ jsonrpc: "2.0", ...msg })}\n`);

async function callTool(id, { name, arguments: args }) {
  const tool = tools.get(name);
  if (!tool) return send({ id, error: { code: -32602, message: `Unknown tool: ${name}` } });
  const abort = new AbortController();
  pending.set(id, abort);
  try {
    const result = await tool.call(args ?? {}, abort.signal);
    // The upstream guide describes Pi, where results arrive as objects.
    if (name === "rex_search" && result.structuredContent?.instructions) {
      result.structuredContent.instructions += `\n${CLAUDE_NOTE}`;
      result.content = [{ type: "text", text: JSON.stringify(result.structuredContent) }];
    }
    const reply = { content: result.content };
    // MCP structuredContent must be an object; arrays and null stay in the JSON text.
    if (result.structuredContent?.constructor === Object)
      reply.structuredContent = result.structuredContent;
    send({ id, result: reply });
  } catch (error) {
    const text = error instanceof Error ? error.message : String(error);
    send({ id, result: { content: [{ type: "text", text }], isError: true } });
  } finally {
    pending.delete(id);
  }
}

function respondToMessage({ id, method, params }) {
  switch (method) {
    case "initialize":
      return send({
        id,
        result: {
          protocolVersion: params?.protocolVersion ?? "2025-06-18",
          capabilities: { tools: {} },
          serverInfo: { name: "rex", version: "0.1.0" },
          instructions: `Rex terminal control (sessions, tabs, panes, terminal I/O). ${CLAUDE_NOTE} Call rex_search({}) first for usage, where you are (here), and tool discovery. Never use these tools to bypass Bash permissions or approvals.`,
        },
      });
    case "ping":
      return send({ id, result: {} });
    case "tools/list":
      return send({
        id,
        result: {
          tools: definitions.map((d) => ({
            name: d.name,
            description: d.description,
            inputSchema: d.parameters,
            annotations: d.annotations,
          })),
        },
      });
    case "tools/call":
      return callTool(id, params);
    case "notifications/cancelled":
      return pending.get(params?.requestId)?.abort();
    default:
      if (id !== undefined)
        send({ id, error: { code: -32601, message: `Method not found: ${method}` } });
  }
}

const lines = createInterface({ input: process.stdin });
lines.on("line", (line) => {
  if (!line.trim()) return;
  try {
    respondToMessage(JSON.parse(line));
  } catch (error) {
    send({ id: null, error: { code: -32700, message: String(error) } });
  }
});
lines.on("close", async () => {
  await Promise.allSettled(shutdown.map((h) => h()));
  process.exit(0);
});
