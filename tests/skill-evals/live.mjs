import { expect } from "vitest";
import { createHarness, describeEval } from "vitest-evals";
import { pi } from "./pi.mjs";
import { replay } from "./replay.mjs";

export function describeReplay(name, plans, dir) {
  const harness = createHarness({
    name,
    run: async ({ input, setArtifact }) => {
      const scores = replay(
        plans.find((p) => p.id === input),
        dir,
        pi
      );
      setArtifact("case", input);
      return {
        output: scores.length,
        events: [{ type: "message", role: "assistant", content: `${scores.length} drafts scored` }],
      };
    },
  });
  describeEval(name, { harness }, (it) => {
    for (const { id } of plans)
      it(`scores three anonymous drafts for ${id}`, async ({ run }) => {
        expect((await run(id)).output).toBe(3);
      });
  });
}
