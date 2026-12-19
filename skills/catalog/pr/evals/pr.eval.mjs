import { readFileSync } from "node:fs";
import { join } from "node:path";
import { instructions, plan } from "./cases.mjs";
import { describeReplay } from "../../../../tests/skill-evals/live.mjs";

const dir = process.env.PR_EVAL_DIR;
if (!dir || process.env.CI) throw Error("Use bun run pilot or compare locally");
const { cache, ids, pilot, runtime } = JSON.parse(readFileSync(join(dir, "manifest.json"), "utf8"));
const skills = instructions(readFileSync(join(cache, "show-me.md"), "utf8"));
const plans = ids.map((id) => plan(id, skills, runtime, pilot));
describeReplay("pi-pr", plans, dir);
