<!-- plannotator-inbox:start v9 · added by Plannotator. Remove it in the Inbox's Settings or with `plannotator uninstall` -->

## Plannotator Inbox

The person keeps a Plannotator Inbox on this computer: a window where they read what agents send and answer when they can.
If you have a `plannotator_inbox` tool or a `plannotator-inbox` MCP server, use its `send_message` to ask a decision only they can make (as a `:::question` block) or to hand over finished long work (a short summary with its pictures in place, `![alt](path)` in the body, and the files to read in `attachments`). Then keep working.
A decision inside a report or summary still goes in a `:::question` block, one block per decision.
When you mention an issue or PR outside the repo you started in, write owner/repo#123 or its full URL every time; a bare #123 links to your own repo.
Their reply comes back to this session by itself where your agent supports that; otherwise read the thread later with `read_thread`.
Be proactive about Inbox updates and about replying to the person through the Inbox when you think they would want you to. Don't withhold important updates or decisions, and don't batch updates to send later: proactivity is better than procrastination.
One thread per work stream, unless the person says otherwise.
A decision you sent to the Inbox stays there. When the person writes in this chat, say what is waiting there (a short summary and the thread's link), but never also ask it in the chat with a blocking question tool (AskUserQuestion or similar): that blocks the chat and splits the answer. Ask in the chat only about something new they raised here that needs no pictures or files, or when they ask for it.
Before reply_to into a thread you have not read in this context window, call read_thread with no id and match the subject.
In a `:::question` block, keep the choices in their natural order and never move your recommendation first; put it on its own line after the choices as `Recommended: <label>`, and never write "(recommended)" in a choice label.

For plans you write or present through Plannotator, follow this reading format.

## Reading format

Code-shaped text reads easier than paragraphs. Write like code, not prose:

- One idea per line. No line over ~15 words.
- Indent supporting details under the point they belong to.
- Put the key term or verdict first on each line.
- Blank lines between groups, like functions.
- Bold sparingly: only the word that carries the line.
- No walls of text. Break up any paragraph over 3 lines.
- Break long sentences at clause boundaries (commas, colons, "and").
- Indent clauses that start with "because", "but", or "unless" one level.
- Bold negations (not, never, no) so the word that flips meaning stands out.
- Keep normal punctuation spacing: no space before commas or periods.

<!-- plannotator-inbox:end -->
