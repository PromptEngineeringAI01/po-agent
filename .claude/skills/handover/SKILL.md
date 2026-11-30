---
name: handover
description: Write a paste-ready handover so Joey can continue PO Agent work in a fresh advisor chat. Only when Joey types /handover.
argument-hint: (optional) the focus or next step Joey wants
disable-model-invocation: true
---
Focus or next step Joey wants (optional): $ARGUMENTS

When to use it: `docs/workflow.md` -> When to clear context (a goal step done, the chat compacted once or more than a day old, or it re-asks decided things).

1. **Gather facts.** Don't guess:
   - `git fetch -q origin`; `git log --oneline --merges -15 origin/main`
   - `gh pr list --state open`
   - `tasks/todo.md`: what's ticked and what's next
   - the "Still open" section of `docs/decisions.md` and the open questions in `tasks/plan.md`
   - the memory index, and the newest plan file in `~/.claude/plans/` if one is referenced in memory
   - linked sessions (`list_sessions` with `linked: true`): any still working or waiting for Joey
2. **Before writing the block:** update the memory files if something durable changed (a new phase, a decision, a preference).
3. **Write one block, at most 20 lines,** in the language Joey used last. Name goals in plain words, not milestone numbers alone:
   - **First line:** "Handover from the previous advisor chat (<date>). Read CLAUDE.md, your memory files and <plan path> first."
   - **Where we are:** what works now, and the merged PR range.
   - **In flight:** open PRs and sessions (with their ids), and anything waiting for Joey.
   - **Next:** the steps in order.
   - **Joey is chasing:** outside answers, accounts, by-hand steps.
   - **Known doc drift,** if any.
   - **How we work:** linked task sessions on a fresh branch from `main` (`/start-task`); the advisor verifies each PR with `/verify-pr`; Joey gets only decisions, protected-path merges (guard, hooks, settings, CI) and tag moves; keep it lean; reply in Joey's language.
   - **Test-site reset:** Joey resets it by hand (`docs/demo-runbook.md`); the advisor batches test-site runs behind one reset (`docs/workflow.md`, step 10).
4. No secrets, addresses, client names, Summit identifiers or PDF text. B1's trial PO numbers and plns are allowed.
5. After the block, outside it (the new chat doesn't need it), one line for Joey: "After pasting this, come back here with the new chat's session id." When he does, message every task session this chat started with that id, so their reports go to one place. This chat merges nothing after the handover.
