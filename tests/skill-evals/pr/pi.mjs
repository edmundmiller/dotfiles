import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const models = {
  writer: "claude-opus-5-5",
  reader: "claude-sonnet-5-5",
  judge: "claude-sonnet-5-5",
};
const isolated = [
  "--no-tools",
  "--no-session",
  "--no-extensions",
  "--no-mcp",
  "--no-skills",
  "--no-context-files",
  "--no-prompt-templates",
  "--no-themes",
];
const options = [
  ...isolated,
  "--print",
  "--mode",
  "json",
  "--thinking",
  "low",
  "--provider",
  "anthropic",
  "--system-prompt",
  "You are a software engineering assistant.",
  "--append-system-prompt",
  "Use only the supplied material.",
];

function invoke(args, input, timeout = 20000) {
  const cwd = mkdtempSync(join(tmpdir(), "pr-eval-"));
  try {
    const result = spawnSync("pi", args, {
      cwd,
      input,
      encoding: "utf8",
      timeout,
      killSignal: "SIGKILL",
      maxBuffer: 16 * 1024 * 1024,
      env: { ...process.env, NO_COLOR: "1" },
    });
    if (result.error) throw result.error;
    if (result.status !== 0)
      throw Error(`Pi exited ${result.status ?? result.signal}. Check pi --version and /login.`);
    return result.stdout.trim();
  } finally {
    rmSync(cwd, { recursive: true, force: true });
  }
}

export function preflight(live) {
  const version = invoke(["--version"]);
  const help = invoke([...isolated, "--help"]);
  for (const flag of options.filter((arg) => arg.startsWith("--"))) {
    if (!help.includes(flag)) throw Error(`Pi ${version} lacks ${flag}`);
  }
  if (live) {
    const available = invoke([...isolated, "--list-models", "anthropic"])
      .split("\n")
      .map((line) => line.trim().split(/\s+/));
    for (const id of new Set(Object.values(models))) {
      if (!available.some(([provider, model]) => provider === "anthropic" && model === id))
        throw Error(`Pi needs anthropic/${id}. Check /login.`);
    }
  }
  return { version, models, options };
}

export function parseEvents(raw, model) {
  const events = raw
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  const messages = events.filter((e) => e.type === "message_end" && e.message.role === "assistant");
  const message = messages[0]?.message;
  if (
    messages.length !== 1 ||
    message.stopReason !== "stop" ||
    message.provider !== "anthropic" ||
    message.model !== model ||
    message.thinkingLevel !== "low" ||
    events.some((e) => e.type === "tool_execution_start")
  )
    throw Error(
      `Incomplete or unexpected Pi turn for ${model}: ${message?.stopReason ?? "no response"}`
    );
  const text = message.content
    .filter((c) => c.type === "text")
    .map((c) => c.text)
    .join("\n")
    .trim();
  const { input, output, cacheRead, cacheWrite } = message.usage;
  if (!text || ![input, output, cacheRead, cacheWrite].every(Number.isFinite))
    throw Error("Missing answer or usage");
  return {
    text,
    input,
    output,
    cacheRead,
    cacheWrite,
    tokens: input + output + cacheRead + cacheWrite,
  };
}

export function pi(role, prompt) {
  const model = models[role];
  const start = Date.now();
  const remaining = Number(process.env.PR_EVAL_DEADLINE) - start;
  if (!(remaining > 0)) throw Error("Suite deadline exceeded");
  const raw = invoke([...options, "--model", model], prompt, Math.min(150000, remaining));
  return { ...parseEvents(raw, model), ms: Date.now() - start };
}
