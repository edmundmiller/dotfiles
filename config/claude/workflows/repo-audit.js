export const meta = {
  name: "repo-audit",
  description:
    "Read-only audit of the current repository: map it into areas, audit each in parallel, adversarially verify findings, return one ranked report",
  phases: [
    { title: "Map", detail: "split the repository into independent areas" },
    { title: "Audit", detail: "one read-only agent per area" },
    { title: "Verify", detail: "a skeptic re-checks each serious finding" },
    { title: "Report", detail: "dedupe and rank what survived" },
  ],
};

// args: "focus" or { focus?: string, paths?: string[], areas?: number }
const input = args instanceof Object ? args : { focus: args ?? "" };
const focus = (
  input.focus || "correctness bugs, security problems, dead or duplicated code, and missing tests"
).trim();
const scope =
  Array.isArray(input.paths) && input.paths.length
    ? input.paths.join(", ")
    : "the whole repository (working directory)";
const maxAreas = Math.min(Math.max(Number(input.areas) || 6, 2), 10);
const VERIFY_PER_AREA = 4;

const RULES = `STRICT RULES: read-only. Do not edit, format, commit, push, install, or delete anything. Do not run builds, activations, deploys, or network-mutating commands. Prefer rg/fd/git log/git blame and reading files. Cite every finding as path:line.
Follow the repository's AGENTS.md / CLAUDE.md conventions when judging what counts as a problem.`;

phase("Map");
const map = await agent(
  `Map ${scope} into at most ${maxAreas} independent audit areas (by directory or subsystem) for an audit of: ${focus}.\nSkip vendored, generated, lock, and build-output files. Give each area its path globs and what to look for there. ${RULES}`,
  {
    label: "map-areas",
    effort: "medium",
    schema: {
      type: "object",
      required: ["areas"],
      properties: {
        areas: {
          type: "array",
          items: {
            type: "object",
            required: ["name", "paths", "brief"],
            properties: {
              name: { type: "string" },
              paths: { type: "array", items: { type: "string" } },
              brief: { type: "string" },
            },
          },
        },
      },
    },
  }
);
const areas = map.areas.slice(0, maxAreas);
log(`Auditing ${areas.length} areas: ${areas.map((a) => a.name).join(", ")}`);

const FINDINGS = {
  type: "object",
  required: ["findings"],
  properties: {
    findings: {
      type: "array",
      items: {
        type: "object",
        required: ["title", "location", "evidence", "severity", "fix"],
        properties: {
          title: { type: "string" },
          location: { type: "string", description: "path:line" },
          evidence: { type: "string" },
          severity: { type: "string", enum: ["high", "medium", "low"] },
          fix: { type: "string" },
        },
      },
    },
  },
};

const VERDICT = {
  type: "object",
  required: ["holds", "reason"],
  properties: {
    holds: { type: "boolean" },
    reason: { type: "string" },
    severity: { type: "string", enum: ["high", "medium", "low"] },
  },
};

const SEVERITY = ["high", "medium", "low"];
const audited = await pipeline(
  areas,
  (a) =>
    agent(
      `Audit area "${a.name}" (${a.paths.join(", ")}) for: ${focus}.\n${a.brief}\n\n${RULES}\n\nReport only concrete problems you can point at, ranked by severity. No style nits.`,
      { label: `audit-${a.name}`, phase: "Audit", schema: FINDINGS }
    ),
  async (r, a) => {
    if (!r) return null;
    const ranked = [...r.findings].sort(
      (x, y) => SEVERITY.indexOf(x.severity) - SEVERITY.indexOf(y.severity)
    );
    const serious = ranked.filter((f) => f.severity !== "low").slice(0, VERIFY_PER_AREA);
    const verdicts = await parallel(
      serious.map(
        (f) => () =>
          agent(
            `A colleague reports: "${f.title}" at ${f.location}\nEvidence: ${f.evidence}\n\nRead the code yourself and try to REFUTE it: is the code path reachable, is it already handled elsewhere, is the evidence misread, is it intended behavior documented nearby? holds=false if refuted or unverifiable; otherwise give the severity you would assign. ${RULES}`,
            { label: `verify-${a.name}`, phase: "Verify", schema: VERDICT, effort: "medium" }
          )
      )
    );
    return {
      area: a.name,
      confirmed: serious
        .map((f, i) => ({ ...f, verdict: verdicts[i] }))
        .filter((f) => f.verdict && f.verdict.holds)
        .map((f) => ({ ...f, severity: f.verdict.severity || f.severity })),
      rejected: serious.filter((f, i) => !(verdicts[i] && verdicts[i].holds)).map((f) => f.title),
      lowUnverified: ranked.filter((f) => f.severity === "low"),
    };
  }
);

const results = audited.filter(Boolean);
const confirmed = results.flatMap((r) => r.confirmed.map((f) => ({ area: r.area, ...f })));
log(`${confirmed.length} findings confirmed across ${results.length} areas`);

phase("Report");
const report = await agent(
  `Merge these audit results for ${scope} (focus: ${focus}) into one report. Deduplicate findings that share a root cause, rank by severity then blast radius, and give each: title, path:line, why it matters, suggested fix. Then a short "Low / unverified" list and a count of rejected findings. Use only the input below. Do not edit anything.\n\nCONFIRMED:\n${JSON.stringify(confirmed, null, 1)}\n\nLOW (unverified):\n${JSON.stringify(
    results.flatMap((r) => r.lowUnverified.map((f) => ({ area: r.area, ...f }))),
    null,
    1
  )}\n\nREJECTED COUNT: ${results.reduce((n, r) => n + r.rejected.length, 0)}`,
  { label: "report", effort: "high" }
);

return { scope, focus, report, confirmed: confirmed.length };
