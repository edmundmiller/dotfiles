import { execFileSync, spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  writeFileSync,
  renameSync,
} from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { read } from "./cases.mjs";
import { hash } from "../../../../tests/skill-evals/replay.mjs";
import { preflight, models } from "../../../../tests/skill-evals/pi.mjs";

const [mode, ...args] = process.argv.slice(2).filter((arg) => arg !== "--");
const compare = mode === "compare";
if (
  process.env.CI ||
  !(compare
    ? args.length === 1 && ["298", "318"].includes(args[0])
    : mode === "pilot" && args.length === 0)
) {
  throw Error("Local only: bun run pilot or bun run compare -- 298|318");
}
const deadline = Date.now() + 1800000;
console.log(`${compare ? 6 : 21} Pi invocations, anthropic, low thinking`, models);
const runtime = preflight(true);
const cache = join(process.env.XDG_CACHE_HOME || join(homedir(), ".cache"), "pr-skill-eval");
mkdirSync(cache, { recursive: true, mode: 0o700 });
const latest = join(cache, "latest-pilot");
if (compare && !existsSync(latest)) throw Error("Run pilot first.");
const pilot = compare ? readFileSync(latest, "utf8") : undefined;
const rev = JSON.parse(read("../../../flake.lock")).nodes["humanlayer-skills"].locked.rev;
if (rev !== "3c2629142c5d437428269b1b722b08c0b87f574d")
  throw Error("Review new show-me revision and digest");
const path = join(cache, "show-me.md");
const showMe = existsSync(path)
  ? readFileSync(path, "utf8")
  : execFileSync(
      "curl",
      [
        "-fsS",
        "--max-time",
        "20",
        `https://raw.githubusercontent.com/humanlayer/skills/${rev}/plugins/show-me/skills/show-me/SKILL.md`,
      ],
      { encoding: "utf8" }
    );
if (hash(showMe) !== "bea6da70a58096730b9aeb0bae293ddf4726103a98efc9ce13c481619942a810")
  throw Error("Unexpected show-me digest");
writeFileSync(path, showMe, { mode: 0o600 });
const dir = mkdtempSync(join(cache, `${new Date().toISOString()}-${mode}-`));
const ids = compare ? ["323", args[0]] : ["323", "318", "298"];
const manifest = {
  runtime,
  pilot,
  ids,
  cache,
  dir,
  revision: execFileSync("git", ["rev-parse", "HEAD"], { encoding: "utf8" }).trim(),
};
writeFileSync(join(dir, "manifest.json"), JSON.stringify(manifest, null, 2));
console.log(`Review *-blind.md first, then scorecard.md in ${dir}`);
const child = spawnSync(
  process.execPath,
  ["node_modules/vitest/vitest.mjs", "run", "--config", "vitest.live.mjs", "pr.eval.mjs"],
  {
    stdio: "inherit",
    timeout: deadline - Date.now(),
    env: { ...process.env, PR_EVAL_DIR: dir, PR_EVAL_DEADLINE: String(deadline) },
  }
);
if (child.error) throw child.error;
process.exitCode = child.status ?? 1;
if (child.status === 0 && !compare) {
  const pointer = join(dir, "pointer");
  writeFileSync(pointer, dir);
  renameSync(pointer, latest);
}
