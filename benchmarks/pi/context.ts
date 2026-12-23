import { getCurrentSystemPrompt, getCurrentTools } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { writeFileSync } from "node:fs";

export default function (pi: ExtensionAPI) {
  // Pi 1.7 projects hidden declarations out of requests after context_with_system.
  let hidden = new Set<string>();
  pi.on("before_agent_start", ({ systemPromptOptions }) => {
    hidden = new Set(systemPromptOptions.hiddenTools);
  });
  pi.on("context_with_system", ({ messages }, ctx) => {
    // Only the isolated runner provides this private directory. Stop before transport.
    if (!process.env.PI_BENCH_CAPTURE) return;
    writeFileSync(
      process.env.PI_BENCH_CAPTURE,
      JSON.stringify({
        mode: ctx.mode,
        model: ctx.model?.id,
        instructions: getCurrentSystemPrompt(messages),
        input: messages.filter((message) => message.role !== "system"),
        tools: getCurrentTools(messages).filter((tool) => !hidden.has(tool.name)),
      }),
      { mode: 0o600, flag: "wx" }
    );
    process.exit(0);
  });
}
