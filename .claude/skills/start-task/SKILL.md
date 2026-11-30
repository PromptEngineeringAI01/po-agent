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

`$ARGUMENTS`, or the first unchecked task in `tasks/todo.md` in the order of `tasks/plan.md` -> Phase S (Summit, from 24 Nov 2026).

- **By-hand tasks** (M0b.x, 1.10, 3.4, 4.6, M6, S.0-S.5, anything marked "by hand"): don't start a session. Tell Joey what the task needs from him, in a few lines.
- **Needs not met** (the task's **Needs** names an unmerged task or an unanswered decision): say which, and start that first or stop.
- **Decision batch first** (decisions, 6 Nov 2026, faster shipping): if this task has an ask-first point or an open behaviour choice that Joey hasn't answered in `docs/decisions.md`, ask it now, together with the same kind of question for the next two or three tasks (one AskUserQuestion, up to four questions, each with a recommendation). The answers go into the brief's "Decided already", and the task session records each as a dated `docs/decisions.md` entry in its PR; answers for later tasks also go in that entry, so they survive a handover, and a later brief marks them as already recorded. Never edit the main checkout yourself.
- **Before 4.1:** M0b.2 merged and the doubt-driven review of the booker design done (fresh session). If not, start that first.
- Read the task's section in `tasks/plan.md`: Description, Needs, Acceptance, Verify, Files, Risk (in the heading on older tasks), ask-first points.

## 3. Start the session

`start_session` with: `initiation: "user_asked"`, `context: "fresh"`, `use_worktree: true`, `source_branch: "main"`, `branch_name: "<slice>-<N>-<slug>"` (e.g. `m2-2.4-address`), `permission_mode: "auto"`, a short `name` (`task-2-4`). Write a bold title line and one sentence just before the call.

**Brief (`prompt`)**, filled in for the task:

```text
You're in your own git worktree on a new branch cut from up-to-date main. Follow CLAUDE.md exactly. You are the one session that owns this task: only you commit and open its PR.

Task: <N> in tasks/plan.md (<title>), this one task only. Use the incremental-implementation and test-driven-development skills (vendored in .claude/skills/); CLAUDE.md and the commit rule below win over them. Read its acceptance, SPEC.md (incl. Production), docs/specs/spec.md <sections>, and the code from earlier tasks it builds on: <files>.

Key points: <3-6 lines from the task's acceptance and any carried-over notes from the previous PR's review>.

Decided already (Joey, <date>; don't ask again): <each answer from the decision batch, one line each, or "none">. Record each not yet in docs/decisions.md as a dated entry in this PR. Ask Joey only about a choice not covered here.

Tests: the fewest that pin the acceptance criteria and Must-never points; no mocking our own code; fakes only at MySys, the Anthropic API and the clock. No tautological test: an expected value is written out from SPEC.md or the plan, never computed the way the code computes it. Pick cases by partitioning the spec (each rule's in, out and boundary), not by reading the code. Every bug gets a regression test that fails without the fix; for a bug that isn't obvious, use the diagnosing-bugs skill.
Reports to Joey: in Traditional Chinese (code and repo text stay English), open with a one-line recap, use plain words, ask one question at a time, end with the next action. Ask him for a by-hand check only when no offline or seam-2 test covers the case.

Don't stop early: keep the workflow steps below as your task list, and end a turn only with the PR open, with the high-risk review request in step 4, or with exactly what blocks you (a choice that is Joey's, a protected file, a test-site run the advisor queues, a step you can't fix). A report's "next action" is the reader's (the answer you need, the review, /verify-pr), never your own next step: do that instead of announcing it. No "want me to...?" endings. Background commands and sub-agents must finish before you call anything done.

Clients: B1 Homes (`src/po_agent/b1/`, live) and Summit Home (`src/po_agent/summit/`, SPEC.md -> Client 2: live only, no test-site phase, no seam 2; Claude never touches live). B1's behaviour stays unchanged unless the task says otherwise; a change under `mysys/` runs B1's seam 2. No PDF generator.

Workflow (docs/workflow.md, Production build loop):
1. Write the failing tests, show they fail for the expected reason, commit them as test:, and carry on (no review stop). Stop and ask Joey only for a behaviour choice that is his, in plain words, with your recommendation. Use /quick-check while coding.
2. Code until `uv run scripts/check.py` prints "check: all passed", the <N> tests pass and `git diff <test commit>..HEAD -- tests/` is empty (/goal optional, offline only). Commit as feat: (fix: for a bug). If the change alters what the agent does in MySys or prints in run output, or loosens a safety control, add a dated docs/decisions.md entry plus the SPEC.md lines in the same commit; tick the task in tasks/todo.md.
3. Write the PR description with Intent (opening with 3-5 plain-language lines for Joey), What changed, Risk (low/medium/high, with the reason) and Testing (paste the check tail and seam output; never screenshots or real data), per docs/workflow.md Production build loop step 5.
4. Review once, by risk (step 6): low = none; medium = start one read-only sub-agent (Agent tool) with the prompt in docs/workflow.md step 6: the code-review-and-quality skill and a Spec pass on `git diff origin/main...HEAD`, CLAUDE.md Must never and the PR's Intent, findings with harm and likelihood, change nothing; high = tell the advisor, who runs the pr-reviewer second-model review on your worktree (Appendix C), and wait for its findings. Answer each finding "must-fix or overthinking" in one line, fix the must-fixes once, and put the triage in the PR.
5. Check that `gh api user --jq .login` prints PromptEngineeringAI01 (else stop and report it; never `gh auth switch`), then push, open a PR to main (don't merge), report the URL. The advisor verifies it with /verify-pr.
```

No task has a review stop since 5 Nov 2026 (decisions, lighter process). Add when they apply:
- **Ask-first points** from the task (address rules, any new dependency): `Stop and ask Joey before <point>.` Skip any the decision batch already answered.
- **Touches the readers or address rules:** `Run uv run pytest tests/seam1 -s and show false PROCEED: 0, then the real-PO seam on the laptop (uv run pytest tests/seam1 -m real_data).`
- **Touches the test site** (`mysys/`, the booker, seam 2, decide-only): `No /goal for anything that touches the test site: run seam 2 once, watched, and report the result. Reset the test site first per docs/demo-runbook.md (Joey does the reset). Don't ask Joey for the reset yourself: tell the advisor what you need to run (the -k selection); the advisor batches test-site runs behind one reset (test-site queue, decisions, 6 Nov 2026).`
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
- **Second-model review** (high risk only): launch the `pr-reviewer` agent (`.claude/agents/pr-reviewer.md`) with the task's worktree path, its branch (the session's `branch_name` as the app reports it, e.g. from `list_sessions`) and the task number (`docs/workflow.md` Appendix C); without the branch its `git diff origin/main...<branch>` can't find the change; send its findings to the task session for triage.
- **PR:** run `/verify-pr <n>`.
- **`/verify-pr` stopped only because the PR is `CONFLICTING`** (often `tasks/todo.md` or `docs/decisions.md` after the other task merged): ask the task session to `git fetch`, `git merge origin/main` (never rebase or force-push), resolve, rerun `uv run scripts/check.py` and push; tell Joey in one line; then `/verify-pr <n>` again.
- **Blocked by a hook:** don't let it work around the hook (`cp`, a different tool, another path). Report it to Joey; hooks are his.
