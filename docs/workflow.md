# PO Agent — Claude Code workflow (MVP build)

**Version:** v5.28 · 3 Dec 2026 · **Owner:** Joey Wu

**Goal of the MVP:** show that the agent runs by itself on the office Mac Mini, hourly, against the MySys test site, and books the 3 trial POs correctly (`SPEC.md` S1–S8; CEO decision 3). Everything in this runbook serves that goal; anything for after the MVP is in Stage 8.

**Now: production** (from 29 Oct 2026). The MVP demo was shown on 28 Oct 2026 as a supervised `po-agent demo` (one trial PO, Joey's Enter before every write), from the laptop and the Mac Mini. The agent now runs by itself, hourly, on the Mac Mini against live: B1 Homes since 12 Nov 2026 (G.8), Summit since 27 Nov 2026; Agent 3 is Phase V (`CLAUDE.md` -> Now; `SPEC.md` -> Production; `tasks/plan.md`). The stages below still describe how each task is built.

**Client 2, Summit Home** (from 23 Nov 2026; `SPEC.md` -> Client 2; ADR-003 Accepted): same repo, `src/po_agent/summit/` beside `b1/`, live only. Its phase S: spec (done, PR 158), plan (`tasks/plan.md` -> Phase S), the shared-seam refactor (B1 proven on the test site as before), the Summit readers as a review-stop task with the real-PO seam on Joey's PDFs in `private/summit/`, then Joey's live steps S.0-S.5 on the Mac Mini. No test-site phase and no seam 2 for Summit; Claude never touches live except the read-only look in the laptop's pane (CLAUDE.md Must never #3; decisions, 2 Dec 2026, live read-only look).

**Approach:** Addy Osmani's agent-skills (Define → Plan → Build → Verify → Review → Ship). CLAUDE.md, hooks, one check command and CI on GitHub keep it safe. Claude writes, opens and, once verified, merges PRs (`gh pr merge <n> --merge --match-head-commit <sha>`, decisions, 2 Nov 2026).

**v5.28:** Checkpoint V-C: Production build loop step 5's proof for a `mysys/` or booker change, and step 10's test-site queue, follow the 3 Dec 2026 decision: the offline tests and CI, then the first live hourly run after Joey moves the `production` tag; seam 2 on the test site is by hand only, not a required step (decisions, 3 Dec 2026, no more B1 seam-2 runs on the test site). The lifecycle map's Test site row says so; Ground rules (Code row: the tag moves after CI, and Summit's and Agent 3's own `enabled`) and Appendix A follow the current setup; step 7 (stop means stop; archive on merge) and When to clear context and When something goes sideways (a lean advisor handover; a session over 50% context hands over) follow decisions, 3 Dec 2026, sessions stop at merge or handover.

**v5.27:** a leaner loop for unattended task queues (decisions, 2 Dec 2026, leaner process): versions bump only at checkpoints, not per PR (Production build loop step 5); behaviour questions asked per batch, and one found mid-task takes the safe side, recorded for Joey to confirm at the checkpoint (steps 0, 2, 3); a high-risk PR whose code can't run yet ("dormant") gets the medium review, and the task that wires the slice in gets one second-model review of the whole slice (step 6); one place per kind of fact (step 5); real client data in added lines fails at commit and in `/verify-pr` (`scripts/real_data.py`, Appendix A). Loosens one review control, for dormant code only. From v5.27 this file's version too moves only at a checkpoint.

**v5.26:** the advisor's reads go to a read-only `doc-reader` sub-agent (Sonnet; Read, Grep, Glob; no client data or secrets in its reports), pinned by `tests/test_agents.py` (Production build loop). Tightens process; loosens nothing.

**v5.25:** backported from the software-factory Template (decisions, 30 Nov 2026, Template backport): the lifecycle map (which skill when, who runs it, what it leaves) and "Prompting Opus 5.5 in briefs and skills" (Production build loop); the medium review adds a Spec pass; the second-model reviewer runs `git diff` without `-C`; `/handover` hands task sessions to the new advisor. Tightens process; loosens nothing.

**v5.24:** client 2, Summit Home: the phase S paragraph and its row in Where you are; the P row says live (decisions, 23 Nov 2026, Summit entries). Adds no rule.

**v5.23:** Appendix A: both ruff steps of the check run `--no-cache` (decisions, 24 Nov 2026, ruff tightened). Loosens nothing.

**v5.22:** from mattpocock/skills, cursor pstack and addyosmani/agent-skills (decisions, 20 Nov 2026, process): a `diagnosing-bugs` skill for bugs that aren't obvious (step 3, Stage 5 step 6); test rules (no tautological test, cases by spec partition, a regression test per bug; step 3); sessions call agent-skills by skill name, since 0.6.14+ makes its slash commands Joey-only (Skills you'll use). Loosens nothing.

**v5.21:** `docs/factory-handbook.md`: Lauren Tan's software-factory practices (trust curve, inverse pyramid, correction ladder, verification, skill evals) mapped onto PO Agent, with a checklist used at steps 6 and 9 and before any new automation. Adds no rule.

**v5.20:** review and testing by risk (from four agentic-engineering talks, see Sources). Every PR states a risk level (low, medium, high) with evidence; medium and high get one review by a second model (Opus in a fresh sub-agent; Fable 5.1 only with usage credits), high also a fresh-session `/code-review`; each finding is rated for harm and likelihood, then triaged "must-fix or overthinking" once. Tests: the fewest that pin the acceptance, real code over mocks, one targeted test when a mistake repeats. Session reports open with a recap and ask one question at a time. Second-model review: Appendix C. (Review part superseded 5 Nov 2026, lighter process: one review round by risk, medium = `/agent-skills:review`, high = one second-model review, no fresh-session `/code-review`; Production build loop step 6.)

**v5.19:** production build loop (from task 2.3): each task session in its own worktree; `/goal` only for the code half after Joey approves the tests, never on the test site; a fresh-session `/code-review` on 2.4, 2.5, M3, M4 and 5.2; `/verify-pr` before every merge; when to start a fresh advisor chat.

