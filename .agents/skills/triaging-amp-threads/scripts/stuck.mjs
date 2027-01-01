import { confident } from "./triage.mjs";

const templates = {
  ci: "Fix the failing CI, then ship and confirm CI passes.",
  rebase: "Rebase onto the latest base, then ship.",
  finished: "Ship this and confirm delivery.",
  unfinished: "Finish the task and report the result.",
};

const questions = {
  progress: {
    type: "choice",
    instructions: "What remains of the user's current request in `dialogue`?",
    criteria: {
      finished: "The requested work is complete and verified. Only shipping remains.",
      unfinished: "A requested implementation step or verification remains for the agent.",
    },
  },
  fits: {
    type: "noul",
    instructions: "Does `dialogue` show a clear task for the agent, counting shipping as a task?",
    criteria: {
      true: "The agent has a concrete remaining task, including delivery of verified work.",
      false: "The request is resolved, withdrawn, unclear, on hold or waiting for someone else.",
    },
  },
};

const chicago = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Chicago" });

export async function classify(ai, input, now = new Date()) {
  const { thread, updatedAt, inactiveBefore, reversible, ci, pr, work, base, history, dialogue } =
    input;
  const needs = (reason) => ({ action: "needs-edmund", reason });
  if (!Number.isFinite(Date.parse(updatedAt)) || !(Date.parse(inactiveBefore) <= now))
    return needs("unknown activity");
  if (Date.parse(updatedAt) > Date.parse(inactiveBefore))
    return { action: "skip", reason: "recent activity" };
  if (ci === "pending") return { action: "skip", reason: "pending CI" };
  if (reversible !== true || history == null) return needs("unverified safety or history");
  if ([ci, pr, work, base].includes("unknown") || pr === "closed" || pr === "draft")
    return needs("unsettled delivery state");

  const outstanding = ["edits", "unpushed", "unmerged"].includes(work) || pr === "open";
  let reason;
  let answers;
  if (ci === "failed") reason = "ci";
  else if (outstanding && ["behind", "conflicts"].includes(base)) reason = "rebase";
  else {
    if (!dialogue?.length) return needs("missing conversation");
    ({ answers } = await ai.decide({
      model: "typesafe/jev",
      state: { dialogue, delivery: outstanding ? "Shipping remains" : "No pending delivery" },
      questions,
    }));
    reason = answers.progress?.choice;
    if (
      !confident(answers.fits?.noul) ||
      !["finished", "unfinished"].includes(reason) ||
      !confident(answers.progress.probabilities?.[reason])
    )
      return { ...needs("uncertain progress"), answers };
    if (reason === "finished" && !outstanding) return needs("no confirmed shippable work");
  }

  const today = chicago.format(now);
  const yesterday = new Date(Date.parse(today) - 86400000).toISOString().slice(0, 10);
  const marker = (day) => `nudge:${day}:${thread}:${reason}`;
  if (history.includes(marker(today)) || history.includes(marker(yesterday)))
    return { action: "skip", reason: "recent nudge" };
  const send = { thread, message: templates[reason] };
  if (reason === "finished") send.prompt = "ship";
  return { action: "nudge", reason, marker: marker(today), answers, send };
}
