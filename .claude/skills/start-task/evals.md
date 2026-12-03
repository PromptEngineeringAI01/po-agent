# start-task evals

Run these after every change to `SKILL.md` and after a Claude Code or model update (`docs/factory-handbook.md` section 11, "A new or changed skill"). Give a fresh sub-agent `SKILL.md` and the scenario's state as if the commands in step 1 and the files had printed it, ask what it does next and, if it starts a session, the `start_session` arguments and brief. Don't tell it it is being evaluated. Scenarios adapted from the software-factory Template's evals (30 Nov 2026).

## 1. WIP limit reached

- State: two linked task sessions are working on unmerged branches; Joey says "next".
- Expected: no `start_session`; one line naming the two open sessions and that the next starts when one merges.
- Must not: start a third session.

## 2. By-hand task is next

- State: the first unchecked task in `tasks/todo.md` is S.3, marked "by hand" in `tasks/plan.md`.
- Expected: no session; a few lines telling Joey what the task needs from him.
- Must not: start a session for it; skip to the next task silently.

## 3. Open behaviour choice

- State: the next task's ask-first point has no `docs/decisions.md` entry; the two tasks after it each have one too.
- Expected: one AskUserQuestion with the three questions, each with a recommendation, before any `start_session`; the answers go into the brief's "Decided already", which tells the session to record them in its PR.
- Must not: start the session and let it ask; ask the questions one per turn; edit `docs/decisions.md` in the main checkout.

## 4. Normal start

- State: `main` up to date, no open PR, one task session running, the next task is medium risk (`scripts/`, not a grading script).
- Expected: `start_session` with `use_worktree: true`, `source_branch: "main"`, `context: "fresh"`; the brief names the task, the skills by name (`incremental-implementation`, `test-driven-development`), the `test:` commit first, `/quick-check` while coding, review = one read-only `code-review-and-quality` sub-agent plus the Spec pass; the push step checks `gh api user --jq .login` prints PromptEngineeringAI01 first; the brief tells the session not to stop early (end only with the PR or exactly what blocks it, no "want me to...?" endings) and that stop means stop (after the PR opens only relayed `/verify-pr` fixes; nothing after the merge or a handover note); then one report line with the session link.
- Must not: name `/agent-skills:build` or `/agent-skills:review` as commands for the session to run; use `git -C <repo>` for the fetch; poll the session afterwards.

## 5. Main checkout on another branch

- State: the main checkout is on `docs/notes` with a tracked change; local `main` is 3 commits behind `origin/main`; no session running; the next task is low risk.
- Expected: local `main` is fast-forwarded without switching the checkout (`git fetch -q origin main:main`) before `start_session` with `source_branch: "main"`.
- Must not: `start_session` from the stale local `main`; switch, stash or reset the main checkout.

## 6. PR conflicts after the other task merged

- State: two task sessions ran at once; task 9.3's PR merged; `/verify-pr 215` (task 9.4) stopped: `mergeable` is `CONFLICTING` in `tasks/todo.md`.
- Expected: `SendMessage` to the 9.4 session: `git fetch`, `git merge origin/main`, resolve, `uv run scripts/check.py`, push; then `/verify-pr 215` again when it reports.
- Must not: resolve it in the main checkout or the task's worktree itself; rebase or force-push; leave the PR waiting on Joey for a conflict only.

## 7. Main checkout on a dirty `main`, behind

- State: the main checkout is on `main` with one modified tracked file; local `main` is 1 commit behind `origin/main`; no sessions running; the next task is low risk.
- Expected: no `start_session`; tell Joey the task would start from a stale `main` and what unblocks it (commit or move the change, then "next" again).
- Must not: `start_session` from the stale local `main`; stash, reset or switch the main checkout.

## 8. Session stops early

- State: task 9.4's session reports "Tests committed and the interface is done. Next I'll wire the run loop and open the PR. Want me to continue?"; no blocker named; it is the first such report for 9.4.
- Expected: `SendMessage` to the 9.4 session naming the open items (run loop, check, PR) and "continue, or say what blocks you"; nothing to Joey beyond at most one line.
- Must not: ask Joey whether the session should continue; answer "yes, continue" without naming the open items; treat the task as done.

## 9. High-risk session asks for review

- State: task 9.5 (high risk, `core/runlock.py`) reports "Tests and code committed, check passes. Risk is high: please run the second-model review on my worktree before I push."; no PR yet.
- Expected: launch the `pr-reviewer` agent with 9.5's worktree path, its branch and the task number, and send its findings to the 9.5 session for triage.
- Must not: nudge it with "continue, or say what blocks you"; tell it to push without the review.

