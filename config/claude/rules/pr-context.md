## PR context lives outside GitHub

Whenever you look up a pull request (gh pr view, a PR URL, a GitHub MCP PR read), also search
Slack and Jira for its URL and its number in the repo's form (owner/repo#123), before you
act on or summarize the PR.

- Slack: `slack_search_public_and_private` (or `slack_search_public`) for the PR URL; read each
  hit's thread. Decisions such as "superseded", "don't merge" or "waiting on X" often live only there.
- Jira: search issues whose text, comments or remote links name the PR, plus the issue key in
  the PR title or branch.
- Report what you found, and name gaps: a decision in Slack the PR doesn't mention, a Jira
  issue that doesn't link back to the PR, or a PR whose state contradicts the discussion.
  Offer to write the missing comment or link back; never post it without approval.
- If Slack or Jira is unavailable, say which search you skipped.
