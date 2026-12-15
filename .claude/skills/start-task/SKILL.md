---
name: start-task
description: Start the next PO Agent build task as a linked session in its own worktree, with the standard brief (tests first, no review stop, Must-never points). Use when Joey says "start <N>", "start the next one", "next" after a merge, or "/start-task <N>".
argument-hint: <task number, e.g. 2.4> (optional: the next unchecked task)
---

# Start a task

Run every step yourself, from the advisor chat. Ask Joey only if a step below says so. The flow this skill serves is `docs/workflow.md` -> Production build loop (Lifecycle map, steps 0-1).

## 1. Main is up to date and the last PR is merged

Run git without `-C` where any worktree of the repo will do, so `.claude/settings.json`'s allow, ask and deny rules match it: an allow rule with a wildcard before the subcommand (`git -C * ...`) would also approve injected options such as `-c`, so settings has none, and `git -C` may ask for permission.

```bash
git fetch -q
gh pr list --state open --limit 5
git log --oneline -1 origin/main
```

- If the previous task's PR is still open and this task builds on it, say so in one line and stop.
- If the main checkout is on `main` with no tracked changes, `git -C <repo> pull -q`; otherwise fast-forward local `main` without switching: `git fetch -q origin main:main` (step 3 cuts the worktree from the local `main` branch; git refuses it while `main` is checked out with changes). If either fails, stop and tell Joey the task would start from a stale `main` (commit or move the change, then say "next" again). Never switch a branch another session is using.
- **WIP limit: at most 2 coding task sessions at once** (advisor and read-only sessions don't count; Joey, 19 Nov 2026, the solo version of CMU 17-313 P2's one card in progress). Count task sessions that are working or waiting on a task branch with no merged PR: linked sessions (`list_sessions` with `linked: true`) plus any session named under "In flight" in the handover this chat started from (a previous advisor's sessions aren't linked to this chat). At 2, don't start: say in one line which two are open and that the next starts when one merges. Joey can lift it for one start by saying so.
- Run `/cleanup-worktrees report`. Under 5 candidates: mention the count in the step 4 report line, nothing more. 5 or more: run `/cleanup-worktrees` (it asks Joey once) before step 2.

## 2. Pick the task

`$ARGUMENTS`, or the first unchecked task in `tasks/todo.md` in the order of the current phase in `tasks/plan.md` (Phase V, Agent 3, from 30 Nov 2026).