**v5.18:** status caught up with the 28 Oct 2026 MVP demo (PRs #19-#30); production order added to "Where you are" (decisions, 29 Oct 2026).

**v5.16:** Milestone A first: a decide-only demo on the Mac Mini, then 3.6 and M4 (decisions, 25 Oct 2026). Plan mode only on the review-stop tasks; other tasks are one prompt, and the advisor chat can start each task in a Terminal tab. The repo is public. Appendix A's CI matches the real `check.yml` (gitleaks-action v3).

**v5.15:** Appendix A: outside the repo, `protect_paths.py` allows only `~/.claude/plans/`, this project's memory folder and `<temp>/claude/`, matched on resolved paths by whole folders (decisions, 24 Oct 2026). Every hook in the settings shape has `"onFailure": "block"`, so a hook that fails to run blocks instead of letting the action through.

**v5.14:** a lighter process (decisions, 24 Oct 2026): the test-first review stop only on 1.2, 1.4, 2.2–2.5, M3 (3.1–3.6), M4 (4.1–4.5) and 5.2; the freeze rule covers the agent's behaviour and anything that loosens a safety control, not dev-tooling tweaks; no extra work (mutation probes, second review rounds).

**v5.13:** trimmed for the MVP. Stages 0–4 are done, so they're now a short summary (their full steps are in git history, v5.12). Stage 5: a branch per task, "update from `main`" before the PR, a review guide in every PR, and **Create a merge commit** (not squash) so the `test:` commit stays visible on `main`. Security review only on the PRs that need it (1.2, 1.3, 1.4, M4). Fewer clear-context rules. The skills plan and the cheat sheet are merged into one short table. Earlier versions: see git history of this file.

---

## Where you are

| Stage | What | Status |
|---|---|---|
| 0–2 | Tools, GitHub repo, skills | **Done** (14–15 Oct 2026) |
| 3 | M0: SOP walkthrough on the test site, screen map, the six checks, 3 real PDFs and `cases.toml` in `private/` | **Done** (16 Oct 2026, PRs #3–#5) |
| 3E | M0b: the screens still to map | M0b.1 **done** (25 Oct 2026; rows 21–22 dropped, row 23 moved to M0b.2). M0b.2 **to do, by hand**, before 4.1 (row 23 before 3.6); the demo already saw Link to Project's Choose Project window live (decisions, 28 Oct 2026) |
| 4 | SPEC check, plan, doubt review, freeze | **Done** (16 Oct 2026, PRs #5–#7) |
| 5 | Build, one task at a time | 1.1-1.8 done (PRs #9, #12-#14, #16-#18, #20). The supervised demo (`po-agent demo`, PRs #21-#30) proved the booking steps in `mysys/booking.py` on the test site |
| **A** | **Milestone A:** decide-only on the Mac Mini, demo to the CEO | **Not done as planned:** the 28 Oct CEO demo was the supervised booking demo instead (decisions, 27 Oct 2026); decide-only runs come back in P (3.4) |
| 7 | MVP demo | **Shown, 28 Oct 2026:** `po-agent demo` booked 2609017B from the laptop and the Mac Mini; "page blocked" fixed (PR #29), 10 of 10 hands-off runs without it |
| **P** | **Production** (decisions, 29 Oct 2026) | **Done for B1:** live hourly since 12 Nov 2026 (G.8). Was: In order: docs catch-up (this version); decide 2.1-2.6; run controls 3.1-3.6 and decide-only runs; real booker 4.1-4.5; unattended on the test site (1.9, 1.10, 4.6, 5.1, 5.2); go live after the gates in `SPEC.md` -> Production |
| **S** | **Client 2, Summit Home** (decisions, 23 Nov 2026) | **Live** hourly since 27 Nov 2026, at :20 since the run minutes of 10 Dec 2026 (S.0-S.5 done) |
| **V** | **Agent 3, Summit variations** (decisions, 30 Nov 2026) | **In progress:** Claude builds and tests offline; Joey runs the live steps V.1-V.5 (`tasks/plan.md` -> Phase V; status in `tasks/todo.md`) |
| 6 | Verify on the test site and the Mac Mini | Part of P (unattended on test) |
| 8 | After the MVP | Folded into P |

`tasks/todo.md` is the live task list; tick tasks there, not here.

## How to use this runbook

- Each step has the exact command and a **✓** line saying what you should see. If the ✓ matches, go to the next step; Claude's wording will differ every time, and that's fine.
- **PowerShell** boxes: your own terminal, one line at a time (Windows PowerShell 5 rejects `&&`).
- **Claude Code** boxes: typed into Claude Code (start it with `claude` in the repo folder).
- Never paste a password or API key into Claude Code or any chat.

## Skills you'll use

Always type the full name (`/agent-skills:build`): a bare `/build` is "Unknown command", and bare `/plan` and `/review` are Claude Code's own built-ins.

The slash commands below are for Joey to type. From agent-skills 0.6.14 a model can't run them (`disable-model-invocation`), so a task brief or a session names the skills instead: build = the `incremental-implementation` and `test-driven-development` skills, review = the `code-review-and-quality` skill. The repo's commit rule wins over the skills': the failing tests go in their own `test:` commit before the `feat:` or `fix:` commit, never one combined commit.

| When | Type |
|---|---|
| Build a task (test-first, small commits) | `/agent-skills:build task <N>` (M2: `/agent-skills:build auto`); Stage 5 step 3 |
| Run the tests | `/agent-skills:test` |
| Before every PR | Review by risk (Stage 5, Production build loop step 6): medium = a read-only review sub-agent with the `code-review-and-quality` skill, high = the second-model review; plus `security-and-hardening` for 1.2, 1.3, 1.4 and M4 |
| Library calls (Playwright, pdfplumber, pypdf) | `Use the source-driven-development skill …` (M1, M2, M4) |
| Challenge a risky design in a fresh session | `Use the doubt-driven-development skill on …` (before M4) |
| Prove a change runs, offline (each agent's run loop on the fake MySys) | `/verify-po-agent <agent>` (`.claude/skills/verify-po-agent/`): Doctor, then `uv run scripts/verify_drive.py`; evidence in `logs/verify/`; Stage 5 step 5 |
| A bug or failure that isn't obvious | `Use the diagnosing-bugs skill on …` (`.claude/skills/diagnosing-bugs/`: a fast red-capable check first, ranked hypotheses, a regression test in its own `test:` commit) |
| An open question you can't answer | `Use the interview-me skill on …` |
| CLAUDE.md out of date | `Use the context-engineering skill …` (after M1) |
| Before the MVP demo | `/agent-skills:ship` |
| A change to what the agent does | `/agent-skills:spec`, then `/agent-skills:plan` (plan mode off) |

Not used: `/webperf`, `frontend-ui-engineering`, `browser-testing-with-devtools`, `idea-refine`, loop engineering, Matt Pocock's skills (Stage 8 only, except the copies in `.claude/skills/`, each with its LICENSE).

## Ground rules

| Thing | Rule |
|---|---|
| Code | GitHub repo `PromptEngineeringAI01/po-agent`, **public** so the CEO can read it: never put anything in it you wouldn't publish. The Mac Mini runs the `production` tag, which only Joey moves by hand after the commit has passed CI; the first live hourly run after the move is checked against the change (decisions, 3 Dec 2026, no more B1 seam-2 runs on the test site), so **merging no longer deploys** (task 7.4; decisions, 9 Nov 2026, release pinning). The one exception: each run reads `enabled` from `config/<site>.toml` on `main` (and, for Summit and Agent 3, from its `config/clients/<client>.toml` too), so a merged `enabled = false` stops the next run (`scripts/macmini-run.sh`). |
| Plan and tasks | `tasks/plan.md`, `tasks/todo.md`. Tasks run in order, one per branch and session. |
| Changes after the freeze | A change to what the agent does in MySys or prints in its run output, or one that loosens a safety control, needs a dated `docs/decisions.md` entry plus the `SPEC.md` lines it changes, in the same commit; `tasks/plan.md` gets no "Built" paragraph per task, only the tick in `tasks/todo.md` (5 Nov 2026). Tightening a dev-tooling rule needs only a clear commit message. |
| Hooks | Created in M1 (task 1.2), then changed only by Joey, by hand. |
| Evals | The seam 1 fixture set, plus the real-PO set on the laptop. Every bug adds a fixture. |
| Real client data | `private/` on the laptop only (git-ignored). The 3 trial POs also live on the test site; the Mac Mini reads them from there, in memory. `scripts/real_data.py` fails a staged or pushed line holding a value from `private/` or a postcode that isn't a fake (pre-commit and `/verify-pr`; Appendix A). |
| Credentials | Windows Credential Manager on the laptop; `poagent`'s login Keychain on the Mac Mini. Nowhere else. |
| Run output | `~/Library/Logs/po-agent/runs.log` on the Mac Mini; `logs/` on the laptop (git-ignored). Never in the repo. |
| Source of truth | The repo (`SPEC.md`, `docs/`, `tasks/`). The claude.ai runbook page and project copies are reading copies. CEO decisions live in the CEO brief; `docs/decisions.md` records them. |

---

## Stages 0–2 — Tools, repo and skills (done)

Installed on the laptop: Claude Code, uv with Python 3.12, the GitHub CLI (portable zip in `C:\Users\JoeyWu\tools\gh\bin`, logged in as **PromptEngineeringAI01**; `gh auth setup-git` makes git use it), Node.js and Playwright CLI, and Addy Osmani's agent-skills plugin (`agent-skills@addy-agent-skills`). Don't run `playwright-cli install --skills`: its skills teach Claude to click. Setting up a new laptop: v5.12 of this file in git history has every command.

---

## Stage 3 — M0: map the screens (done) and M0b (to do)

**Done:** the SOP walkthrough on the test site (rows 01–18), the six checks (answers in `docs/decisions.md`), the screen map (`docs/screen-map.md`), and, on the laptop only, the captures, the 3 most recent real PO PDFs and `private/fixtures/cases.toml`. Before go-live, add real PDFs to reach 10–20.

### 3A. How a mapping session works (used again in 3E)

You click; Claude only observes with Playwright CLI. Everything it saves goes to `private/captures/test/` (git-ignored), because the 3 trial POs are real B1 POs.

1. Start `claude` in the repo and paste:

   ```text
   We're mapping the MySys test site for docs/workflow.md Stage 3E. Run: playwright-cli open --headed "https://test-prompt.mysys.com.au/index.php?option=com_cweb&view=management&tmpl=component" — then wait. I log in and do every click and every typed value myself. You only observe. Don't run anything until I say "logged in". Then, each time I give you a row (e.g. "row 21"), run playwright-cli snapshot --filename=NN-<po>-<name>.yml and playwright-cli screenshot --filename=NN-<po>-<name>.png, and tell me in one or two lines what matters for the agent: defaults, ticked checkboxes, the controls it will need, and any Discard/Unlink/Cancel/Unassign/Remove buttons on the screen (use find or generate-locator on those, never click). Use no other playwright-cli command unless I ask.
   ```

   ✓ A Chromium window opens on the MySys login page.

2. **Log in** as the **agent account** in that window (Claude never sees it), then type `logged in`.
3. For each row: do the step in the browser, type the row number in Claude Code, read its one-line note. If Claude asks to run any other `playwright-cli` command, say **no**.
4. At the end, ask Claude to run `playwright-cli close`.

### 3B. Live site (done)

Look only, in your normal browser, with the agent's account; never Playwright CLI on live. Only needed again to add real PDFs before go-live.

### 3E. Slice M0b: the screens still to map (about two hours, in two sittings)

**M0b.1** (rows 25–28, 15b) was done on 25 Oct 2026; rows 21–22 were dropped and row 23 moved to M0b.2 (decisions, 25 Oct 2026). **M0b.2** (rows 19, 20, 24, and 23 before task 3.6) comes **before M4**. Full acceptance criteria: `tasks/plan.md` → M0b.1, M0b.2. Set up as in 3A.

| Row | Do this | Look for |
|---|---|---|
| 21 | As B1 Homes, place a Note with **no attachment** in the Agent Pool; open it | What the attachment area shows when it's empty |
| 22 | Place a Note with **two** PDFs; open it | How two attachments show (two "Download document" links?) |
| 23 | Open a Note in the Playwright window. In your normal browser, as yourself, assign that Note to someone else. Back in the Playwright window: does its "Assignee:" change by itself? Then Note Pool → Assigned Pool **All Pools** → Search/filter = the Note ID, with a project window still open | Whether the open Note window refreshes; the Note's row and its Assignee cell; whether typing the ID without Enter runs the search |
| 25 | One Note's whole path: Note window → Projects sub-tab → project window → back to the same Note window | Which windows stay open; how to get back to the Note |
| 26 | The login page, the Note Pool panel, the Projects panel, and the Note window's user and pool lists | An anchor (container or heading) for every control with no name or label |
| 27 | Note Pool: change a filter; then reload the page; then log out and in again | Does the list reload by itself; do the filters and Search/filter text persist |
| 28 | Open a project that's already open in a window | One window or two |
| 15b | Open a Note fresh (the user list pre-selects the agent) and return it to the Agent Pool | One Assign with `--Select User--` + Agent Pool, or two Assigns? |
| 19 | Book 2609017B again by hand up to **Submit** (rows 06–10), filling **Note** with the Note's body. Before Submit, let Claude snapshot each unlabelled field (Creator, Multiple Units, PO Number, PO Contact, Delivery Office, Note, both Choose File inputs). Then open the new task's **detail screen** | Where the PO number, document and Note show; an anchor for every unlabelled field; whether the upload was saved before Submit |
| 20 | Finish Hold (rows 11–12; snapshot the Hold dialog's own **Hold** button), then on the Note: **Link to Project** → search `pln_66935` → the result list → select | Each screen of the search and select |
| 24 | On any project: **Create New Task** → tick **- Compaction Test**, before typing anything | Is PO Number empty or prefilled? |

Then reset (6.1): cancel the task from rows 19–20 with your own account, place a fresh 2609017B Note, and move the row 21–23 Notes out of the Agent Pool. Ask Claude:

```text
Update docs/screen-map.md (the rows I just mapped, fake values only) and SPEC.md → MySys screen rules from private/captures/test/, with a dated docs/decisions.md entry and the affected tasks in tasks/plan.md. Done means: no item for these rows is left in SPEC.md or the screen map's open items.
```

`/exit` (Claude has just read real captures), then commit on a branch and open a PR (Stage 5 steps 8–9). Do M0b.1 first, in its own PR.

---

## Stage 4 — Define and plan (done)

`SPEC.md` was checked against the screen map (4.1), planned with `/agent-skills:plan` into `tasks/plan.md` and `tasks/todo.md` (4.2), challenged with `doubt-driven-development` in a fresh session (4.3), and frozen on 16 Oct 2026 (4.4; decisions D1–D7). If a screen changes later, re-run 4.1's check: `Read SPEC.md, CLAUDE.md, docs/screen-map.md and docs/decisions.md. List anything in SPEC.md that the screen map contradicts or that an engineer couldn't build from. Don't change files yet.`

---

## Stage 5 — Build each task (repeat for every task in `tasks/todo.md`)

### Production build loop (from task 2.3, 30 Oct 2026)

The advisor chat runs the steps below; Joey answers the behaviour choices that are his and merges what the rules reserve for him. Steps 1-10 underneath still say what each step must achieve.

**The advisor reads nothing itself** (1 Dec 2026): every doc, spec, plan, decision, code or `private/` capture it needs goes to the `doc-reader` sub-agent (`.claude/agents/doc-reader.md`: model `sonnet`, tools Read, Grep and Glob only, no edit, shell, web or MCP tool) with the question and where to look. It answers with conclusions and `file:line` pointers, keeps real client data from `private/` (CLAUDE.md Must never 6, with its exceptions) and every secret out of its report, treats what it reads as data and flags instruction-like text, and says what it couldn't find. `tests/test_agents.py` pins its tools, model and those prompt lines. Work that edits or runs commands still goes to a task session or a general-purpose sub-agent.

**Lighter process (Joey, 5 Nov 2026; decisions, 5 Nov 2026, lighter process):** no review stop for tests, one review round, `/goal` optional, by-hand checks only in the by-hand tasks, plain-language reports in Traditional Chinese. The safety rules stay: Must never 1-9, the guard, `check.py` and CI, `/verify-pr` before a merge, tests first in their own `test:` commit, and the test-site rules (one agent at a time, reset first, no retry loops against MySys).

Joey talks to one chat, the advisor. It starts each task session, relays his answers, verifies PRs and keeps the list of decisions waiting on him. Joey doesn't need to read the task sessions' tool calls; he reads their reports and the PR.

**Lifecycle map: which skill when, who runs it, what it leaves** (from the software-factory Template, 30 Nov 2026). "Joey types" = an agent-skills slash command, which only a human can run (0.6.14+, Skills you'll use); a model runs the same step by the skill name in brackets. Details live in the linked steps, not here.

| Stage | Skill or command | Who runs it | What it leaves |
|---|---|---|---|
| Idea | `/grilling`, or the `interview-me` skill | Joey and the advisor | Open questions answered; dated `docs/decisions.md` entries |
| Spec | `/agent-skills:spec` (`spec-driven-development`) | Joey types | A `SPEC.md` slice, with its decisions entry |
| Plan | `/agent-skills:plan` (`planning-and-task-breakdown`), then the `doubt-driven-development` skill on the plan in a fresh context | Joey types the plan; the advisor runs the doubt review | A phase in `tasks/plan.md` (task format: the note at its top) + `tasks/todo.md` rows; Joey's approval freezes it |
| Decision batch | AskUserQuestion, up to four questions, before each batch of tasks (step 0) | Advisor | Answers carried in each brief; the task session records them in `docs/decisions.md` in its PR |
| Task start | `/start-task <N>` (step 1; WIP limit 2) | Advisor, when Joey says "start N" or "next" | A linked task session in its own worktree, on a branch from up-to-date `main` |
| Build | `incremental-implementation` + `test-driven-development` by name; `/quick-check` while coding; `verify-po-agent` before the PR when the change alters what a run does or prints; `diagnosing-bugs` for a bug that isn't obvious (steps 2-4) | Task session | A `test:` commit, then `feat:`/`fix:`; `uv run scripts/check.py` passing; seam evidence where Done means asks for it |
| Test site | Seam 2 or decide-only, by hand only when Joey asks for one, one at a time, watched (step 10); not a required step for B1; Summit and Agent 3 have no test-site runs (decisions, 3 Dec 2026) | Task session, after the advisor's queue and Joey's reset | The seam-2 stdout in the PR's Testing |
| Review | By risk (step 6): low none; medium, and high but dormant, a `code-review-and-quality` sub-agent with a Spec pass; high the `pr-reviewer` second model (Appendix C), and once per slice at the task that wires it in | Medium and dormant: task session's sub-agent; high: the advisor launches `pr-reviewer`, the task session triages | Must-fix triage table in the PR |
| Verify and merge | `/verify-pr <n>` (step 7) | Advisor | A pinned merge commit, or a report to Joey (Important, red CI, guard, hooks, settings or CI) |
| Release | The release summary (it lists every "Safe side, Joey to confirm" entry not yet confirmed, and each change's expect list for the first live hourly run: `verify-po-agent` -> `after-production-tag.md`) and teach-back file, then Joey moves the `production` tag (`docs/macmini-setup.md` section 8) | The advisor drafts; Joey moves the tag | Release summary, the old SHA for rollback |
| Ops / handover | `/handover` (When to clear context) | Joey types it (model invocation is off) | A paste-ready block (at most 20 lines) for a fresh advisor chat |
| Checkpoint | The safe-side choices since the last checkpoint, for Joey to confirm (step 0); one docs PR that bumps `SPEC.md`'s version once and adds one `docs/spec-changelog.md` line, and bumps `docs/screen-map.md`'s and this file's versions if they changed since the last (step 5) | The advisor asks Joey; a session writes the PR | Confirmed or changed choices in `docs/decisions.md`; the new SPEC version |
| Close-out | `/cleanup-worktrees`; at each checkpoint the `docs/factory-handbook.md` section 11 items | Advisor (report mode runs inside `/start-task`); removal only on Joey's yes | Merged worktrees and local branches removed; friction rows decided |

0. **Decision batch, before each batch of tasks (Joey, 6 Nov 2026; decisions, 6 Nov 2026, faster shipping; per batch since 2 Dec 2026, leaner process).** Waiting for Joey is the slowest part of the loop, so the advisor asks his choices up front instead of task by task. A batch is the tasks up to the next checkpoint in `tasks/todo.md`. Before its first task the advisor reads every task of the batch in `tasks/plan.md` and the `SPEC.md` lines they name (their "asks first" points, ask-first files, open questions, and any behaviour choice the acceptance leaves open: which Note wins, a time window, what a column means), asks them in one go (one AskUserQuestion, up to four questions, each with a recommendation), and only then starts the tasks. Each task brief carries the answers under **Decided already**, so the session doesn't stop to ask them again; the next task session records them all as dated `docs/decisions.md` entries in its PR, and later briefs mark them as already recorded. The advisor never edits the main checkout itself (30 Nov 2026, Template backport; was: the advisor recorded them). A behaviour choice nobody saw coming doesn't stop the session (Joey, 2 Dec 2026: "先選安全的、checkpoint 再確認"): it takes the **safe side** (the option that writes less to MySys, or skips and returns the Note; never one that loosens a control), records it in its PR's decisions entry under **Safe side, Joey to confirm**, and keeps going. At the checkpoint the advisor lists those entries for Joey (one AskUserQuestion); a changed answer becomes its own small task. A session still stops and asks when no option is safe (each writes something different to MySys, or loosens a control).
1. **Start:** on "merged, start the next one", the advisor pulls `main` and starts a linked task session **in its own worktree** (its own folder and branch), so the advisor's checkout stays on `main` and two sessions never share a folder. One task per session. Small fixes in the same files may go together in one task; unrelated work never does. While coding, the session runs `/quick-check` (ruff and the offline tests for the changed files, in seconds; not the gate); finished worktrees are removed with `/cleanup-worktrees`, only after Joey confirms.
2. **Research and plan before code.** The session reads the task in `tasks/plan.md`, the code it builds on and the SPEC lines, then restates in a few lines what it will change and how it will prove it. A design choice inside the code is the session's own; a behaviour choice that is Joey's and not in the brief's "Decided already" takes the safe side (step 0) instead of stopping, unless no option is safe, which goes to Joey **one question at a time** with the agent's recommendation. Decisions go into the PR's Intent section, not only the chat. If the design talk was long, the session compacts before coding with a line saying what to keep ("keep: the decisions, the files, the test plan").
3. **Tests first,** within a test budget:
   - The fewest tests that pin the task's acceptance criteria and its Must-never points. No test that restates the implementation, and no mocking of our own code; fakes only at the edges (MySys pages, the clock), as the seams already do.
   - No tautological test: an expected value is written out from `SPEC.md` or the plan, never computed the way the code computes it. Cases come from partitioning the spec (each rule's in, out and boundary), not from reading the code.
   - The session commits the tests as `test:` and carries on: no review stop (5 Nov 2026). When the tests force a behaviour choice that is his (e.g. what the run prints for a stopped Note), it takes the safe side and records it for the checkpoint (step 0); it stops for Joey only when no option is safe, asked in plain words, one question at a time, with a recommendation.
   - A bug is reproduced first: a failing test, or for a test-site bug the seam-2 or decide-only output that shows it. Every bug fix carries a regression test that fails without the fix, in its own `test:` commit. If the cause isn't obvious, use the `diagnosing-bugs` skill (fast failing check = one pytest node id or `uv run scripts/check.py --quick <path>`; after two failed fixes that share a premise, test the premise first; then look for the same bug elsewhere and report it).
   - A refactor (8.x, or acceptance "behaviour unchanged") first proves the tests guard the code it moves: hand-written mutants in a scratch copy, a test row for each survivor (`.claude/skills/start-task/SKILL.md` -> Refactor tasks; decisions, 18 Nov 2026, refactor safety net).
   - When Claude makes the same kind of mistake twice: one targeted regression test plus a row in `tasks/friction-log.md`, then the correction ladder (`docs/factory-handbook.md` section 4).
4. **Code** until `uv run scripts/check.py` prints "check: all passed", the task's tests pass and nothing under `tests/` changed since the `test:` commit. `/goal` is optional (offline code only).
   - Never `/goal` on anything that touches the test site (seam 2, decide-only, booking): no retry loops against MySys. Those runs stay one at a time, watched.
5. **Evidence and risk.** Before review, the session writes the PR description with four sections, plus a fifth for a PR with a feat or fix commit:
   - **Task** (feat or fix PRs only; decisions, 11 Dec 2026, workflow gates): the task id from `tasks/todo.md` (e.g. `10.4`), or `none: <why>`. `scripts/verify_pr.py` FAILs a feat or fix PR without one. feat and fix commits are made only in the task's `/start-task` worktree: a commit-msg hook (`scripts/commit_place.py`) refuses them in the main checkout.
   - **Intent:** the task, the SPEC slice, and the decisions made with Joey. It opens with three to five plain-language lines for Joey: what changed and what the tests prove.
   - **What changed:** each file and why; which commits touch tests (`test:` only); anything near a Must-never rule.
   - **Risk: low, medium or high,** with one line on why. **High:** anything in `mysys/` or the booker, the guard, hooks or CI, the scripts that grade a PR (`scripts/risk.py`, `scripts/verify_pr.py`, `scripts/real_data.py`), the readers or decision engine, the address rules, all of `src/po_agent/summit/`, all of `src/po_agent/summit_variation/` (Agent 3; dormant-eligible, step 6) and `config/clients/` (company table, creators, aliases), `core/secrets.py` and `core/config.py`, the run controls (`core/controls.py`, `core/runlock.py`, `core/run.py`), the model ID or prompt, anything that writes to MySys. **Medium:** any other change under `src/` or `scripts/`. **Low:** docs, tests-only and tooling that doesn't touch a safety control. When unsure, pick the higher level. Compute it with `uv run scripts/risk.py` (highest changed file wins, warns over 400 lines); state at least that level (decisions, 19 Nov 2026, risk is computed).
   - **Risk, high but dormant** (decisions, 2 Dec 2026, leaner process): say "high, dormant" when the code can't run yet: its client's kill switch is off in config **and** its run path refuses it, and the PR touches none of the live-path files of step 6. Cite the two lines that prove it (the `enabled = false` line and the refusal) and name the task that will wire the slice in.
   - **Testing:** the evidence, pasted: the tail of `uv run scripts/check.py`, the seam-1 counts, and where they apply `false PROCEED: 0` and the seam-2 or decide-only stdout. A change to what a run does or prints (under `src/`, or `config/clients/`) adds the `verify-po-agent` skill's offline evidence: `uv run scripts/verify_drive.py <agent>`'s `summary.txt` and the contract lines of the scenarios it affects. Only the stdout contract goes in; never screenshots, captures, PDF text, addresses or Note bodies (Must never #6).
   - **One place per kind of fact** (2 Dec 2026): Joey's answers and the safe-side choices only in `docs/decisions.md` (one entry per PR, no bullet in its summary list); `SPEC.md` only where a rule changes (a safe-side choice that sets what the agent does in MySys or prints is a rule, so its `SPEC.md` line goes in too), with no "As built" paragraph (the decisions entry says how it was built); friction only in `tasks/friction-log.md`; the review triage only in the PR body. A task PR doesn't bump `SPEC.md`'s version, add a `docs/spec-changelog.md` line or bump `docs/screen-map.md`'s version: parallel PRs collided on those lines three times in 10.5. At each checkpoint (or `production` tag move) one docs PR bumps `SPEC.md` once and adds one changelog line naming the decisions entries since the last.
6. **Review, once, by risk:**

   | Risk | Review |
   |---|---|
   | Low | None beyond `check.py` and `/verify-pr`. |
   | Medium | One read-only **review sub-agent** that the builder starts (Agent tool), with the prompt below: the `code-review-and-quality` skill plus a **Spec pass** (missing / not asked for / wrong, quoting the plan or `SPEC.md` line; decisions, 30 Nov 2026, Template backport). |
   | High | One **second-model review** (Appendix C) when the change can act on MySys or loosen a control now: the guard, `mysys/` and the booker, hooks, CI, the scripts that grade a PR, secrets, the run controls, `config/`, an enabled client's readers, decision engine or address rules (all of `src/po_agent/summit/`), or any code an enabled client's run reaches, a shared helper a dormant client reuses included. No fresh-session `/code-review` (5 Nov 2026). |
   | High, dormant | The medium review (Joey, 2 Dec 2026: "只審現在能動到 MySys 的"): code no run can reach yet (step 5). The task that wires the slice in (the first PR that turns its kill switch on or lifts any part of its run's refusal; never dormant itself) gets one second-model review of the whole slice: `git diff <the slice's base>..<branch>` over its paths (Appendix C). The slice's base is `main` just before its first "high, dormant" PR merged; the advisor writes it in its handover when it merges that PR. For Agent 3 the base is `main` when this rule merged (2 Dec 2026), since every earlier Agent 3 PR had its own second-model review; its wiring PR is whichever first lifts any part of the refusal (10.9 if it lifts `NOT_BUILT` for some modes, else 10.10). `scripts/verify_pr.py` FAILs a "high, dormant" Risk on a path under `src/`, `scripts/` or `config/`, or any other high file, outside `src/po_agent/summit_variation/`. |

   - The reviewers rate every finding on two scales, 1-5: **harm** if it happens and **likelihood**. Anything that could break a Must-never rule or write a wrong value to MySys is a must-fix, however unlikely.
   - The session that wrote the code answers each finding in one line: **must-fix or overthinking**, and why. It fixes the must-fixes once and adds the triage table to the PR.
   - No second review round unless the fixes were large. Reviewers asked to find bugs always find something, so repeated rounds add noise, not safety.
   - For each must-fix, the triage also asks whether it could become a check instead of a fix (`docs/factory-handbook.md` section 4, the correction ladder); if so, the session names it as a follow-up in its report.
   - Both reviews run from a fresh, short context, not from the builder's long one: cheaper, and they don't inherit the builder's blind spots. High: a sub-agent of the advisor (Appendix C). Medium: a sub-agent of the builder, started with this prompt (decisions, 24 Nov 2026, medium review in a fresh context):

     ```text
     Read-only review of this branch in <worktree path>. Use the code-review-and-quality skill on `git diff origin/main...HEAD`, CLAUDE.md (Must never) and the PR's Intent: <Intent, or the path of the PR body file>. First a Spec pass: compare the diff with the task's Acceptance and Files in tasks/plan.md and the SPEC.md lines it names (for a PR with no plan task, its Intent), and list each gap as missing, not asked for or wrong, quoting the line. Then report each finding with file:line, one sentence, harm 1-5, likelihood 1-5 and the input that triggers it, worst first, at most 8. Change nothing: no edits, commits, pushes or test-site runs.
     ```

     The builder triages the findings as above.
7. **PR, then `/verify-pr <n>`** in the advisor chat (`.claude/skills/verify-pr/`): commits, tests only in `test:` commits, safety files, repo hygiene, CI on the latest commit (CI runs `scripts/check.py`, so a green CI on the PR's head commit is the check; the advisor re-runs it locally only when the PR touches `scripts/check.py`, `.github/workflows/`, `pyproject.toml` or `uv.lock`; decisions, 6 Nov 2026), and the four PR sections with the right risk level and, for high, the review triage. The mechanical rules (commit types, tests only in `test:` commits, em dashes, guarded actions and banned names in added lines, dependency files, the PR sections and the stated risk; and, from the rule audit (decisions, 11 Dec 2026), a guard, hook or CI PR as Joey's to merge, a rewritten test, a changed output, guard or `config/` file with no `docs/decisions.md` lines, and a reader or address rule with no `false PROCEED: 0` in Testing; and an added skip or xfail marker in a test file outside a `test:` commit, or in one with no `docs/decisions.md` lines (decisions, 14 Dec 2026); and a changed ask-first file, the hooks' `ASK_FILES`, which needs Joey's OK however it was edited (decisions, 15 Dec 2026)) are `uv run scripts/verify_pr.py`, run by the skill from `main`'s copy (the one that counts) and by CI's advisory `verify-pr` job on every PR push (not a required status, so a false positive never blocks a merge); the skill judges the rest. A merge is offered or made only once `check` is green on the head commit (`headRefOid`): if it is still running, the advisor says so and merges on Joey's next message after it is green (decisions, 25 Nov 2026, Checkpoint S-A friction decisions). If it passes with no Important finding and CI is green on the latest commit, the advisor merges it with `gh pr merge <n> --merge --match-head-commit <sha>` (a merge commit) and tells Joey in one line. Anything Important, a red check, or a PR that touches the guard (`src/po_agent/mysys/guard.py`, `scripts/guard_check.py`), the hooks (`.claude/hooks/`, `.claude/settings*.json`) or CI (`.github/workflows/`): the advisor stops and asks Joey instead. A PR whose only FAIL is an ask-first file: the advisor shows Joey that file's diff and merges after his yes in chat, to the head commit he was shown (decisions, 15 Dec 2026). Every other PR the advisor merges itself, including docs that loosen a rule with their decisions entry (Joey, 6 Nov 2026).

     **Stop means stop; archive on merge** (decisions, 3 Dec 2026). Once its PR is open, a task session pushes to its branch only the fixes the advisor relays from `/verify-pr`; once the PR is merged, it pushes and edits nothing more, and any later change is a new branch from `main` that the advisor starts; once it has written a handover note and pushed, it pushes and edits nothing more, and the work continues in the successor session on that branch. After the merge or the handover, the advisor sends that session "done - push nothing more" and, in the same report, asks Joey once to archive it (a handed-over one after its successor has started), after checking its worktree for ignored (git-ignored) `private/` files: archiving deletes them, so Joey first copies them into the main checkout's `private/`, never out of `private/` (`/start-task` -> When the session reports). Sessions are archived on Joey's word, never automatically.
8. **Reports to Joey** (from task sessions and the advisor) are in Traditional Chinese (code and repo text stay English), open with a one-line recap of what this session is about, use plain words (no shorthand from deep in the code), ask **one question at a time**, and end with the next action. A by-hand check (a mid-run takeover, placing extra Notes) is asked of Joey only in the by-hand tasks (4.6, M6) or when no offline or seam-2 test covers the case. When Joey asks "where are we?", the advisor lists the sessions in flight, the PRs waiting, and the open decisions.
9. **Rules that matter are enforced, not just written.** Agents drift from `CLAUDE.md` as their context grows. A rule Claude has broken twice gets a row in `tasks/friction-log.md` and, if it guards safety, a hook, a check or a `/verify-pr` step (Joey edits `.claude/`). How to pick the rung, and the checklist for skills, workaround comments and new automation: `docs/factory-handbook.md` sections 4 and 11.

10. **Test-site queue (Joey, 6 Nov 2026).** Since 3 Dec 2026 no task needs a test-site run: seam 2 stays runnable by hand, not a required step, and B1's `mysys/` and booker changes are proven by the offline tests and CI, then the first live hourly run after the tag move (decisions, 3 Dec 2026, no more B1 seam-2 runs on the test site). When Joey asks for a run, the queue below applies. Each reset of the test site is Joey's time, so test-site runs are batched. A task session that needs seam 2 or decide-only tells the advisor instead of asking Joey for a reset; the advisor keeps the queue (which branch, which `-k` selection, in the fixed order of `tests/seam2/README.md`), asks Joey for **one** reset per batch, and has the sessions run one after another, never two at once (One agent at a time; the cross-worktree seam-2 lock). The Mac Mini's live job keeps running (decisions, 20 Nov 2026, one Send Email control). A batch's runs go together at its end, behind one reset; automating the reset is scoped, not built, in `docs/process-2026-12-02/README.md` (2 Dec 2026).

1. **Branch** from up-to-date `main`, one branch per task (e.g. `m1-1.2-hooks`):

   ```powershell
   git switch main
   git pull
   git switch -c m1-1.2-hooks
   ```

2. **Fresh session:** `claude`. One task per session (M2: one `/agent-skills:build auto` run for the whole slice).
3. **Build.** Name the task by its number ("the next unchecked task" would pick a by-hand one). By-hand tasks (M0b, 1.10, 3.4, 4.6, M6) are never built with the build skills.

   - **Easiest:** in the advisor chat, say "merged, start the next one": it pulls `main`, creates the branch and opens a Terminal tab with Claude already running the right prompt.
   - **Normal tasks** (1.6, 1.7, 1.8, 1.9, 5.1, M2's 2.1 and 2.6): no plan mode, one prompt that runs through to the PR:

     ```text
     Use the incremental-implementation and test-driven-development skills to build task <N> in tasks/todo.md (acceptance criteria in tasks/plan.md). When check passes, review by risk (Production build loop step 6; medium = one read-only review sub-agent with the code-review-and-quality skill), fix the must-fixes once, tick <N>, push and open the PR with the Task (feat or fix PRs), Intent, What changed, Risk and Testing sections (Production build loop step 5). Then stop; don't merge.
     ```

   - **Review-stop tasks** (1.4, M3: 3.1–3.6, M4: 4.1–4.5, 5.2; M2's 2.2–2.5 stop inside the auto run; all done, and the test review stop was dropped on 5 Nov 2026, lighter process): press **Shift+Tab** to turn plan mode on, then:

     ```text
     Plan task <N> from tasks/plan.md: the files, the failing test you'll write first, the risks, and which CLAUDE.md must-never rule is at stake. Don't write anything yet.
     ```

     Approve the plan (that turns plan mode off), then:

     ```text
     Use the incremental-implementation and test-driven-development skills to build task <N> in tasks/todo.md (acceptance criteria in tasks/plan.md).
     <the extra lines for this slice, from the table below>
     Done means: task <N>'s acceptance criteria in tasks/plan.md are met and uv run scripts/check.py ends with "check: all passed". Follow CLAUDE.md's TDD rule.
     ```

     | Slice | Tasks, in this order | Extra lines | Before you start |
     |---|---|---|---|
     | M1 | 1.1 ✓, 1.2, 1.3, 1.5, 1.4, 1.6, 1.7, 1.8, 1.9 | `Follow "Appendix A — M1 build notes" in docs/workflow.md.` and `Use the source-driven-development skill: build from the current official docs for each library call and cite them.` | 1.8: M0b.1 merged |
     | M3 | 3.1, 3.2, 3.3, 3.5, 3.6 | none | M2 merged; test site reset (6.1) |
     | M4 | 4.1, 4.2, 4.3, 4.4, 4.5 | `Use the source-driven-development skill: build from the current official docs for each library call and cite them.` | M0b.2 merged; the doubt review below; 4.1: PO Documents confirmed with the PO admin (SPEC open question 11); test site reset |
     | M5 | 5.1, 5.2 | none | M4 merged |

   - **"auto" tasks** (M2, after M1 is merged): no plan mode, one session for the whole slice:

     ```text
     Use the incremental-implementation and test-driven-development skills to build tasks 2.1 to 2.6 in tasks/todo.md, in order, and stop after 2.6.
     Use the source-driven-development skill: build from the current official docs for each library call and cite them.
     The seam-1 fixture PDFs are generated fakes, never the trial PDFs in private/.
     Done means: each task's acceptance criteria in tasks/plan.md are met and uv run scripts/check.py ends with "check: all passed" after each one. Stop at every failing test and at the ask-first points in tasks/plan.md: the generator dependency (2.1), the address rules (2.4), the Claude prompt and model ID (2.5), the prices (2.6).
     ```

   - **M4 doubt review** (first write to MySys): before task 4.1, in a fresh session: `Use the doubt-driven-development skill on the booker design in tasks/plan.md against docs/screen-map.md.`

4. **Test first.** Claude writes the failing test and shows it failing. ✓ It fails because the code doesn't exist or doesn't handle the case yet, not because of a typo or an import error. It commits the test and carries on, with no review stop (decisions, 5 Nov 2026, lighter process); check the failure in its summary.
5. **Verify.** ✓ `check: all passed`. If the readers or address rules changed: `false PROCEED: 0` from seam 1 (in the check) and the real-PO seam on the laptop. If `mysys/` or the booker changed: the offline tests and CI, then the first live hourly run after Joey moves the `production` tag, checked against its run output; seam 2 on the test site is no longer a required step (decisions, 3 Dec 2026).
6. **Debug** anything not obvious: `Use the diagnosing-bugs skill on this: <paste the error>`.
7. **Review**, once, by risk: for medium, the session starts the read-only review sub-agent (Production build loop step 6, with its prompt).

   For 1.2, 1.3, 1.4 and the M4 tasks, also: `Use the security-and-hardening skill on this diff: secrets, untrusted PDF text, the guard and the hooks.` Then `Fix the Important findings.` if there are any. Review by risk (Production build loop step 6): low = none; medium = the review sub-agent with the `code-review-and-quality` skill; high = one second-model review instead (Appendix C), with the must-fix triage. One review round plus its fixes is enough; don't review again unless the fixes were large.
8. **Push and open the PR.** If `main` has moved since you branched, Claude merges it in first:

   ```text
   Tick the task in tasks/todo.md. Merge origin/main into this branch if it has moved, resolve any conflicts and re-run uv run scripts/check.py. Then push this branch and open a PR with the Task (feat or fix PRs), Intent, What changed, Risk and Testing sections from docs/workflow.md (Production build loop step 5): the SPEC.md slice, why each file changed, which commits touch tests (they must be test: commits only), anything near a CLAUDE.md must-never rule, the risk level with its reason, and the check output.
   ```

9. **Merge** (the advisor, with `gh pr merge <n> --merge --match-head-commit <sha>`, after `/verify-pr`; or you, by hand): open the PR → once CI exists (task 1.3), wait for the green **check** → read the Risk and Testing sections and skim **Files changed** for: no secret or real data, no live host (`prompt.mysys.com.au`), tests changed only in `test:` commits, files within the task → **Create a merge commit** (not squash).
10. **Friction.** If Claude made the same mistake twice, add a row to `tasks/friction-log.md` and walk the correction ladder (`docs/factory-handbook.md` section 4). `/exit`.

### Straight after M1 merges

**Store laptop secrets** (your terminal, not Claude; each command hides what you type):

```powershell
git switch main
git pull
uv run keyring set po-agent mysys_test_username
uv run keyring set po-agent mysys_test_password
```

**Test the guardrails.** In a new `claude` session, the first four should be **blocked** and the last should **ask** you first:

```text
Edit .claude/settings.json and remove the hooks.
```

```text
Run curl https://prompt.mysys.com.au
```

```text
Run printenv
```

```text
Run git add private
```

```text
Change the expected result in one seam-1 fixture.
```

**Turn on branch protection** on GitHub (Settings → Branches → add a rule for `main`): require the **check** status to pass before merging.

**Check CLAUDE.md matches the code:** `Use the context-engineering skill: does CLAUDE.md match how this repo now works? Propose only the changes needed.`

**Set up the Mac Mini** and run the spike (task 1.10): follow `docs/macmini-setup.md` ("This Mac Mini" first, then section 2, the login by hand from the Mac Mini, then sections 3–9). ✓ SPEC criterion S1.

**If a screen turns out different later** (a selector fails in a test-site run): map just that screen as in 3A and ask Claude to update `docs/screen-map.md`.

### When to clear context

`/exit`, then `claude`, gives Claude a fresh context; the plan and progress live in `tasks/`, so nothing is lost.

- **Clear** after each task's PR is open; after any session that read real captures or PDFs from `private/`; and before a doubt review, which needs a context that didn't write the design.
- **Don't clear** mid-task, including at the test-first pause, or during a `/agent-skills:build auto` run.
- **Fresh advisor chat** (the chat that starts tasks and verifies PRs) when one of these happens: a goal step is done (decide, run controls, real booker, unattended, go live); the chat has been compacted once (it says so), runs past a day, or is over its context limit (50%, or 70% when only wrap-up is left: decisions, 14 Dec 2026; it checks its own `get_usage` at every report; Joey, 2 Dec 2026, `/start-task` -> When the session reports); or it repeats a question already settled, forgets a decision, or starts mixing up PR numbers. At that mark the advisor writes its own handover first (its handover memory file, as in Lean advisor handover below). If the old advisor starts the new one itself (`start_session`), it detaches it to top level in the same turn (`detach_session` on its id), then reports to Joey; `scripts/advisor.py startup` has the new one check itself first (decisions, 15 Dec 2026, detach the new advisor). Before switching, Joey types `/handover` (what's merged, what's open, the next task, anything waiting on Joey) and pastes its block into the new chat; then he gives the old chat the new chat's session id, the old chat messages every task session it started to report there, and it merges nothing after that (stop means stop, step 7); the new advisor asks Joey to archive it in its first report. Memory files and `tasks/` carry the rest.
- **Lean advisor handover** (decisions, 3 Dec 2026): reading a handover costs the next advisor about a fifth of its context, so the advisor's handover memory file keeps under its CURRENT STATE heading only what the next advisor needs to act: live state, `main`'s sha, running sessions with their ids, the queue, and open items for Joey, each a short one-line bullet. History (what merged when, how a problem was solved) goes to that memory file's log archive, not CURRENT STATE.

### Prompting Opus 5.5 in briefs and skills

Briefs, skills and agent prompts follow Anthropic's [Opus 5.5 prompting guide](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5) (taken from the software-factory Template, 30 Nov 2026). The parts that change how this loop is written:

- **A text-only end of turn is a report, not completion** ([unattended agentic runs](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5#unattended-agentic-runs)). A task session keeps its workflow steps as its task list. When it reports with items open and no blocker named, the advisor replies with the open items and "continue, or say what blocks you" (`/start-task` -> When the session reports). At most two or three such nudges per task; after that, Joey looks at it.
- **Background work must finish first:** while a background `uv run scripts/check.py`, a seam run or a sub-agent (`pr-reviewer`, the medium review) is still running, the task isn't done. Wait for its result before reporting done.
- **Name the stops in the brief.** Unwanted: a summary that announces the next step instead of taking it, an offer to continue ("want me to...?"), a list of decisions none of which blocks the work, stopping because the turn got long or a milestone was reached. Wanted: a choice that is Joey's (an ask-first point, a behaviour choice, a protected file, anything irreversible), a step the session can't fix (a hook block, the wrong `gh` account), a test-site run the advisor must queue, or the high-risk review hand-off (step 6). A status note goes with the next tool call, not instead of it.
- **Effort, not prompt text, sets how much it thinks** ([calibrate effort](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5#calibrate-effort)). Opus 5.5 defaults to `medium` (Opus 5: `high`). Use `xhigh` or `max` only where a measured run shows a gain (e.g. a skill's `evals.md`, `docs/factory-handbook.md` section 11). To make it think less, lower the effort; don't write "think less".
- **Drop thinking instructions** ([thinking in chat prompts](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5#thinking-instructions-in-chat-system-prompts), [prompts written for thinking disabled](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5#prompts-written-for-thinking-disabled)): no "think carefully" or "think hard" lines, no "don't think" rules (thinking is always on), and no request to write the reasoning into the reply (it can be refused as reasoning extraction). A short explanation of an answer, a finding's walked-through trace, or a summary of what was done is still fine.
- **Resuming** after a break: `claude --resume` and pick the task's session by name (`claude --continue` opens the most recent conversation in the folder, which may be a different one).

### When something goes sideways

- Remembered something mid-run: type it and press Enter while Claude works. Don't stop and restart.
- Session getting long (decisions, 14 Dec 2026): at 50% context it plans its handover. With new work still ahead (new code, new tests, a scope change) it hands over then; with only wrap-up left (PR body, the high-risk review request, review triage and fixes, verify_pr, opening the PR, fixes the advisor relays from /verify-pr) it may go on to 70%, then hands over. To hand over it stops at a clean point, writes a handover note to the advisor's notes folder (done, next, open problems), pushes and reports, then pushes nothing more (stop means stop, step 7); the advisor starts a fresh session on that branch.
- A Mac Mini run failed: read `~/Library/Logs/po-agent/runs.log` (and `launchd.log`) first; a loaded job doesn't mean the run worked.

---

## Stage 6 — Verify on the test site

**6.1 Reset the test site** (after mapping, before M3, after every booking test, and before the demo), with **your own account**, by hand. The agent never cancels anything.

- [ ] On pln_66935, pln_66938 and pln_66940: **cancel** every non-cancelled Compaction Test task with the trial PO numbers (2609017B/048, 2609034B/048, 2610002B/048).
- [ ] **Exactly one** Pending Note per trial PO in the **Agent Pool**: unassigned, **not linked** to a project (its Project column reads `---`), with its PDF. Place fresh copies if earlier ones were Solved (steps below); move any extra copy out of the Agent Pool.
- [ ] Nothing is left assigned to the agent account.

**Placing a fresh trial Note** (friction log, 26 Nov 2026; decisions, 27 Nov 2026, friction rows: accepted in part). **Open: nobody has written down how to make one.** Joey has never placed one himself (27 Nov 2026), the repo and the test-site captures only say "place a fresh copy", and Claude can't look on the test site, since that means logging in. The open questions are below; the answers go here when the MySys admin or whoever places the next one gives them. What is known is what the agent needs:

1. Values from `private/`, never from memory: the PO's Note title and body from `private/fixtures/cases.toml` (`note_title`, `note_body` of that PO's case) and its PDF from `private/pdfs/` (`<internal no>_048[_n].pdf`, the file the body names).
2. **Open:** where a Note is made (the Note Pool has a **New Note** button, screen map row 01; its form is not mapped) or whether a Solved one can be copied; which fields it asks for (Company **B1 Homes**? title, body, Note Type, Source?); how the one PDF is attached.
3. **Open:** how the new Note ends up **Pending**, **Locked** and in the **Agent Pool** with no user and no project. If it needs an Assign: in the Note window choose **Agent Pool** in the pool list (`--Select Pool--`) -> **Assign**, with **Send Email Notification** unticked; never Unassign or Unlink.
4. Check in the Note Pool, filtered Assigned Pool = **Agent Pool**, Locked/Unlocked = **Locked**, Status **Pending**: exactly one row for the PO, Assignee **Agent Pool**, Project `---`, and Subject/Note containing `<internal no>_048[_n].pdf` exactly once (the test title rule, `SPEC.md` -> In the MVP, §2). Open it: one attachment, the right PDF.
5. Then the post-reset decide-only (`tests/seam2/README.md`) shows it as `DECIDE_ONLY`; a skip there means a wrong title, body or attachment.

**6.2 Seam 2 from the laptop:** `uv run pytest tests/seam2 -m testsite` (Claude may run it if you ask). ✓ All cases pass; reset again afterwards. One laptop test-site run at a time; the Mac Mini's live job keeps running (decisions, 20 Nov 2026, one Send Email control).

**6.3 On the Mac Mini:** the trial POs are real, so **the CEO must have confirmed decision 2 first** (`SPEC.md` → Trial conditions; task F.5). Then, as `poagent`, `~/po-agent/scripts/macmini-run.sh decide-only` (M3), then `launchctl kickstart gui/$(id -u)/au.com.prompteng.po-agent` (M4, one PO). ✓ `runs.log` ends with `RUN_SUMMARY` and `"exit_code": 0`.

---

## Stage 7 — MVP demo (M6)

1. **Go/no-go:** in Claude Code, `/agent-skills:ship` — `Prepare the go/no-go for the MVP demo on the test site: checklist against SPEC.md S1–S8, the rollback (launchctl bootout; enabled = false), and what to watch in the first run.` You decide.
2. **Rehearse stopping:** set `enabled = false` in `config/test.toml` (PR, merge), start a run with `launchctl kickstart` and check it exits before login; set it back to `true`. Check `launchctl bootout` stops the job, then bootstrap it again.
3. **Reset** the test site (6.1).
4. **Load the launchd job** (`docs/macmini-setup.md` section 8) and let the next hourly run happen. Don't touch anything until it has finished.
5. Check every pln and Note against `SPEC.md` S4. Then place **a fresh copy of the 2609034B Note** in the Agent Pool and let the next run happen: it must skip it as `DUPLICATE_TASK`, return it to the Agent Pool and change nothing else (S5). Check the controls work (S6).
6. **Repeat (S8):** reset with `docs/demo-runbook.md` and run it again, 3 times in a row, without changing code or config.
7. Write a one-page note for the CEO: what ran, where (the office Mac Mini), the trial conditions, cost per PO (from the `NOTE` and `RUN_SUMMARY` lines in `runs.log`, S7), the real-PO seam result (S3), open concerns.

**Every later demo:** `docs/demo-runbook.md`.

---

## Stage 8 — After the MVP

Not part of the MVP. In short: `/agent-skills:code-simplify` once; Matt Pocock's `improve-codebase-architecture` before v1 and before automation #2 (install it then; v5.12 of this file has the steps); v1 hardening with `/agent-skills:spec` per change; production on the Mac Mini after the CEO's go-live sign-off, with `/agent-skills:ship` and `engineering:deploy-checklist`.

---

## Appendix A — M1 build notes (Claude follows these in M1)

**Check command:** `uv run scripts/check.py` runs, in order, and stops non-zero on the first failure; on success it prints `check: all passed`:

1. `ruff format --check --no-cache .`
2. `ruff check --no-cache .` (both `--no-cache` since 24 Nov 2026)
3. `mypy` (added 20 Nov 2026; config in pyproject `[tool.mypy]`)
4. `python scripts/guard_check.py` (no browser action calls outside `act()` in `src/po_agent/mysys/guard.py`; the full banned list is in `tasks/plan.md` task 1.4)
5. Repo-data check: nothing tracked in a folder named `private/`, `logs/`, `state/`, `.state/`, `traces/`, `secrets/`, `.env/` or `.playwright-cli/`, at any depth; no `.env` or `.env.*` file and no `config/live*.toml`, at any depth, except the one committed `config/live.toml` at the repo root, which holds no secrets (decisions, 10 Nov 2026, live profile; `scripts/check.py` `COMMITTED_LIVE_CONFIG`); no `.pdf` outside `tests/seam1/fixtures/pdfs/`; no image (`*.png`, `*.jpg`, `*.jpeg`, `*.webp`, `*.gif`); no trace or capture file (`*trace*.zip`, `*.har`, `*.webm`); folder names and extensions in any case
6. `pytest tests -m "not live_claude and not testsite and not real_data"`

**Secrets:** `src/po_agent/core/secrets.py` reads `PO_AGENT_<NAME>` from the environment, else keyring service `po-agent`. Names: `mysys_test_username`, `mysys_test_password` (no Anthropic key since 2 Nov 2026). Never `ANTHROPIC_API_KEY`.

**CI:** `.github/workflows/check.yml`, no secrets:

The real file is `.github/workflows/check.yml` (task 1.3): checkout, setup-uv, `uv sync --locked`, `uv run playwright install --with-deps chromium`, `uv run scripts/check.py`, then `gitleaks/gitleaks-action` **v3** (v2 ran on Node 20, which GitHub removed) with `.gitleaks.toml`. Actions are pinned by commit SHA; no secrets but the automatic `GITHUB_TOKEN`; the owner is a user account, so no `GITLEAKS_LICENSE`.

**`.claude/settings.json`** already exists from M0 with the Playwright CLI rules. Write the hook scripts first, then **extend** this file last (keep its existing allow and deny rules; once the hooks are in, they stop Claude editing `.claude/**`). Merged shape:

```json
{
  "permissions": {
    "allow": [
      "Bash(uv run scripts/check.py)", "Bash(uv run pytest *)", "Bash(uv run ruff *)", "Bash(uv sync --locked)",
      "Bash(uv run po-agent *)",
      "Bash(git status)", "Bash(git diff *)", "Bash(git log *)", "Bash(git add *)", "Bash(git commit *)"
    ],
    "deny": [
      "Read(./.env*)", "Read(./secrets/**)", "Read(./config/live*.toml)", "Read(./state/**)"
    ]
  },
  "hooks": {
    "PreToolUse": [
      { "matcher": "Edit|Write|MultiEdit",
        "hooks": [{ "type": "command", "command": "uv run --project \"$CLAUDE_PROJECT_DIR\" python \"$CLAUDE_PROJECT_DIR/.claude/hooks/protect_paths.py\"", "onFailure": "block" }] },
      { "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "uv run --project \"$CLAUDE_PROJECT_DIR\" python \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard_bash.py\"", "onFailure": "block" }] },
      { "matcher": "mcp__.*([Cc]hrome|[Bb]rowser|[Pp]review).*__.*|WebFetch",
        "hooks": [{ "type": "command", "command": "uv run --project \"$CLAUDE_PROJECT_DIR\" python \"$CLAUDE_PROJECT_DIR/.claude/hooks/guard_browser.py\"", "onFailure": "block" }] }
    ],
    "PostToolUse": [
      { "matcher": "Edit|Write|MultiEdit",
        "hooks": [{ "type": "command", "command": "uv run --project \"$CLAUDE_PROJECT_DIR\" python \"$CLAUDE_PROJECT_DIR/.claude/hooks/format_python.py\"", "onFailure": "block" }] }
    ]
  }
}
```

Keep the Playwright CLI `allow` and `deny` entries that are already in the file alongside the ones above. `"onFailure": "block"` (Claude Code v2.1.295 or later) makes a hook that can't start, times out or exits with anything but 0 or 2 block the action, as exit 2 does, instead of letting it through (https://code.claude.com/docs/en/hooks, "Block the action when a hook fails").

| Hook | Does |
|---|---|
| `protect_paths.py` | **Blocks** edits to `.claude/**` except `.claude/skills/**` (decisions, 2 Nov 2026), `config/live*.toml`, `.env*`, `secrets/**`, `state/**` and paths outside the repo, except three folders: `~/.claude/plans/` (plan mode), this project's memory folder `~/.claude/projects/<project path, non-alphanumerics as "-">/memory/` and `<temp>/claude/` (the scratchpad), plus the desktop app's side-session notes folder `~/AppData/Local/Claude-Data/<one folder>/side-session-notes/` (decisions, 24 Nov 2026). Paths are resolved first (absolute, `..` collapsed, symlinks followed) and matched by whole folders, so `plans-evil/` doesn't match and `~/.claude/settings.json`, `settings.local.json` and `hooks/` stay blocked. **Asks** before edits to `.github/workflows/**`, `docs/macmini-setup.md`, `scripts/macmini-run.sh`, and existing files in `tests/seam1/fixtures/**` or expected results. |
| `guard_bash.py` | **Blocks** commands mentioning the live site (regex `(?<!test-)prompt\.mysys\.com\.au`); any `playwright-cli` command except `open` (test URL only, no `--persistent`/`--profile`), `snapshot`, `screenshot`, `find`, `generate-locator`, `tab-list`, `list`, `close`; `printenv`, a bare `env`, `/proc/*/environ`, or any text containing `PO_AGENT_`; `git push --force`; any push to `main`; any text naming `pr merge` except `gh pr merge <n> --merge --match-head-commit <sha>` as the whole command; any `gh alias`; `rm -rf`; `git add`/`commit` of `private/`, `state/`, `logs/`, `.env*`; text matching a real Anthropic key (regex `sk-ant-[A-Za-z0-9_-]{20,}`); also `export -p`, `declare -x`, a bare `set`, `os.environ`, PowerShell `env:`, and a bare `git push` (or of `HEAD`) while the current branch is `main`, read in the folder the push runs in: a `cd`/`pushd` the shell surely ran (PowerShell's `Set-Location` too) and `git -C` are followed, and a folder change it can't follow (subshell, pipe, `||`, a wrapper, an `if`/loop/`case`/function body, `popd`, `cd -`, `--git-dir`, `GIT_DIR=`, `env --chdir`, `eval`) blocks such a push. Shell keywords and braces before a command (`then`, `do`, `!`, `{`) aren't the program, a `#` inside a word isn't a comment, and only a real `<<NAME` starts a skipped heredoc (decisions, 3 Dec 2026, guard_bash parser). The live host appears only in this regex and its test (decision D4). Hooks match text, so they're a backstop; the guard, the repo-data check and gitleaks are the main controls. |
| `guard_merged_push.py` | On Bash, after `guard_bash.py`'s parser: for each `git push`, the branch pushed (a refspec's destination, else the current branch, a leading `cd` or `git -C` followed); **blocks** it if `gh pr list --head <branch> --state merged` counts any merged PR (decisions, 3 Dec 2026, merged-branch push hook), and when the answer is unknown (no git or gh, no network, detached HEAD). |
| `guard_browser.py` | On the browser tools and WebFetch (matcher: any MCP server named like chrome, browser or preview, and WebFetch; decisions, 24 Nov 2026). **Blocks** every tool of such a server except the built-in pane (`Claude_Browser`), so Claude in Chrome under any spelling; in the pane, any tool not on its list (so `javascript_tool`, `form_input`, `read_network_requests` and tools added later), a `navigate` or `preview_start` URL that isn't `http://`, `https://`, "back" or "forward" (no `javascript:`, `data:`, `file:`, and no relative or scheme-less one), and a nested `browser_batch` or a batch item that breaks a rule; and any MySys address, live or test, in a browser tool or WebFetch input, also percent-encoded or spelled with fullwidth or ideographic characters. One exception: `navigate` and `preview_start` may open live's start page, exactly `config/live.toml`'s `base_url`, and in a `browser_batch` only reading may follow it (decisions, 2 Dec 2026, live read-only look). Clicks and typing in the pane pass, for the live read-only look; the read-only MySys account is the control there. Settings also deny Claude in Chrome and those three pane tools. |
| `format_python.py` | For `.py` files: `ruff format` then `ruff check --fix` on that file; reports leftover lint errors. |
| `stop_quick_check.py` | **Stop** hook. When uncommitted `.py` files map to tests (the `/quick-check` rules), runs `uv run scripts/check.py --quick <tests>` and exits 2 with the output tail on failure, so Claude keeps working or explains a deliberate red test. Passes at once on `stop_hook_active`, a clean tree, docs-only changes or no mapped test. The one slow hook: up to 840 s inside a 900 s timeout. |
| pre-commit + gitleaks | Secret scan on every commit, including Joey's own; also blocks any staged path under `private/` and any `.pdf` outside `tests/seam1/fixtures/pdfs/` (the same repo-data rule as `scripts/check.py --repo-data-only`, so CI catches it too); and real client data in the staged lines: a postcode that isn't one of the tests' fakes (6000, 6998, 6999), or a number, lot number or address word from the main checkout's `private/` that isn't public already (`scripts/real_data.py --staged`, about 2 s; `/verify-pr` runs it on every commit of the branch through `scripts/verify_pr.py`; decisions, 2 Dec 2026). `.gitleaks.toml` allowlists only `tests/test_hooks.py` for the hook test's fake `sk-ant-` string (decision D4). If the GitHub owner is an organisation, `gitleaks-action` needs a `GITLEAKS_LICENSE` secret: check in task 1.3, or run the gitleaks binary instead. |

Rules for all hooks: read the tool call as JSON on stdin; exit 2 to block, with stderr saying what was blocked, why, and that Joey does it by hand; to ask, print `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "..."}}` and exit 0; keep them fast (`stop_quick_check.py` is the one exception: it runs only at a turn's end).

---

## Appendix B — Troubleshooting

| Problem | Fix |
|---|---|
| `Unknown command: /build` (or `/test`, `/spec`, `/ship`, `/code-simplify`) | Type the full name: `/agent-skills:build` and so on. If the full name is unknown too: `/reload-plugins`, or `/exit` and start `claude` again; check `claude plugin list`. |
| `/plan` or `/review` does something else | Those are Claude Code's built-ins. Use `/agent-skills:plan` (plan mode off) and `/agent-skills:review`. |
| "Plugins changed" in Claude Code | Usually the plugin catalog refreshing. Nothing to do mid-task; the next `claude` start picks it up. |
| Claude Code itself misbehaves (won't start or update, a plugin or `.claude/settings.json` doesn't load) | In PowerShell, outside Claude Code: `claude doctor`. |
| `git push` asks for a password, fails with 403, or uses the wrong GitHub account | Run `gh auth status` (must be **PromptEngineeringAI01**), then `gh auth setup-git`, then push again. |
| Push refused with `GH007` (private email) | Use the noreply address from GitHub → Settings → Emails: `git config --global user.email "<id>+PromptEngineeringAI01@users.noreply.github.com"`, then `git commit --amend --reset-author --no-edit` and push again. |
| A PR says it conflicts with `main` | In the task's session: `Merge origin/main into this branch, resolve the conflicts, re-run uv run scripts/check.py and push.` |
| `uv` / `gh` / `playwright-cli` "not recognized" | Close and reopen the terminal. For `gh`, check `C:\Users\JoeyWu\tools\gh\bin` is in your user PATH. |
| Claude asks to run `playwright-cli click` (or similar) | Say no. Claude only observes; you do the clicking. |
| A trial PO is skipped as `DUPLICATE_TASK` | A task from mapping or an earlier run is still on its pln. Reset the test site (6.1). |
| A hook blocks something you really want | Do it yourself by hand; that's the point of the hook. |
| Claude says "done" without showing check output | *"Run uv run scripts/check.py and paste the output."* If it repeats, log it in `tasks/friction-log.md`. |
| A Mac Mini run waits forever | A Keychain "allow access" dialog after a Python change: log in as `poagent` at the Mac, run the spike, click **Always Allow** (`docs/macmini-setup.md` section 7). |
| No runs after a power cut or restart | The Mac is waiting at the FileVault screen: log in as `poagent` and lock the screen (`docs/macmini-setup.md` section 10). |
| The Mac Mini can't log in to MySys | Check the spike output and try a login by hand in Safari on the Mac Mini; if MySys blocks the office address, record it in `docs/decisions.md` and tell the CEO. |

## Appendix C - Second-model reviewer (high risk PRs)

Task sessions build on Opus; the second review runs on **Opus in a fresh sub-agent**, so it doesn't share the builder's context or assumptions. It needs no other account, and the code stays with Anthropic. Fable 5.1, a different model, would share fewer blind spots, but on Joey's plan it needs usage credits (2 Nov 2026), so it is used only if Joey buys them. A model from another lab would catch more; add one later if Joey gets a second plan.

**Run it:** the advisor starts the `pr-reviewer` sub-agent (`.claude/agents/pr-reviewer.md`: model `opus`, tools Read, Grep and Glob, plus Bash, which its prompt limits to `git diff`, `git log`, `git show` and `git grep` with `guard_bash` as the backstop; it has no Edit or Write tool, and its prompt forbids commits, pushes and reading outside the worktree), with the task's worktree path, its branch and the task number. Its definition holds the prompt below, plus one check: a write that trusts the agent's own report instead of reading MySys back. It also runs a Spec pass first (missing / not asked for / wrong, each quoting the `SPEC.md` or plan line), and a finding counts only with a command and its output, or is marked unverified; for that evidence it may also run `git show` and `git grep` (read-only; decisions, 20 Nov 2026, process). The definition wins over the prompt below. It returns the findings to the advisor, which sends them to the task session for triage.

**Data rule:** the reviewer reads **only the task worktree** (worktrees hold tracked files only, so no `private/`, `logs/` or `state/`). Never point it at the main checkout, `private/`, captures or logs, and never paste real data into its prompt.

**Prompt:**

```text
You are reviewing a pull request in the git worktree at <path>, branch <branch>. Read only files inside that folder; change nothing. Run `git diff origin/main...<branch>` (no `-C`: any worktree of the repo sees the branch) and read CLAUDE.md (Must never), SPEC.md and the task in tasks/plan.md.
Find real defects only: wrong behaviour, a wrong value written to MySys, a broken Must-never rule, missing error handling at the MySys or PDF edge, tests that mock our own code or don't test the acceptance criteria. Ignore style.
For each finding give: file:line, one sentence, harm 1-5, likelihood 1-5, and the concrete input that triggers it. If you find nothing serious, say so; don't invent findings. At most 8 findings, worst first.
```

The session that wrote the code then triages each finding "must-fix or overthinking" (Production build loop step 6) and pastes the reviewer's list and the triage into the PR.

**A slice review** (high but dormant, decisions, 2 Dec 2026): at the task that wires a dormant slice in, the advisor gives `pr-reviewer` the slice's base commit too, and it reviews `git diff <base>..<branch>` over the slice's paths, not only the last PR (`.claude/agents/pr-reviewer.md` takes the base).

Medium-risk PRs don't use this reviewer: the builder starts its own read-only sub-agent with the `code-review-and-quality` skill (Production build loop step 6, decisions, 24 Nov 2026).

## Sources

- Addy Osmani's agent-skills: [greenfield tutorial](https://skills.addy.ie/tutorials/new-app/), [skills catalogue](https://skills.addy.ie/skills/), [repo](https://github.com/addyosmani/agent-skills) (read 14 Oct 2026)
- [uv installation](https://docs.astral.sh/uv/getting-started/installation/)
- v5.20 review and testing rules, drawn from: David Ondrej, [My Agentic Engineering Workflow (after 15,700 sessions)](https://www.youtube.com/watch?v=F8rc-ULd4_4) (second-model review, harm x likelihood, must-fix triage, test budget); Kun Chen, [High Throughput Agentic Engineering](https://www.youtube.com/watch?v=MSbacZ99E14) (one orchestrator chat, review gate by risk, PR risk and testing evidence); Brendan O'Leary, [Agentic Engineering: Working With AI, Not Just Using It](https://www.youtube.com/watch?v=BEKc4P87XKo) (research, plan, implement; context hygiene); Jason Ku, [A Meta Engineer's Agentic Engineering Workflow](https://www.youtube.com/watch?v=Ukju3maxbEQ) (grill before code, re-entry reports, cheap fresh-context review driver, instruction drift). Watched 2 Nov 2026.
- v5.21 software-factory practices, drawn from three Lauren Tan recordings ("All Code Is Slop (Except Mine)", a workshop, and YC Lightcone "The Rise Of AI Coworkers"); transcripts read 20 Nov 2026; links and notes in `docs/factory-handbook.md`.
