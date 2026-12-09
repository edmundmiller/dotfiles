// Pure helpers for the PR-status plugin: no host services, so they run under plain Node/Bun too.

const PR_URL = /https:\/\/github\.com\/([\w.-]+)\/([\w.-]+)\/pull\/(\d+)/g;

/** Finds the PR a session talked about last. `messages` is newest first. */
function latestPrUrl(messages) {
  for (const message of messages || []) {
    const text = JSON.stringify(message);
    let last = null;
    for (const m of text.matchAll(PR_URL)) last = m;
    if (last) return `https://github.com/${last[1]}/${last[2]}/pull/${last[3]}`;
  }
  return null;
}

/** Normalizes `metadata.pr`: a URL, `owner/repo#123`, or nothing usable. */
function metadataPr(metadata) {
  // Anything that is not a PR URL or `owner/repo#123` string fails both patterns below.
  const pr = String((metadata && metadata.pr) ?? "");
  const url = pr.match(/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/pull\/\d+/);
  if (url) return url[0];
  const ref = pr.match(/^([\w.-]+)\/([\w.-]+)#(\d+)$/);
  if (ref) return `https://github.com/${ref[1]}/${ref[2]}/pull/${ref[3]}`;
  return null;
}

/** A pill for `gh pr view --json number,url,state,isDraft,baseRefName`. */
function prPill(pr, defaultBranch) {
  const base = { url: pr.url, help: `${pr.url}\nbase: ${pr.baseRefName}` };
  const name = `PR #${pr.number}`;
  if (pr.state === "MERGED") {
    const onDefault = defaultBranch == null || pr.baseRefName === defaultBranch;
    return onDefault
      ? {
          ...base,
          kind: "pr",
          text: `${name} merged`,
          short: `#${pr.number}`,
          tone: "success",
          icon: "circle-check",
          landed: true,
        }
      : {
          ...base,
          kind: "pr",
          text: `${name} → ${pr.baseRefName}`,
          short: `#${pr.number}`,
          tone: "warning",
          icon: "branch",
          landed: false,
        };
  }
  if (pr.state === "CLOSED") {
    return {
      ...base,
      kind: "pr",
      text: `${name} closed`,
      short: `#${pr.number}`,
      tone: "danger",
      icon: "branch",
      landed: false,
    };
  }
  return {
    ...base,
    kind: "pr",
    text: pr.isDraft ? `${name} draft` : `${name} open`,
    short: `#${pr.number}`,
    tone: "accent",
    icon: "branch",
    landed: false,
  };
}

/**
 * A pill for the session's own commits, from
 * `git log --cherry-mark --right-only --no-merges --since=@T --format=%m <default>...HEAD`
 * (`=` landed by patch, `>` not on the default branch) and the count of commits since T on HEAD.
 */
function gitPill(sessionCommits, cherryOutput, defaultRef) {
  if (sessionCommits <= 0) return null;
  const missing = cherryOutput.split("\n").filter((line) => line.trim() === ">").length;
  if (missing > 0) {
    return {
      kind: "git",
      text: `${missing} not on ${shortRef(defaultRef)}`,
      short: `${missing}↑`,
      tone: "warning",
      icon: "git",
      help: `${missing} commit(s) made during this session are not in ${defaultRef} (as of the last fetch or push). Click to recheck.`,
      landed: false,
    };
  }
  return {
    kind: "git",
    text: `On ${shortRef(defaultRef)}`,
    short: "✓",
    tone: "success",
    icon: "circle-check",
    help: `Every commit made during this session is in ${defaultRef}. Click to recheck.`,
    landed: true,
  };
}

function shortRef(ref) {
  return ref.replace(/^origin\//, "");
}

/** The pills to show, most important first. A merged PR makes a squash-merge's local commits moot. */
function combine(pr, git) {
  const pills = [];
  if (pr) pills.push(pr);
  if (git && !(pr && pr.landed)) pills.push(git);
  return pills;
}

module.exports = { latestPrUrl, metadataPr, prPill, gitPill, combine, shortRef };
