import { resolve } from "node:path";

export const description =
  "Review a thread snapshot with Jev. Only --ship sends prompts, after explicit approval of the reviewed unshipped list. Never archives.";

export default function (amp) {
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