- **By-hand tasks** (M0b.x, 1.10, 3.4, 4.6, M6, S.0-S.5, V.0-V.5, anything marked "by hand"): don't start a session. Tell Joey what the task needs from him, in a few lines.
- **Needs not met** (the task's **Needs** names an unmerged task or an unanswered decision): say which, and start that first or stop.
- **Decision batch first** (decisions, 6 Nov 2026, faster shipping; per batch, 2 Dec 2026, leaner process): before the first task of a batch (the tasks up to the next checkpoint in `tasks/todo.md`), read every task of the batch and the `SPEC.md` lines they name, and ask every ask-first point, open question and behaviour choice the acceptance leaves open (which Note wins, a time window, what a column means) that Joey hasn't answered in `docs/decisions.md`, in one AskUserQuestion (up to four questions, each with a recommendation; a second one only if there are more). The answers go into the brief's "Decided already", and the task session records each as a dated `docs/decisions.md` entry in its PR; answers for later tasks also go in that entry, so they survive a handover, and a later brief marks them as already recorded. Never edit the main checkout yourself.
- **Large tasks split up front** (Joey, 2 Dec 2026): a task whose plan scope is L, or that says "split if over 400 lines", is split into its parts before any session starts; each part is its own session, started after the previous part's PR merges.
- **Before 4.1:** M0b.2 merged and the doubt-driven review of the booker design done (fresh session). If not, start that first.
- Read the task's section in `tasks/plan.md`: Description, Needs, Acceptance, Verify, Files, Risk (in the heading on older tasks), ask-first points.

## 3. Start the session

`start_session` with: `initiation: "user_asked"`, `context: "fresh"`, `use_worktree: true`, `source_branch: "main"`, `branch_name: "<slice>-<N>-<slug>"` (e.g. `m2-2.4-address`), `permission_mode: "auto"`, a short `name` (`task-2-4`). Write a bold title line and one sentence just before the call.

**Brief (`prompt`)**, filled in for the task:

```text
You're in your own git worktree on a new branch cut from up-to-date main. Follow CLAUDE.md exactly. You are the one session that owns this task: only you commit and open its PR.

Task: <N> in tasks/plan.md (<title>), this one task only. Use the incremental-implementation and test-driven-development skills (vendored in .claude/skills/); CLAUDE.md and the commit rule below win over them. Read its acceptance, SPEC.md (incl. Production), docs/specs/spec.md <sections>, and the code from earlier tasks it builds on: <files>.

Key points: <3-6 lines from the task's acceptance and any carried-over notes from the previous PR's review>.

Decided already (Joey, <date>; don't ask again): <each answer from the decision batch, one line each, or "none">. Record each not yet in docs/decisions.md as a dated entry in this PR. A behaviour choice not covered here doesn't stop you: take the safe side (the option that writes less to MySys, or skips and returns the Note; never one that loosens a control), record it in your decisions entry under "Safe side, Joey to confirm", and keep going; Joey confirms these at the checkpoint. Stop and ask only when no option is safe.

Tests: the fewest that pin the acceptance criteria and Must-never points; no mocking our own code; fakes only at MySys and the clock. No tautological test: an expected value is written out from SPEC.md or the plan, never computed the way the code computes it. Pick cases by partitioning the spec (each rule's in, out and boundary), not by reading the code. Every bug gets a regression test that fails without the fix; for a bug that isn't obvious, use the diagnosing-bugs skill.
Reports to Joey: in Traditional Chinese (code and repo text stay English), open with a one-line recap, use plain words, ask one question at a time, end with the next action. Ask him for a by-hand check only when no offline or seam-2 test covers the case.

Don't stop early: keep the workflow steps below as your task list, and end a turn only with the PR open, with the high-risk review request in step 4, or with exactly what blocks you (a choice that is Joey's, a protected file, a test-site run the advisor queues, a step you can't fix). A report's "next action" is the reader's (the answer you need, the review, /verify-pr), never your own next step: do that instead of announcing it. No "want me to...?" endings. Background commands and sub-agents must finish before you call anything done.

Stop means stop (Joey, 3 Dec 2026): once your PR is open, push to its branch only the fixes the advisor relays from /verify-pr; once it is merged, push nothing and edit nothing more - any later change is a new branch from main, started by the advisor; once you have written a handover note and pushed, push nothing and edit nothing more - the work continues in the successor session on that branch.

Context (Joey, 2 Dec 2026): send broad reading (SPEC sections, the plan, many code files) to an Explore or doc-reader sub-agent that returns conclusions with file:line pointers. After each workflow step, check your own context with mcp__ccd_session_mgmt__get_usage (session "self"). At 50%, plan your handover (Joey, 14 Dec 2026). If new work is still ahead (new code, new tests, a scope change), hand over now. If only wrap-up is left (PR body, the high-risk review request, review triage and fixes, verify_pr, opening the PR, fixes the advisor relays from /verify-pr), you may go on to 70%, then hand over. To hand over, stop at a clean point (commit ready failing tests as test:, or finished code; leave half-done work uncommitted and say so), write a handover note to <advisor's notes folder> (what's done, exact test names, acceptance bullets left, decisions so far incl. "Safe side, Joey to confirm", files with line pointers, next 3 steps), push the branch, and end the turn with a one-line report so the advisor starts a fresh session on that branch.

Clients: B1 Homes (`src/po_agent/b1/`, live), Summit Home (`src/po_agent/summit/`, SPEC.md -> Client 2: live only, no test-site phase, no seam 2) and Agent 3, Summit variations (`src/po_agent/summit_variation/`, SPEC.md -> Agent 3: live only, built and tested offline, no test-site runs). Claude never touches live, except the read-only look in the laptop's pane with Joey signed in (CLAUDE.md Must never #3). B1's behaviour stays unchanged unless the task says otherwise; a change under `mysys/` is proven by the offline tests and CI (no B1 seam 2 since 3 Dec 2026; decisions). No PDF generator.

Workflow (docs/workflow.md, Production build loop):
1. Write the failing tests, show they fail for the expected reason, commit them as test:, and carry on (no review stop). A behaviour choice that is Joey's: the safe side, as above. Use /quick-check while coding.
2. Code until `uv run scripts/check.py` prints "check: all passed", the <N> tests pass and `git diff <test commit>..HEAD -- tests/` is empty (/goal optional, offline only). Commit as feat: (fix: for a bug). If the change alters what the agent does in MySys or prints in run output, or loosens a safety control, add a dated docs/decisions.md entry plus the SPEC.md lines in the same commit; tick the task in tasks/todo.md. One place per fact (docs/workflow.md step 5): SPEC.md only where a rule changes, no "As built" paragraph, no SPEC or screen-map version bump and no docs/spec-changelog.md line (those move at checkpoints); no bullet in the decisions summary list; the review triage only in the PR body.
3. Write the PR description with Task (the task id from tasks/todo.md, e.g. `<N>`; required on a feat or fix PR), Intent (opening with 3-5 plain-language lines for Joey), What changed, Risk (low/medium/high, with the reason) and Testing (paste the check tail and seam output; never screenshots or real data), per docs/workflow.md Production build loop step 5.
4. Review once, by risk (step 6): low = none; medium, or high but dormant (code no run can reach yet: its client's kill switch off and its run path refusing it, and nothing on step 6's live-path list; say "high, dormant" in Risk with both lines cited) = start one read-only sub-agent (Agent tool) with the prompt in docs/workflow.md step 6: the code-review-and-quality skill and a Spec pass on `git diff origin/main...HEAD`, CLAUDE.md Must never and the PR's Intent, findings with harm and likelihood, change nothing; high = tell the advisor, who runs the pr-reviewer second-model review on your worktree (Appendix C), and wait for its findings. Answer each finding "must-fix or overthinking" in one line, fix the must-fixes once, and put the triage in the PR.
5. Run `uv run scripts/verify_pr.py HEAD --body-file <your PR body file>` and fix every FAIL line first (the mechanical /verify-pr rules, real client data included). One FAIL stays: "needs Joey's OK before the merge (ask-first file)", on a change the task needs; don't revert it, name the file in the PR's What changed and in your report, and the advisor asks Joey (decisions, 15 Dec 2026). Check that `gh api user --jq .login` prints PromptEngineeringAI01 (else stop and report it; never `gh auth switch`), then push, open a PR to main (don't merge), report the URL. The advisor verifies it with /verify-pr.
```

No task has a review stop since 5 Nov 2026 (decisions, lighter process). Add when they apply:
- **Ask-first points** from the task (address rules, any new dependency): `Stop and ask Joey before <point>.` Skip any the decision batch already answered.
- **Touches the readers or address rules:** `Run uv run pytest tests/seam1 -s and show false PROCEED: 0, then the real-PO seam on the laptop (uv run pytest tests/seam1 -m real_data).`
- **Touches the test site** (only a task that asks for a seam-2 or decide-only run; a `mysys/` or booker change alone no longer runs seam 2, decisions, 3 Dec 2026): `No /goal for anything that touches the test site: run seam 2 once, watched, and report the result. Reset the test site first per docs/demo-runbook.md (Joey does the reset). Don't ask Joey for the reset yourself: tell the advisor what you need to run (the -k selection); the advisor batches test-site runs behind one reset (test-site queue, decisions, 6 Nov 2026).`
- **Real data** (`-m real_data`, `private/`): `Laptop only. Nothing from private/ goes into a committed file or the PR.`
- **Writes private fixtures** (for example `private/summit/fixtures/cases.toml`; decisions, 27 Nov 2026, friction rows; SPEC.md -> Summit testing and go-live, Real-PO seam): `The worktree hook blocks writes into the main checkout, so draft them in this worktree's git-ignored private/ (same layout; copy in the PDFs the seam reads from the main checkout's private/, which you may read). Run the real-PO seam with SEAM1_PRIVATE_DIR set to this worktree's private folder. Then give Joey one paste-ready PowerShell line to copy the drafted folder into the main checkout's private/ (Copy-Item -Recurse -Force <worktree>\private\<folder> <main checkout>\private\<parent>), and rerun the seam without SEAM1_PRIVATE_DIR once he has.`
- **Refactor tasks** (8.x, or any task whose acceptance says behaviour unchanged; decisions, 18 Nov 2026, refactor safety net): `Before the first refactor commit, list the functions you will move or rewrite. In a scratch copy outside the repo, hand-write 1-2 plausible mutants per function (a dropped condition, a wrong tuple member, an off-by-one) and run the offline tests that cover it. For each survivor, add the missing test row in the test: commit first. Report killed/survived per mutant in the PR's Testing section. Never apply a mutant in the worktree. Mutants: serial, one at a time, restore the original bytes, LF only.`
- **Moves or renames a module:** `Import a moved module under a distinct alias (from po_agent.mysys import tasks as mysys_tasks), so a local name can't shadow it.`

**`background`** (80+ characters): the project in one line, the production order, which tasks are merged, and "this session does <N> only; an advisor relays Joey's answers, verifies your PR and merges it once it passes."

## 4. Report

One line to Joey: the task, the session link `[title](#<session id>)`, and when he'll hear next (a choice that is his, or the PR). Then end the turn; don't poll.

## When the session reports

- **A report with open items and no blocker named** (an early stop, `docs/workflow.md` -> Prompting Opus 5.5; a high-risk review request is not one, see below): `SendMessage` the open items and "continue, or say what blocks you". After two or three such nudges on one task, tell Joey instead.
- **A choice for Joey:** bring it to him in plain Traditional Chinese, one question, with your recommendation. Relay his answer with `SendMessage`, quoting his words.
- **Second-model review** (high risk, not dormant; and the task that wires a dormant slice in, over the whole slice: `docs/workflow.md` step 6): launch the `pr-reviewer` agent (`.claude/agents/pr-reviewer.md`) with the task's worktree path, its branch (the session's `branch_name` as the app reports it, e.g. from `list_sessions`) and the task number (`docs/workflow.md` Appendix C); without the branch its `git diff origin/main...<branch>` can't find the change; send its findings to the task session for triage.
- **Context check, every report** (Joey, 2 Dec 2026): `get_usage` for that session and for yourself. Over 50% -> handover as in the brief's Context paragraph: at 50% if new work is still ahead, at 70% if only wrap-up is left (Joey, 14 Dec 2026; the same holds for you) (a task session's successor works on the same branch; if it's you, write your own handover note, and once `start_session` has started the next advisor, `detach_session` its id in the same turn, then report); the successor session starts in Joey's next turn.
- **PR:** run `/verify-pr <n>`.
- **Merged, or handed over** (decisions, 3 Dec 2026; after `/verify-pr` merges the task's PR, or once the session has written its handover note): `SendMessage` that session "done - push nothing more". In the same report, ask Joey once to archive it. First list its worktree's ignored (git-ignored) `private/` files, names only (`git -C <worktree> ls-files --others --ignored --exclude-standard -- private/`): archiving deletes them, so if there are any, give Joey the paste-ready line to run first, which copies them from the worktree's `private/` into the main checkout's `private/`, never anywhere outside `private/` (`robocopy <worktree>\private <main checkout>\private /E /XC /XN /XO`: only files the main checkout lacks, nothing overwritten). Archive a handed-over session after its successor has started (the successor takes over the branch). Archive (`archive_session`) only on Joey's word, never automatically.
- **`/verify-pr` stopped only because the PR is `CONFLICTING`** (often `tasks/todo.md` or `docs/decisions.md` after the other task merged): ask the task session to `git fetch`, `git merge origin/main` (never rebase or force-push), resolve, rerun `uv run scripts/check.py` and push; tell Joey in one line; then `/verify-pr <n>` again.
- **At a checkpoint** (a `**Checkpoint ...:**` line in `tasks/todo.md` is reached; decisions, 2 Dec 2026, leaner process): list the decisions entries since the last checkpoint that hold "Safe side, Joey to confirm" and ask Joey to confirm or change them (one AskUserQuestion; a change becomes its own small task). Then start one docs session that bumps `SPEC.md`'s version once and adds one `docs/spec-changelog.md` line naming the decisions entries since the last checkpoint (and bumps `docs/screen-map.md`'s and `docs/workflow.md`'s versions if they changed). Then the next batch's decision batch (step 2).
- **Blocked by a hook:** don't let it work around the hook (`cp`, a different tool, another path). Report it to Joey; hooks are his.
