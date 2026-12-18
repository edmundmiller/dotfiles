import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect } from "vitest";
import { createHarness, describeEval } from "vitest-evals";
import { instructions } from "./cases.mjs";
import { pi } from "./pi.mjs";
import { plan, replay } from "./replay.mjs";

const dir = process.env.PR_EVAL_DIR;
if (!dir || process.env.CI) throw Error("Use bun run pilot or compare locally");
const { cache, ids, pilot, runtime } = JSON.parse(readFileSync(join(dir, "manifest.json"), "utf8"));
const skills = instructions(readFileSync(join(cache, "show-me.md"), "utf8"));
const plans = ids.map((id) => plan(id, skills, runtime, pilot));
const harness = createHarness({
  name: "pi-pr",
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
describeEval("PR replay", { harness }, (it) => {
  for (const id of ids)
    it(`scores three anonymous drafts for #${id}`, async ({ run }) => {
      expect((await run(id)).output).toBe(3);
    });
});
