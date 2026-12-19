import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, it } from "vitest";
import { cases, grade, instructions, reader, plan } from "../../skills/catalog/pr/evals/cases.mjs";
import { models, parseEvents, preflight } from "./pi.mjs";
import { replay } from "./replay.mjs";

it("checks the installed Pi CLI without calling a model", () => {
  expect(preflight(false).options).toEqual(
    expect.arrayContaining([
      "--no-tools",
      "--no-mcp",
      "--no-extensions",
      "--no-skills",
      "--no-context-files",
    ])
  );
});

const skills = instructions("show-me marker");
it.each(Object.keys(cases))("isolates writer and reader inputs for #%s", (id) => {
  const test = cases[id];
  const { A, B, C } = plan(id, skills, {}).prompts;
  expect(A).not.toContain("show-me marker");
  expect(B).toContain("show-me marker");
  expect(B).not.toContain(skills.skill);
  expect(C.replace(skills.skill + "\n\n", "")).toBe(B);
  expect(B.replace(skills.style + "\n\n", "")).toBe(A);
  expect(A).toContain(test.diff);
  expect(C).not.toContain(test.key);
  expect(reader("draft")).not.toContain(test.head);
});

it("counts one final answer, including cache tokens, and rejects incomplete runs or model fallback", () => {
  const message = {
    role: "assistant",
    model: models.writer,
    provider: "anthropic",
    stopReason: "stop",
    thinkingLevel: "low",
    content: [{ type: "text", text: "draft" }],
    usage: { input: 40, output: 20, cacheRead: 13, cacheWrite: 7 },
  };
  const event = JSON.stringify({ type: "message_end", message });
  expect(parseEvents(`{"type":"message_update"}\n${event}`, models.writer)).toMatchObject({
    text: "draft",
    tokens: 80,
  });
  expect(() => parseEvents(event, models.reader)).toThrow();
  expect(() => parseEvents(event.replace('stop"', 'length"'), models.writer)).toThrow();
  expect(() => parseEvents(`${event}\n${event}`, models.writer)).toThrow();
});

const row = { quotes: ["example", null, null, "evidence", null], failure: null };
it("does not credit invented quotes, missing verdicts or hard failures", () => {
  const entries = [{ draft: "example evidence" }];
  expect(grade(JSON.stringify([row]), entries)[0].score).toBe(2);
  expect(grade(JSON.stringify([{ ...row, failure: "stale evidence" }]), entries)[0].score).toBe(0);
  expect(() => grade(JSON.stringify([row]), [{ draft: "example" }])).toThrow();
  expect(() => grade("[]", entries)).toThrow();
});

it("runs 21 calls then six, reusing only matching blind controls", ({ onTestFinished }) => {
  const dir = mkdtempSync(join(tmpdir(), "pr-check-"));
  onTestFinished(() => rmSync(dir, { recursive: true, force: true }));
  const calls = [];
  const run = (role, prompt) => {
    calls.push(role);
    if (role === "judge") {
      expect(prompt).not.toContain("promptHash");
      return { text: JSON.stringify([row, row, row]), tokens: 77 };
    }
    return { text: "example evidence", tokens: prompt.includes(skills.skill) ? 126 : 100, ms: 9 };
  };
  const pilot = (id) => plan(id, skills, {});
  for (const id of Object.keys(cases)) replay(pilot(id), dir, run);
  expect(calls).toHaveLength(21);
  const edited = { ...skills, skill: skills.skill + "\nrevision" };
  expect(() => plan("298", skills, {}, dir)).toThrow(/unchanged/);
  expect(() => plan("298", edited, { version: "other" }, dir)).toThrow(/matching pilot/);
  expect(() => plan("298", { ...edited, style: "other" }, {}, dir)).toThrow(/matching pilot/);
  for (const id of ["323", "298"]) {
    const scores = replay(plan(id, edited, {}, dir), dir, run);
    expect(
      scores
        .filter((s) => s.cached)
        .map((s) => s.arm)
        .sort()
    ).toEqual(["B", "C"]);
    expect(scores.find((s) => s.arm === "candidate").overheadWarning).toBe(id === "323");
    expect(readFileSync(join(dir, `${id}-blind.md`), "utf8")).not.toContain("candidate");
  }
  expect(calls.slice(21)).toEqual(["writer", "reader", "judge", "writer", "reader", "judge"]);
});
