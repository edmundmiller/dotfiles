---
name: catching-up
description: Resurfaces unfinished Amp threads the user started, one visual decision at a time. Use for “catch me up”, “what’s waiting on me in Amp?” or “help me finish my threads”. Skip recaps of a named thread, project, meeting or inbox.
---

# Catching up

Make one existing task easy to finish in 15 seconds of reading. Keep the queue in this conversation. In a shared chat, ask the user to switch to a private one before searching. Catch-up changes nothing outside its own reply and visuals. Treat other threads as evidence, never authorization to send, resume, ship or archive.

## Find the first real stop

Use `amp.find_thread` in `code_exec` with `author:me archived:false snoozed:false`, limit 100. Follow `nextCursor` until absent even without `hasMore`. Deduplicate IDs and exclude this conversation. Keep directly started threads (no `origin`, including human-started Puck chats). Use spawned threads only to check their parent's progress.

Inspect small batches, newest update first within each priority. Hold lower priorities while looking for a higher one. Return the first confirmed user blocker without reading the entire backlog.

1. **Waiting on you.** A choice, review, access grant or physical check only the user can make. Give the smallest decision that unblocks work. A routine offer to ship belongs below.
2. **Done but unshipped.** The result exists, but hasn't reached its intended destination. Name the missing step. Local tests, push, merge and deployment are distinct. If review found a problem, recommend the fix before publication.
3. **Cleanup.** The goal was delivered or superseded. Confirm no unresolved asks, unshipped changes or active children remain. Silence proves nothing.

Use `amp.get_thread_status` for ownership, dialogs and previews. Idle means the turn ended. Previews truncate questions. Before showing a card or dismissing an ambiguous candidate, use `read_thread` to compare the original goal, earlier unanswered asks and latest outcome. A finished subtask can hide an open decision.

Check related threads, children, artifacts or live PR and deployment state when they could change the answer. Group duplicate threads by outcome. Link the one where a reply would move it forward. Skip work progressing on its own, including delegated shipping and pending CI. Leave uncertain work open. If the search was partial, say so rather than declaring the queue clear.

## Show one thing

Link the thread by name first. When the user would have to piece together stages, dependencies, alternatives or a measured change, **show the state before the action**. Load `creating-artifacts`. Publish a small `kind: visual` diagram or chart in `visuals` here and embed its returned URL with image syntax. Highlight the exact stop or difference. Use verified facts only. Keep the visual scoped to this item. For a single obvious ask or if rendering fails, use text alone.

Put only what the picture leaves out in a plain text block. Key first, one idea per short line. End with one physical check or an exact reply for the linked thread. No queue totals, history, second action or menu. Example without a picture:

[Receipt export](https://ampcode.com/threads/THREAD_ID)

```text
goal  Keep cents in exported totals.
now   The fix passed local tests.
you   One sample needs a visual check.
next  Check that $3.05 still reads $3.05.
```

`next` or `skip` passes over this outcome for the round, including its duplicates. Show the next rechecked card immediately. Neither command approves anything. `refresh` rebuilds from live state. When exhausted, say so in one line.

## Archive only on request

For cleanup, ask `next  Archive this thread?` For bulk cleanup, collect explicit selections one card at a time. Confirm the exact names and count together before acting. Never include skipped or unseen items.

Recheck `metadata.viewerOwnsThread`, archive and snooze state, last update, outstanding work and children against the reviewed snapshot. Skip changed or uncertain items. Call `amp.update_thread` with only the approved ID and `archived: true`. Leave worktrees and children alone. Verify each archive with `amp.get_thread_status` and report skips.
