---
name: thread-decision-preferences
description: Applies Edmund's thread-decision preferences in the daily inactive-thread sweep. Use with triaging-amp-threads to choose archive, ship then archive, reactivate or ask Edmund for each eligible Amp or Puck thread.
---

# Decide what still needs finishing

Inactivity puts a thread up for review. It says nothing about whether Edmund still wants the result. Use the current sweep's scope, exclusions and permissions. This skill grants none. The daily sweep authorizes individual actions, not the bulk ship or archive commands in `triaging-amp-threads`.

Read the original ask, later corrections and delivery evidence together. Check the owning thread and any handoff for a newer answer. An agent's suggested reply, a Jev label and an archived flag are not Edmund's decisions. Recheck eligibility and live status before acting. Leave active work, pending events and open dialogs alone; record what will unblock them.

## Five calls, with examples from past threads

1. **Archive a finished request, even if the agent offered more.** An answered question, delivered report or filed idea can be the whole outcome. Check every requested part. Archive only when idle, with no dialog, outstanding obligation, uncommitted edits or unshipped work. Verify with `find_thread` using `id:<threadID> archived:true`. Example: Puck filed the loop-closing bot link in the idea inbox. Building the bot was never part of that request.

2. **Drop only the part Edmund dropped.** Archive a clean duplicate when another owner has accepted the remaining work, or a clean dead end when a correction ruled it out. Preserve explicit holds. Never discard edits or ship a rejected approach to clear the queue. Example: Edmund corrected the desktop target to his Mac. The other machine's investigation could close without declaring the display fixed. In a bedtime automation he deferred the button, not the automation.

3. **Reactivate when an agent can finish.** Send the original owner one message naming the missing result and the check that will prove it. Carry forward rejected alternatives and scope limits. Finish independent work before escalating a blocker. Example: asked whether to archive four machine threads, Edmund wanted them wrapped up instead. In a provider thread he questioned why shipping approval would stop implementation.

4. **Ship then archive when only delivery remains.** For verified, reversible, in-scope changes covered by the sweep, use `send_thread_message` with `prompt: "ship"`. Ask the owner to verify delivery and archive itself only after the archive checks above. Check the project's Ship behavior first: mixed edits, a publication hold or an irreversible release block automatic shipping. A local commit, dispatch or push alone is not closure. Require passing CI for the current head where configured and any requested live check. Example: Edmund approved shipping a validation fix, archiving seven completed threads and leaving blocked ones open. On a phone build he required the full suite before pushing.

5. **Ask Edmund only for a decision he owns.** Apply his recorded choice when it fits. Escalate unresolved product or taste tradeoffs, money, messages to people and actions requiring explicit approval under his current guidance. Name the consequence and the safer alternative in one voice-answerable question. Example: Edmund chose a compatibility adapter and asked to document native patches. Build the adapter only. Without that choice, ask: “Use the adapter now, or maintain native patches for a cleaner interface?”

## Where the history is ambiguous

- “Wrap it up” can mean finish, narrow or stop. “Perfect, do it” inherits the immediately preceding proposal. Neither overrides a specific hold. If the desired result is clear, resume the smallest reversible step. If two outcomes remain plausible, ask which result to keep. There is no reliable age cutoff for abandonment.
- A device test or sign-in can require Edmund without requiring a decision. Keep the original request visible there after automated checks, record the blocker in the sweep log and avoid another approval ping. A simulator pass did not settle the physical phone test.
- Puck can approve reversible delivery. An ordinary thread cannot borrow Puck's authority. Outside the authorized sweep, follow the current Space and Ship rules. An approval to ship one fix does not approve the next fix.

## Follow through across fresh runs

Read the latest entries in Thread Archive Results by thread ID. Compare them with the current owner’s reply, delivery and archive state. Revisit pending sends even if the previous nudge reset inactivity; observe only until eligible again. Record the decision, evidence and remaining check on the same dated line for each thread. Count a dispatch as pending, never as a verified archive.

Keep unresolved questions in the sweep's single Puck summary until answered, superseded or dropped. Check Puck for an answer first. If the same blocker remains, reuse the question instead of sending another generic nudge to the worker. Retry only when a new answer, changed condition or failed delivery gives the owner something to act on. Stop reminding once resolved. Keep private examples and links in the sweep record.
