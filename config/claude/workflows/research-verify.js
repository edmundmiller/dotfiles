export const meta = {
  name: "research-verify",
  description:
    "Research a question from several angles, adversarially verify each claim against its source, then report only what survived",
  phases: [
    { title: "Plan", detail: "split the question into independent angles" },
    { title: "Research", detail: "one agent per angle gathers sourced claims" },
    { title: "Verify", detail: "a skeptic re-checks each claim against its source" },
    { title: "Report", detail: "synthesize surviving claims into a cited answer" },
  ],
};

// args: "question" or { question, angles?: number, context?: string }
const input = args instanceof Object ? args : { question: args ?? "" };
const question = (input.question || "").trim();
if (!question) {
  throw new Error("research-verify needs a question: /research-verify <question>");
}
const maxAngles = Math.min(Math.max(Number(input.angles) || 5, 2), 8);
const CLAIMS_PER_ANGLE = 4;
const context = input.context ? `\nContext from the user: ${input.context}` : "";

const RULES = `Prefer primary sources: official docs, specs, source code, changelogs, release notes, papers.
Read-only: do not edit files, push, post, or change any system. Record exact URLs or file:line for every source.`;

phase("Plan");
const plan = await agent(
  `Question: ${question}${context}\n\nSplit this question into ${maxAngles} or fewer independent research angles that together answer it. Each angle should be answerable on its own and should not overlap the others. Include one angle that looks for counter-evidence or recent changes that would invalidate the obvious answer.`,
  {
    label: "plan-angles",
    effort: "medium",
    schema: {
      type: "object",
      required: ["angles"],
      properties: {
        angles: {
          type: "array",
          items: {
            type: "object",
            required: ["name", "brief"],
            properties: { name: { type: "string" }, brief: { type: "string" } },
          },
        },
      },
    },
  }
);
const angles = plan.angles.slice(0, maxAngles);
log(`Researching ${angles.length} angles: ${angles.map((a) => a.name).join(", ")}`);

const CLAIMS = {
  type: "object",
  required: ["claims"],
  properties: {
    claims: {
      type: "array",
      items: {
        type: "object",
        required: ["claim", "source", "quote", "confidence"],
        properties: {
          claim: { type: "string" },
          source: { type: "string", description: "URL or file:line" },
          quote: { type: "string", description: "exact supporting text from the source" },
          confidence: { type: "string", enum: ["high", "medium", "low"] },
        },
      },
    },
    gaps: { type: "array", items: { type: "string" } },
  },
};

const VERDICT = {
  type: "object",
  required: ["holds", "reason"],
  properties: {
    holds: { type: "boolean" },
    reason: { type: "string" },
    correction: {
      type: "string",
      description: "the accurate statement, if the claim is partly wrong",
    },
  },
};

const researched = await pipeline(
  angles,
  (a) =>
    agent(
      `Overall question: ${question}${context}\n\nYour angle: ${a.name}\n${a.brief}\n\n${RULES}\n\nReturn at most ${CLAIMS_PER_ANGLE * 2} concrete, checkable claims, each with its source and an exact supporting quote. List anything you could not establish under gaps.`,
      { label: `research-${a.name}`, phase: "Research", schema: CLAIMS }
    ),
  async (r, a) => {
    if (!r) return null;
    const ranked = [...r.claims].sort(
      (x, y) =>
        ["high", "medium", "low"].indexOf(x.confidence) -
        ["high", "medium", "low"].indexOf(y.confidence)
    );
    const top = ranked.slice(0, CLAIMS_PER_ANGLE);
    const verdicts = await parallel(
      top.map(
        (c) => () =>
          agent(
            `A colleague claims: "${c.claim}"\nCited source: ${c.source}\nCited quote: "${c.quote}"\n\nOpen the source yourself and try to REFUTE the claim: check the quote exists, that it says what the claim says, that it is current (not superseded by a newer version or changelog), and that it applies to the question "${question}". holds=false if refuted, unsupported by the source, or unverifiable. ${RULES}`,
            { label: `verify-${a.name}`, phase: "Verify", schema: VERDICT, effort: "medium" }
          )
      )
    );
    return {
      angle: a.name,
      claims: top.map((c, i) => ({ ...c, verdict: verdicts[i] })),
      unverified: ranked.slice(CLAIMS_PER_ANGLE),
      gaps: r.gaps || [],
    };
  }
);

const results = researched.filter(Boolean);
const survived = results.flatMap((r) =>
  r.claims.filter((c) => c.verdict && c.verdict.holds).map((c) => ({ angle: r.angle, ...c }))
);
const rejected = results.flatMap((r) =>
  r.claims.filter((c) => c.verdict && !c.verdict.holds).map((c) => ({ angle: r.angle, ...c }))
);
log(`${survived.length} claims survived verification, ${rejected.length} rejected`);

phase("Report");
const report = await agent(
  `Write the final answer to: ${question}${context}\n\nUse ONLY the verified claims below, citing each source inline. Where a rejected claim carries a correction, you may use the correction. Then list open gaps and the rejected claims (one line each, with why). Do not add facts that are not in this input.\n\nVERIFIED:\n${JSON.stringify(survived, null, 1)}\n\nREJECTED:\n${JSON.stringify(rejected, null, 1)}\n\nGAPS:\n${JSON.stringify(results.flatMap((r) => r.gaps))}`,
  { label: "report", effort: "high" }
);

return { question, report, verified: survived.length, rejected: rejected.length };
