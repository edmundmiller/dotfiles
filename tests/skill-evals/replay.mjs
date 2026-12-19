import { createHash, randomInt } from "node:crypto";
import { existsSync, readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { join } from "node:path";

export const hash = (text) => createHash("sha256").update(text).digest("hex");

export function blindPlan({ id, A, B, C, reader, judge, grade, overheadLimit }, runtime, pilot) {
  const key = hash(JSON.stringify([runtime, B, reader("")]));
  const common = { id, key, reader, judge, grade, overheadLimit };
  if (!pilot) return { ...common, prompts: { A, B, C }, controls: [] };
  const file = join(pilot, `${id}-scores.json`);
  if (!existsSync(file) || JSON.parse(readFileSync(file, "utf8")).key !== key)
    throw Error(`No matching pilot for #${id}. Run pilot first.`);
  const controls = ["B", "C"].map((arm) =>
    JSON.parse(readFileSync(join(pilot, `${id}-${arm}.json`), "utf8"))
  );
  if (controls.find((c) => c.arm === "C").promptHash === hash(C))
    throw Error("Candidate unchanged since pilot");
  return { ...common, prompts: { candidate: C }, controls };
}

export function replay(
  { id, key, prompts, controls, reader, judge, grade, overheadLimit },
  dir,
  run
) {
  const save = (name, value) =>
    writeFileSync(join(dir, `${id}-${name}.json`), JSON.stringify(value, null, 2), { mode: 0o600 });
  const rows = [...controls];
  for (const [arm, prompt] of Object.entries(prompts)) {
    const draft = run("writer", prompt);
    save(arm, draft);
    const answer = run("reader", reader(draft.text));
    rows.push({ arm, promptHash: hash(prompt), draft, answer });
    save(arm, rows.at(-1));
  }
  for (let i = rows.length - 1; i > 0; i--) {
    const j = randomInt(i + 1);
    [rows[i], rows[j]] = [rows[j], rows[i]];
  }
  const entries = rows.map((row) => ({ draft: row.draft.text, answer: row.answer.text }));
  writeFileSync(
    join(dir, `${id}-blind.md`),
    entries.map((e, i) => `# Draft ${i + 1}\n\n${e.draft}`).join("\n\n---\n\n"),
    { mode: 0o600 }
  );
  save(
    "order",
    rows.map((row) => row.arm)
  );
  const verdict = run("judge", judge(entries));
  save("judge", verdict);
  const results = grade(verdict.text, entries);
  const baseline = rows.find((row) => row.arm === "B").draft;
  const words = (draft) => draft.text.split(/\s+/).length;
  const scores = rows.map(({ arm, draft, answer, promptHash }, i) => ({
    number: i + 1,
    arm,
    score: results[i].score,
    failure: results[i].failure,
    words: words(draft),
    tokens: draft.tokens,
    ms: draft.ms,
    overheadWarning:
      overheadLimit !== undefined &&
      (words(draft) > overheadLimit * words(baseline) ||
        draft.tokens > overheadLimit * baseline.tokens),
    cached: !Object.hasOwn(prompts, arm),
    promptHash,
    readerTokens: answer.tokens,
    quotes: results[i].quotes,
  }));
  save("scores", { key, scores, judgeTokens: verdict.tokens });
  const lines = scores.map(
    (s) =>
      `| ${s.number} | ${s.arm}${s.cached ? " (cached)" : ""} | ${s.failure ? "FAIL" : s.score + "/5"} | ${s.words} | ${s.tokens} | ${(s.ms / 1000).toFixed(1)} | ${s.overheadWarning ? "Check overhead" : ""} |`
  );
  appendFileSync(
    join(dir, "scorecard.md"),
    `## #${id}\n\n| Draft | Instructions | Score | Words | Writer tokens | Seconds | Flag |\n| --- | --- | --- | --- | --- | --- | --- |\n${lines.join("\n")}\n\n`,
    { mode: 0o600 }
  );
  return scores;
}
