import { resolve } from "node:path";

export const description = "Review an Amp thread snapshot with Jev without archiving threads.";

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
      },
    },
    async execute({ snapshot, batch = 25 }, ctx) {
      if (!/^triage-[a-zA-Z0-9]{6}$/.test(snapshot))
        throw new Error("Expected a triage directory name");
      // Fresh orbs discover plugins before the skill installs Effect.
      const { runReview } =
        await import("../../.agents/skills/triaging-amp-threads/scripts/review.mjs");
      return runReview(amp.ai, resolve("../in/orb-backup", snapshot), batch, ctx.signal);
    },
  });
}
