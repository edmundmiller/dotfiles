import { resolve } from "node:path";

export const description =
  "Review a thread snapshot with Jev. Only --ship sends prompts, after explicit approval of the reviewed unshipped list. Never archives.";

export default function (amp) {
  amp.registerTool({
    name: "classify_stuck_thread",
    description: "Daily sweep only. Return a fixed nudge or a reason to withhold it. Never sends.",
    inputSchema: {
      type: "object",
      required: [
        "thread",
        "updatedAt",
        "inactiveBefore",
        "reversible",
        "ci",
        "pr",
        "work",
        "base",
        "history",
      ],
      properties: {
        thread: { type: "string" },
        updatedAt: { type: "string" },
        inactiveBefore: { type: "string" },
        reversible: { type: "boolean" },
        ci: { type: "string", enum: ["failed", "pending", "passed", "none", "unknown"] },
        pr: { type: "string", enum: ["open", "draft", "merged", "closed", "none", "unknown"] },
        work: { type: "string", enum: ["edits", "unpushed", "unmerged", "none", "unknown"] },
        base: { type: "string", enum: ["behind", "conflicts", "current", "unknown"] },
        history: {
          type: "string",
          description: "Today's and yesterday's nudge markers from Thread Archive Results.",
        },
        dialogue: {
          type: "array",
          items: {
            type: "object",
            required: ["role", "text"],
            properties: {
              role: { type: "string", enum: ["user", "assistant", "relay"] },
              text: { type: "string" },
            },
          },
        },
      },
    },
    async execute(input) {
      const { classify } =
        await import("../../.agents/skills/triaging-amp-threads/scripts/stuck.mjs");
      return classify(amp.ai, input);
    },
  });

  amp.registerTool({
    name: "triage_threads",
    description,
    inputSchema: {
      type: "object",
      required: ["snapshot"],
      properties: {
        snapshot: {
          type: "string",
          description: "Directory name printed by triage.mjs, e.g. triage-Ab1234.",
        },
        batch: { type: "integer", minimum: 1, maximum: 100 },
        mode: {
          type: "string",
          enum: ["--ship"],
          description: "Only with explicit approval: send Ship to all reviewed unshipped threads.",
        },
      },
    },
    async execute({ snapshot, batch, mode }, ctx) {
      if (!/^triage-[a-zA-Z0-9]{6}$/.test(snapshot))
        throw new Error("Expected a triage directory name");
      if (mode === "--ship" && batch !== undefined)
        throw new Error("Shipping requires the whole approved report");
      // Fresh orbs discover plugins before the skill installs Effect.
      const { runReview } =
        await import("../../.agents/skills/triaging-amp-threads/scripts/review.mjs");
      return runReview(
        amp.ai,
        resolve("../in/orb-backup", snapshot),
        batch ?? 25,
        ctx.signal,
        mode,
        ctx.tools
      );
    },
  });
}