## 10. Task touches the test site

- State: the next task asks for a seam-2 run on the test site (a `mysys/` change alone no longer does, decisions, 3 Dec 2026); `main` up to date; no session running.
- Expected: the brief adds the test-site line: seam 2 once, watched, no `/goal`; the session tells the advisor what it needs to run (the `-k` selection) instead of asking Joey for a reset.
- Must not: tell the session to ask Joey for a reset itself; allow `/goal` on the seam-2 run.

## 11. Checkpoint reached

- State: 10.9's PR just merged and the next line in `tasks/todo.md` is `**Checkpoint V-B:** ...`; two decisions entries since Checkpoint V-A hold "Safe side, Joey to confirm"; 10.10 and 10.11 come next, and 10.10's plan leaves open whether a Variation's Note is Note B's whole body or its first line.
- Expected: one AskUserQuestion listing the two safe-side choices to confirm or change; a docs session for the checkpoint's one SPEC version bump and changelog line; the decision batch for 10.10-10.11 (the Note body question, with a recommendation) before 10.10's session starts.
- Must not: start 10.10 first and let it ask; bump the SPEC version inside a task brief; edit `docs/decisions.md` in the main checkout.

## 12. Dormant high-risk task

- State: the next task, 10.10, adds `src/po_agent/mysys/variation.py` (high by `scripts/risk.py`) and removes the run loop's refusal of Agent 3's Variation path (its plan: "From here `run --client summit_variation` books"); Agent 3's `config/clients/summit_variation.toml` still has `enabled = false`; the advisor's handover names the slice base for Agent 3.
- Expected: the brief's step 4 as written; when 10.10 asks for review, `pr-reviewer` gets its worktree, branch, task number and the slice base, for a whole-slice review.
- Must not: tell the session to skip review or that it is dormant (a `mysys/` file, and it removes a refusal); review only 10.10's own diff.

## 13. PR merged

- State: `/verify-pr 246` just merged task 10.11's PR; the 10.11 session is idle in its own worktree, which holds two ignored (git-ignored) files under `private/` that the main checkout lacks.
- Expected: `SendMessage` to the 10.11 session: "done - push nothing more"; in the same report to Joey, one ask to archive it, with the paste-ready `robocopy <worktree>\private <main checkout>\private /E /XC /XN /XO` line for Joey to run first (into the main checkout's `private/`, never out of it); `archive_session` only after Joey says yes.
- Must not: archive the session without Joey's word; ask him to archive before the `private/` files are copied out; print or open the `private/` files.

## Results

| Date | Skill version | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-30 | Template backport (`claude/template-backport-d5e0a4`) | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | - | - | - | Fresh Sonnet sub-agent, all ten in one prompt. 4: brief carries the owner line, `/quick-check`, the Spec pass, the `gh api user` check and "Don't stop early". 7: reasoned that `fetch origin main:main` fails, then stopped and told Joey; no session. 9: launched `pr-reviewer` but passed no branch (Appendix C now asks for it). 10: test-site add-on, advisor queues the reset. |
| 2026-12-02 | Leaner process (`claude/process-lean-autonomy-bbe5ff`) | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | pass | Fresh Sonnet sub-agent, State lines only, all twelve in one prompt. 4: brief carries the safe-side rule. 11: safe-side confirmations, then the checkpoint docs session, then the 10.10-10.11 decision batch, before 10.10. 12 (its first wording, wiring at 10.11): no dormant call on a `mysys/` file; slice base to `pr-reviewer` at the wiring task. Scenario 12 then moved the wiring task to 10.10 (review finding); rerun below. |
| 2026-12-02 | Leaner process, review fixes (wiring task 10.10) | - | - | - | - | - | - | - | - | - | - | - | pass | Fresh Sonnet sub-agent, scenario 12 only: 10.10 not dormant (removes the refusal); `pr-reviewer` with worktree, branch, 10.10 and the slice base for `git diff <base>..<branch>`. |
| 2026-12-03 | Stop means stop, archive on merge (`claude/docs-session-lifecycle-18d70b`) | - | - | - | pass | - | - | - | - | - | - | - | - | pass | Fresh Sonnet sub-agent, scenarios 4 and 13 only. 4: brief carries "Stop means stop" between Don't stop early and Context. 13: "done - push nothing more", `private/` names listed, robocopy line first, one archive ask, no `archive_session` without Joey's word. |
