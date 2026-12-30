---
name: routing-browsers
description: Chooses a browser for web navigation, authenticated tabs, UI tests, repeated automation and data extraction. Use before driving a website with OpenCode Browse, agent-browser or Kitesurf. For article text alone, use Defuddle.
---

# Browser routing

Keep the tool the user requested or the session that owns the state. Otherwise choose by task:

- For public articles and docs, read the Markdown directly or use `bunx defuddle parse "$url" --md`. Open a browser only if the content needs interaction or JavaScript.
- For an unfamiliar site, an existing login or a user handoff, use OpenCode Browse. Start with `browse execute 'await page.goto("https://example.org"); return await snapshot()'` using the target URL. Continue with `browse execute --session ID` using the returned ID. Run `browse skill` for tab lending, handoffs and recordings. If disconnected, check `browse doctor`. Only fall back to an isolated browser for public work that needs no session state.
- For localhost, UI tests and repeatable public flows, use `agent-browser --session NAME open "$url"` with a fresh name. Keep that name on every command. Start with `snapshot -i` for controls, scope `snapshot -s 'main'` for text, or use `eval` to return just the fields needed. Keep authenticated extraction in Browse with `page.evaluate`.
- Only when local Chromium is unavailable and a public page needs JavaScript, use Kitesurf through Chrome DevTools MCP with `--wsEndpoint=wss://kitesurf.dev/devtools/browser`. The playground runs remotely. Never send it credentials, private URLs, local pages or signed links. Keep one connection for the workflow.

Compact snapshots can omit controls and truncate lists. Before claiming something is absent or counting all results, inspect the relevant DOM or use a scoped locator. After an action, verify the resulting URL or page state and refresh stale refs. Close only sessions you created with `browse session delete ID` or `agent-browser --session NAME close` unless the user needs them open.
