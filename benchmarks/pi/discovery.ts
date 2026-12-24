import { createAssistantMessageEventStream, getCurrentTools } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { writeFileSync } from "node:fs";

// The provider scripts one assistant turn. Pi runs the real QuickJS sandbox,
// search index, nested tool pipeline and permission hooks.
const code = `
const ranks = {};
for (const [query, target] of [
  ["search GitHub repository code", "search_github"],
  ["file coverage", "thimble_coverage"],
  ["search memory", "memory_search"],
  ["current goal", "get_goal"],
]) {
  const matches = await searchTools(query);
  ranks[target] = matches.findIndex(t => t.name === target) + 1;
  if (!await describeTool(target)) throw Error(target);
}
const goal = await tools.get_goal({});
return { ranks, names: ALL_TOOLS.map(t => t.name), goalRead: goal.includes("No goal is set") };
`;

export default function (pi: ExtensionAPI) {
  const path = process.env.PI_BENCH_CAPTURE;
  if (!path) return;
  const cost = { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 };
  pi.registerProvider("bench", {
    baseUrl: "http://localhost.invalid",
    apiKey: "offline-fixture",
    api: "bench",
    models: [
      {
        id: "discovery",
        name: "Discovery",
        reasoning: false,
        input: ["text"],
        cost,
        contextWindow: 500000,
        maxTokens: 1024,
      },
    ],
    streamSimple(model, { messages }) {
      const stream = createAssistantMessageEventStream();
      const tools = getCurrentTools(messages);
      const declarations = tools.map((tool) => tool.name);
      const description = tools.find((tool) => tool.name === "codemode")?.description;
      const last = messages.find((message) => message.role === "toolResult");
      if (!description || last?.role === "toolResult") {
        const text = last?.content.map((part) => (part.type === "text" ? part.text : "")).join("");
        writeFileSync(path, JSON.stringify({ declarations, description, text }), {
          flag: "wx",
          mode: 0o600,
        });
        process.exit(0);
      }
      const call = {
        type: "toolCall" as const,
        id: "probe",
        name: "codemode",
        arguments: { code },
      };
      const message = {
        role: "assistant" as const,
        api: model.api,
        provider: model.provider,
        model: model.id,
        content: [call],
        usage: { ...cost, totalTokens: 0, cost: { ...cost, total: 0 } },
        stopReason: "toolUse" as const,
        timestamp: Date.now(),
      };
      stream.push({ type: "start", partial: message });
      stream.push({ type: "toolcall_start", contentIndex: 0, partial: message });
      stream.push({ type: "toolcall_end", contentIndex: 0, toolCall: call, partial: message });
      stream.push({ type: "done", reason: "toolUse", message });
      stream.end();
      return stream;
    },
  });
}
