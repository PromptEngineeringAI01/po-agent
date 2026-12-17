# Implementation Plan: PO Agent MVP (slices M0b, M1–M6)

**Status:** **Approved by Joey, 16 Oct 2026** (Open questions 2–8 answered as recommended); frozen when the freeze commit merges · written by `/agent-skills:plan`; revised the same day after a doubt-driven review (decisions D1–D5 below), then given a small fix pass after a second review (D6, D7, and the guard, dependency and safety fixes)
**Planned from:** `SPEC.md` **v1.10**, `docs/screen-map.md` v1.1, `docs/specs/spec.md` v1.6, `docs/decisions.md` (16 Oct 2026), `docs/workflow.md` v5.9, `docs/macmini-setup.md` v1.1, `CLAUDE.md`.
**Git state:** those versions are on `main` (PRs #1–#5 merged; `origin/main` at `73d468d`, the same commit as `plan-mvp`). The local `main` is stale at `58cde2b`: fast-forward it (`git switch main && git merge --ff-only origin/main`) before branching. A stale local branch `m1-walking-skeleton` already exists at `58cde2b`; Joey deletes it or resets it to `origin/main` before M1 starts, or Stage 5's `git switch -c m1-walking-skeleton` fails.
**Production (29 Oct 2026, decisions):** the MVP demo was shown on 28 Oct 2026. The tasks below are now built in the order of [Phase P: Production](#phase-p-production), which also has the go-live gates. Task numbers and acceptance criteria are unchanged.
**Freeze point:** when Joey approves this file (`docs/workflow.md` Stage 4.4). After that, a behaviour change needs a dated `docs/decisions.md` entry plus `SPEC.md` and this file, in the same commit.
**Task format for new tasks (30 Nov 2026, from the software-factory Template's `templates/plan.md`; decisions, 30 Nov 2026, Template backport):** each new task has **Description**; **Needs** (tasks or decisions it depends on, or "none") and **Blocks**; **Acceptance** (checkable outcomes citing the `SPEC.md` line, and each Must-never point it comes near with the test that pins it); **Verify** (the check plus the task's own evidence); **Files** (what `/verify-pr`'s scope check compares against), **Scope** (S / M / L) and **Risk** (low / medium / high with the reason, at least what `scripts/risk.py` would compute for those Files); **Ask first** (a choice that is Joey's, or "none"). The heading keeps the kind (`· step`, `· by hand`, `· refactor`). A phase ends with a Checkpoint. Existing tasks keep their format.
**Summit (24 Nov 2026):** client 2 is planned in [Phase S: Summit Home](#phase-s-summit-home-client-2) (build tasks 9.1-9.14, Joey's live steps S.0-S.5), from `SPEC.md` v1.59 -> Client 2: Summit Home and the 23 Nov 2026 decisions.

## Overview

Build the MVP PO Agent so that it books the 3 trial POs (2609017B → pln_66935, 2609034B → pln_66938, 2610002B → pln_66940) on the MySys test site, unattended, from a launchd job on the office Mac Mini. Every check runs before any write. Every write goes through the action guard and is read back. Anything uncertain goes back to the Agent Pool. The slices run in order: M0b (screens still to map, by hand) → M1 walking skeleton and Mac Mini spike → M2 decision seam (offline) → M3 decide-only → M4 first booking → M5 safety → M6 demo. M0b is done by hand alongside M1–M2. M0b.1 must be written up before 1.8 (the spike needs its panel anchors and reload behaviour, rows 26–27), and M0b.2 before M4.

**Supervised demo (27 Oct 2026, decisions):** `po-agent demo` books the one trial PO 2609017B by hand-supervised steps for the CEO demo on 28 Oct. It sits beside the plan: it doesn't replace 3.x or 4.x, and `run` still refuses until 4.5. **Shown on 28 Oct 2026** from the laptop and the Mac Mini (PRs #21-#30). Its screens in `src/po_agent/mysys/booking.py` (take the Note, download, Projects search on Enter, Create New Task, Hold, Link to Project through Choose Project, Solved, each read back) are the **proven booking steps** that M4 turns into the real booker.

## Architecture decisions (from the spec; restated so each task can lean on them)

- **ADR-001 hybrid.** The script does every click. Claude (the reader) has no tools and only returns the reading schema. The decision engine (`b1/decision.py`) has no browser code: it is seam 1.
- **One guard, in two halves (D3).** `src/po_agent/mysys/guard.py` is the only module that may call click, fill, check, select, upload, evaluate or dispatch_event. `guard.vet(action, scope, target, value=None)` finds the element and returns allow (with the one element it resolved) or refuse; it contains **no** page-action call. `value` is the text to type or the option label to choose (D5 checks the label). `guard.act(action, scope, target, value=None)` calls `vet()` first and acts only on allow, on the **same element** `vet()` resolved, never a fresh lookup. (It's `vet`, not `check`, because the build check below bans the name `check`, Playwright's tick action.) `scripts/guard_check.py` (an AST scan, in the check command) fails the build if any action call appears outside `act()`. A guard refusal aborts the run.
- **Scoped locators.** Each floating window is found by its heading. Screens that aren't floating windows (the login page, the Note Pool panel, the Projects panel) are found by the anchor mapped in M0b.1 (row 26). Inside a scope, elements are found by role and name, or by visible label where the screen map marks them weak. Unlabelled controls use the row-26 anchor (e.g. "the select that contains the option `--Select Pool--`"). Generated ids and `nth` are never used. Zero or more than one match is a refusal.
- **No state between runs.** MySys is the state. `logs/` (detailed JSON lines) is written only when the CLI gets `--detailed-log`. The Mac Mini wrapper never passes it, so the Mac Mini writes no `logs/` and keeps only the short stdout in `runs.log`.
- **The PO PDF on disk (D2).** Chromium writes every download to disk, so "in memory only" isn't possible with `expect_download`. The browser is launched with `downloads_path` set to a run-scoped directory under the system temp dir (`po-agent-dl-<run_id>`); in Playwright this is a **launch** option, not a context option, and without it downloads land in Playwright's own `playwright-artifacts-*` temp dir, which the cleanup below would miss. The driver reads the file into memory and deletes it straight after the download. The directory is removed in a `finally` block, and every run removes leftover `po-agent-dl-*` directories before login. W1 uploads from the in-memory bytes (`set_input_files` with a file payload), never from a path. The Mac Mini's disk is FileVault-encrypted.
- **Host-agnostic `src/`.** Nothing in `src/` is tied to macOS. Everything Mac-specific lives in `scripts/macmini-run.sh` and the plist.
- **Typed errors → exit codes** in `cli.py`: 0 finished · 1 stopped (unexpected screen, failed write, partial write, guard refusal) · 2 config, secrets or login · 3 accuracy breach. The errors live in a new `core/errors.py` (not listed in SPEC → Project Structure; see Doc drift).
- **`UNEXPECTED_SCREEN` stops the run.** The decision engine may return `Skip(UNEXPECTED_SCREEN)` (e.g. the project window's Client Internal No. doesn't match), and the driver may raise `UnexpectedScreen`. The run loop treats both the same way: return the Note to the pool through the normal path, then stop the run (exit 1), as SPEC → In the MVP §8 requires. That holds only before the Submit click: from the click on, every error is a partial write and the Note is never returned (4.2, 4.5).
- **The booker accepts only a `Proceed` decision object** made by the decision engine. This is type-checked, and a test asserts that no module other than `b1/decision.py` constructs `Proceed`, so no code path reaches Create New Task without passing every §2 check. `Proceed` is frozen and names what it's for (`note_id`, internal number, pln), so the booker can refuse to apply it to any other Note or project (4.1). Offline tests get their `Proceed` from `decide()` on fixtures, never by building one.
- **Run controls come before the first write (D1).** The kill switch, Perth window, run cap, assignee check and the stale-Note stop (D6) are built in M3 (3.5, 3.6), before any booking code. Every W step starts with `controls.before_write(note_id, step)`: it re-reads `enabled` every time, and runs the assignee check only before W1 and W4 (D7), so W1 → W2 → W3 never leave the project window. Together with the `Proceed` type, this is what Must never #7 needs.
- **Order before a Note-window write:** `before_write` → untick Send Email Notification → read it back unticked → the one committing click. The assignee check can leave and reopen the Note window, and the box is ticked again every time the window opens (screen map row 02), so unticking before `before_write` isn't enough.

## Decisions from the doubt review (16 Oct 2026, Joey)

Each needs a dated `docs/decisions.md` entry and the SPEC change, in the freeze commit.

| # | Decision | Changes |
|---|---|---|
| D1 | Build the kill switch, Perth window, run cap and assignee check **before** booking. After the S1 spike, unload the Mac Mini job (`launchctl bootout`); it is loaded again only for 4.6 and from M6. Until 4.5, plain `run` refuses (exit 2). | Old 5.1 and 5.2 become 3.5 and 3.6; M5 keeps alerts and the safety cases; SPEC → Expected slices (M3/M5 rows); `docs/macmini-setup.md` §8 |
| D2 | The trial PDF may sit on the Mac Mini's disk only for the moment of the download, as in "The PO PDF on disk" above. CEO decision 2 was asked on "in memory only", so Joey tells the CEO about this change before the CEO confirms it (3.4). | SPEC → Trial conditions and Real client data ("never on the Mac Mini's disk" becomes "deleted straight after download; leftovers removed at the next run start"); CLAUDE.md Must never #6 ("in memory", Joey edits by hand; wording in Doc drift) |
| D3 | Real-page refusal tests (Discard, a Hold-dialog checkbox) call only `guard.vet()`, which has no action code, so nothing can be pressed. `act()` refusing is tested on local HTML. Recorded as not "targeting" under Must never #2. | SPEC → Testing Strategy (seam 2); `docs/specs/spec.md` §5 (vet/act) |
| D4 | The live host may appear only in `guard_bash.py`'s deny regex and its test; `ANTHROPIC_API_KEY` only in the secrets test that proves it's ignored; a fake `sk-ant-` string only in the hook test, allowlisted for gitleaks by path. | CLAUDE.md Must never #3 and Conventions (Joey edits by hand; wording in Doc drift) |
| D5 | For a `<select>`, the denylist checks the select's accessible name plus the label of the option being chosen, never every option's text. | `docs/specs/spec.md` §5; SPEC → Guard additions |
| D6 | **Stale-Note stop.** At the start of every `run` and `run --decide-only`, after login and before taking any Note, the agent looks for a Pending Note still assigned to `agent_user_name`. One is only left there by an earlier run's partial write or failed return. If there is one: `ALERT UNEXPECTED_SCREEN` (fixed detail "a Note is still assigned to the agent from an earlier run", with its `note_id`), take no Note, exit 1. This **reverses** SPEC's "Note left assigned to the agent (so later runs ignore it)": later runs now stop until Joey clears it, so one systematic bug can't leave a half-booked Note every hour. MySys is the state, so nothing is kept between runs. | SPEC → partial-write row ("so later runs ignore it" becomes "later runs stop until Joey clears it") and §8 run controls; `docs/specs/spec.md` §8; `docs/workflow.md` 6.1 (the reset clears Notes left with the agent) |
| D7 | **Assignee check before W1 and W4 only** (Open question 10, option A; Joey, 16 Oct 2026). Before W1 it runs just before Create New Task opens; before W4 once the booker is back on the Note window, and that covers W5 seconds later. W1 → W2 → W3 stay in the project window, so the filled form never makes the round trip through the Note Pool. `before_write` still re-reads `enabled` before every step. Cost: a person taking the Note during W1–W3 is caught at W4 as `PARTIAL_WRITE`. | SPEC → §8 run controls and MySys screen rules ("before each of W1–W5" becomes "before W1 and W4", for the MVP); `docs/specs/spec.md` §8 ("before each write" gets an MVP note) |

## Cross-cutting rules (apply to every task)

- **TDD (CLAUDE.md):** write the failing test, run it and show it fails for the expected reason. From 5 Nov 2026 no task stops for Joey's review of the tests: commit the test and carry on, and ask Joey only for a behaviour choice that is his (decisions, 5 Nov 2026, lighter process; before that, 1.2, 1.4, 2.2–2.5, M3 and M4 stopped). The test goes in its own `test:` commit, then the code. CLAUDE.md wins over `/agent-skills:build auto`: in M2, auto stops at the failing tests of 2.2–2.5 (Open question 9).
- **Done means:** `uv run scripts/check.py` ends with `check: all passed`, and its output is shown. If a task touches the readers or address rules: ask Joey first, then show seam 1's `false PROCEED: 0` (in the check) and, on the laptop, the real-PO seam's (`-m real_data`, from 2.6). No live-Claude seam: the Claude reader was dropped (decisions, 2 Nov 2026). If a task touches `mysys/` or the booker: the offline tests and CI, then the first live hourly run after Joey moves the `production` tag, checked against its run output; seam 2 on the test site is no longer a required step (decisions, 3 Dec 2026).
- **References.** "workflow 6.1" means `docs/workflow.md` section 6.1 (the test-site reset). A bare number such as 4.3 is a task in this plan.
- **No real data in output.** Test-site and real-PO tests must never print an address, client name, PDF text or Note body: not in assertion messages, not in reports, not in run output. Assert on booleans, counts, enum values and the trial identifiers only, because pytest's assertion rewriting prints compared values. Test-site captures count as real data.
- **New dependencies** need Joey's OK (list in Open question 2). **Ask-first files:** `.github/workflows/`, `config/test.toml`, `docs/macmini-setup.md`, `scripts/macmini-run.sh`, the plist. They appear in this plan, but each task still says what changes in them.
- **Seam-2 tests check their precondition and clean up what they can.** A fixture verifies the reset state (e.g. exactly one Pending, unlinked Note per trial PO in the Agent Pool; no non-Cancelled Compaction Test task on the trial plns where the test needs none). If the state is wrong, it fails early with a clear message instead of booking on top of old state. Its first version (1.8) checks only the Note Pool; the first booking test (M4) adds the project part. Every test's teardown returns a Note it left with the agent to the pool through the normal path, in a fresh browser context. Tasks a test created can only be cancelled by Joey, so W-step tests run one at a time with a reset between them.
- **Finding a Note again.** Whenever the agent needs a Note it has already assigned to itself (after closing a browser context, after leaving its window, for the assignee check, for W5's read-back), it uses the Note Pool with Assigned Pool = All Pools and Search/filter = the Note ID, and requires the row's ID cell to **equal** the Note ID (the search is a substring filter: 123 also matches 1234). Under Assigned Pool = Agent Pool the Note is hidden (screen map row 04).
- **One agent at a time.** The laptop and the Mac Mini log in as the same agent account, so the assignee check can't tell their runs apart, and two runs could each pass every check and both Submit. So there are **no laptop test-site runs** (seam-2 tests, `run`, `run --decide-only`, `spike`) while the Mac Mini job runs on the test site, and no manual Mac Mini test-site run while a laptop run is going. This applied at 4.6. Since go-live the job runs on live with another site, account and secrets, so laptop test-site runs no longer unload it; they still go one at a time (the cross-worktree seam-2 lock) (Joey, 20 Nov 2026; decisions, 20 Nov 2026, one Send Email control).
- **Test-site queue** (6 Nov 2026): test-site runs from several tasks share one reset where their order allows (`docs/workflow.md`, Production build loop step 10); the advisor keeps the queue and asks Joey for one reset per batch.
- File counts below don't include `uv.lock` or empty `__init__.py` files.

## Dependency graph

```
M0b.1 (rows 25–28, 15b) + its write-up ─────────────────┐   blocks 1.8 and M3 (done, 25 Oct 2026)
M0b.2 (rows 19, 20, 23, 24) + its write-up ───────────┐ │   blocks M4 (row 23: 3.6)
                                                      │ │
M1: 1.1 uv+check ─► 1.2 hooks ─► 1.3 pre-commit+CI ─► 1.5 config/secrets/errors ─► 1.4 guard+guard_check
        ─► 1.6 output+CLI ─► 1.7 eligibility ─► 1.8 spike (needs M0b.1) ─► 1.9 wrapper+plist ─► 1.10 Mac Mini spike (S1), then bootout
                                                                                   │
M2: 2.1 models+fake fixtures ─► 2.2 reader+steps 2a–4 ─► 2.3 project match+duplicate ─► 2.4 address+agreement ─► 2.5 second code reader+MySys-fed address ─► 2.6 real-PO seam (S3)
                                                                                   │
M3 (needs M2, M0b.1): 3.1 take/return Note ─► 3.2 attachments+reads ─► 3.3 decide-only run ─► 3.4 laptop + Mac Mini (CEO decision 2)
                      ─► 3.5 kill switch/window/cap ─► 3.6 assignee check            (D1: controls before any write)
                                                                                   │
M4 (needs M3, M0b.2): 4.1 W1 ─► 4.2 W2 ─► 4.3 W3 ─► 4.4 W4+W5 ─► 4.5 run mode ─► 4.6 first bookings on the Mac Mini
                                                                                   │
M5: 5.1 alerts+exit codes ─► 5.2 seam-2 safety cases
                                                                                   │
M6: 6.1 go/no-go ─► 6.2 demo 1 ─► 6.3 demos 2–3 (S8) ─► 6.4 CEO note
```

1.5 now comes before 1.4 because the guard raises `GuardRefusal` from `core/errors.py`. 3.5 and 3.6 don't need 3.4 (a by-hand run), only 3.3.

Serial, one task per session, no parallel agents (`docs/workflow.md` → Decisions). The only overlap is that M0b is done by hand during M1–M2: M0b.1 early enough to be written up and merged before 1.8, M0b.2 any time before M4.

## Pace (from `docs/workflow.md` → Build pace)

| Slice | Pace |
|---|---|
| M0b | **by hand**: Joey clicks, Claude observes, no code |
| M1 | **step**: `/agent-skills:build`, one task at a time, plan mode first; follow Appendix A; source-driven-development for library calls |
| M2 | **auto**: `/agent-skills:build auto` once M1 is merged. It pauses at each failing test (TDD) and at the ask-first points: address rules (2.4), Claude prompt and model ID (2.5), prices (2.6) |
| M3 | **step** |
| M4 | **step**, plan mode first; `doubt-driven-development` on the booker design (fresh session) before 4.1 |
| M5 | **step** |
| M6 | **by hand**, with `/agent-skills:ship` |

Tasks inside a code slice that Joey does himself (1.10, 3.4, 4.6) are marked **by hand**. M3 (3.5, 3.6) and M5 are step pace.

---

## Phase M0b: screens still to map (by hand; Stage 3E)

### M0b.1: Note attachments, assignee read and moving between screens (rows 21–23, 25–28), then write-up · by hand

**Done, 25 Oct 2026, with a smaller scope (decisions, 25 Oct 2026):** rows 15b and 25–28 mapped and written into `docs/screen-map.md` v1.2 and `SPEC.md` v1.16. Rows 21–22 were dropped (no Notes were made; SPEC's attachment rule stands without them). Row 23 (a)–(c), whether an open Note window refreshes its Assignee, moved to M0b.2, before 3.6; its Note Pool search by Note ID is covered by row 27. Answers: `fill` alone doesn't run the Note Pool search (the agent fills, then clicks Refresh); whether it runs the Projects search is checked first in 3.2; one Assign returns a Note.

**Description:** Joey clicks and Claude snapshots, as in Stage 3A. Nothing here writes to a task.
- Row 21: a Note with no attachment. Row 22: a Note with two PDFs.
- Row 23: whether an open Note window refreshes its Assignee after someone else reassigns the Note, and the Note Pool search by Note ID (Assigned Pool = All Pools) with a project window open.
- Row 25: one Note's whole path: Note window → Projects sub-tab → project window → back to the same Note window. Which windows stay open and visible after a sub-tab change, and how to get back to the Note window (taskbar entry, or reopen it from the Note Pool by its ID).
- Row 26: an anchor for every control with no name or label, so the agent never needs `nth`: the Note window's user and pool lists, the login page, the Note Pool panel, the Projects panel (the container or heading each sits in).
- Row 27: the Note Pool after a filter change (does the list reload by itself or need Refresh; what shows when it's done), and after a page reload and after a fresh login (do the filters and the Search/filter text persist).
- Row 28: opening a project that's already open in a window: one window or two.
- Also, for rows 23 and 06: whether setting the Note Pool's Search/filter and the Projects Search with `fill` alone (no key press) runs the search. The guard bans `type` and `press`, so if a key is needed, the write-up says so and Joey decides.
- Also, for row 15: returning a Note to the pool from a freshly opened Note window (where the user list pre-selects the agent). Is it one Assign with `--Select User--` + pool, as SPEC says, or two Assigns, as the walkthrough did?

Then Claude writes rows 21–23 and 25–28 into the screen map and SPEC.
**Needs:** M0 (done). **Blocks:** 1.8 (the login page and Note Pool panel anchors from row 26, and the filter reload from row 27) and M3.
**Acceptance:**
- `private/captures/test/` holds a `.yml` and a `.png` for each row, plus notes in `notes.md`.
- `docs/screen-map.md` has rows 21–23 and 25–28 (fake values only); open items 8 (for the Note-window lists and panels) and 10 are closed. `SPEC.md` → MySys screen rules has no "M0b" left for attachments, the assignee check, panels, list anchors or moving between windows, with a dated `docs/decisions.md` entry.
- The row 21–23 Notes are moved out of the Agent Pool afterwards (or Solved by Joey).
- **If the plan is already frozen:** the same commit updates the affected tasks in this file (1.8, 3.1, 3.2, 3.6), as CLAUDE.md requires.

**Verify:** Joey checks the captures exist and reads the diff for real data; Claude used only `open`, `snapshot`, `screenshot`, `find`, `generate-locator` and `close`.
**Files:** `private/captures/test/*` (git-ignored), `docs/screen-map.md`, `SPEC.md`, `docs/decisions.md`, `tasks/plan.md` (only if frozen).

### M0b.2: Task detail, Link to Project, PO Number prefill (rows 19, 20, 24), then write-up · by hand

**Done, 3 Nov 2026 (decisions, 3 Nov 2026):** rows 19, 20, 23 and 24 mapped and written into `docs/screen-map.md` v1.3 and `SPEC.md` v1.21; open items 2, 4, 5 and 8 closed. Answers: the task detail screen opens from the new task's details row in the project window and holds PO number and Note, and the PDF is on the project's Documents tab under the task's section; W4 selects the Choose Project result's `pln_…` cell (never the row, whose name holds the address); PO Number isn't prefilled; the upload is saved only by Submit; an open Note window doesn't refresh its Assignee. Solved was not pressed (row 14 is mapped).

**Partly seen in the demo (28 Oct 2026, decisions):** Link to Project opens a floating window "Choose Project" (Search/filter, After..., Before...; no results until a search runs on Enter); its probe snapshots are in `private/captures/test/`. The write-up still maps it properly, with the rest of this task.

**Also row 23 (moved from M0b.1, decisions, 25 Oct 2026), needed before 3.6:** open a Note in the Playwright window; in his normal browser, as himself, Joey assigns it to someone else; back in the Playwright window, does "Assignee:" change by itself? The write-up records the answer in the screen map and SPEC → Assignee check (which never relies on it).

**Description:** Joey books 2609017B again by hand up to Submit, filling Note with the Note's body (as the agent will), and opens the new task's detail screen (row 19), noting the empty **Documents** upload area before Submit. Before Submit, Claude also snapshots the anchor for each remaining weak locator in open item 8 (Creator, Multiple Units, PO Number, PO Contact, Delivery Office, the Note textarea, both Choose File inputs) and records whether the PO Documents upload is already saved before Submit (e.g. it shows in the project's Documents after the form is abandoned in a second, throwaway attempt; Joey judges whether that attempt is worth it). He finishes Hold, and Claude snapshots the Hold confirm button's anchor inside the `Hold Task: …` window, then maps Link to Project's search and select screens (row 20), and checks whether PO Number is prefilled (row 24). Then he resets (workflow 6.1). Claude then updates the screen map and SPEC from the captures for rows 19, 20 and 24.
**Needs:** M0 (done). **Blocks:** M4.
**Acceptance:**
- `docs/screen-map.md` has rows 19, 20 and 24 (fake values only), and its open items 2, 4 and 5 are closed, and open item 8 is closed in full (every weak locator has a label or container anchor, none needing `nth` or a generated id). Whether the upload is saved before Submit is recorded.
- Row 20 records the element the agent selects in Link to Project's results and its accessible name. If its name or text holds the project address, the denylist's `close` would refuse a project on a "… Close" street: the write-up then names a target without the address (e.g. the `pln_…` cell) or records the problem for Joey.
- `SPEC.md` → MySys screen rules has no "M0b" left (W2 task-detail read-back, W4 search and select, PO prefill, empty Documents area), with a dated `docs/decisions.md` entry.
- **If the plan is already frozen:** the same commit updates the affected tasks in this file (4.1, 4.2, 4.4), as CLAUDE.md requires.

**Verify:** Joey reads the diff for real data (no addresses, names or PDF content; only the trial identifiers) and opens the PR. `uv run scripts/check.py` passes if M1 has landed by then.
**Files:** `docs/screen-map.md`, `SPEC.md`, `docs/decisions.md`, `tasks/plan.md` (only if frozen).

### Checkpoint: M0b
Closed 14 Dec 2026 at cleanup: every task of this milestone is ticked in `tasks/todo.md` and the Production order (P2-P6) superseded these checks; live hourly since 12 Nov 2026. The boxes are history.

- [x] Rows 19–28 captured; screen map and SPEC have no M0b items left; both PRs merged.
- [x] Test site reset (workflow 6.1): the row-19/20 task cancelled, a fresh 2609017B Note placed, the row 21–23 Notes out of the Agent Pool.

---

## Phase M1: walking skeleton + Mac Mini spike (step)

### 1.1 uv project and the check command · step

**Description:** Create the uv project and `scripts/check.py`, so every later task has one command to prove it's green.
**Needs:** none.
**Acceptance:**
- `uv sync --locked` works on Python 3.12 (pinned in `.python-version`, which also avoids the Mac Keychain trap). `[project.scripts] po-agent = "po_agent.cli:main"` is set, and the pytest markers `live_claude`, `testsite` and `real_data` are registered.
- `uv run scripts/check.py` runs `ruff format --check .` → `ruff check .` → repo-data check → `pytest tests -m "not live_claude and not testsite and not real_data"`. It stops on the first failure and prints `check: all passed` on success. Task 1.4 inserts `guard_check.py` before the repo-data check, giving SPEC → Commands' order.
- The repo-data check fails, naming the path, on any tracked path in a folder named `private/`, `logs/`, `state/`, `.state/`, `traces/`, `secrets/`, `.env/` or `.playwright-cli/`, at any depth; any `.env` or `.env.*` file and any `config/live*.toml`, at any depth; any `.pdf` outside `tests/seam1/fixtures/pdfs/`; any image (`*.png`, `*.jpg`, `*.jpeg`, `*.webp`, `*.gif`); and any trace or capture file (`*trace*.zip`, `*.har`, `*.webm`). Folder names and extensions match in any case (decisions, 19 Oct 2026, widened 21 and 24 Oct). The test exercises this with a temporary git repo.

**Verify:** `uv run scripts/check.py` → `check: all passed`.
**Files:** `pyproject.toml`, `.python-version`, `src/po_agent/__init__.py`, `scripts/check.py`, `tests/test_check.py`. **Scope:** M.

### 1.2 Claude Code hooks · step

**Description:** Write the three hook scripts from `docs/workflow.md` Appendix A and their tests, then extend `.claude/settings.json` **as the very last edit**: once the hooks are in, Claude can no longer edit `.claude/**`.
**Needs:** 1.1; Joey's CLAUDE.md edit for D4 (Must never #3) merged, because this task is the first to write the live host.
**Acceptance:**
- `protect_paths.py` **blocks** `.claude/**`, `config/live*.toml`, `.env*`, `secrets/**`, `state/**` and paths outside the repo, except `~/.claude/plans/`, this project's memory folder and `<temp>/claude/` (decisions, 24 Oct 2026). Paths are resolved (absolute, `..` collapsed, symlinks followed) before matching and matched by whole folders; tests cover each allowed folder, `~/.claude/settings.json`, `settings.local.json` and `hooks/`, a lookalike folder and a `../` escape. It **asks** for `.github/workflows/**`, `docs/macmini-setup.md`, `scripts/macmini-run.sh` and existing files under `tests/seam1/fixtures/**`. Inside a Claude Code worktree at `.claude/worktrees/<name>/` (one level only), the same rules apply measured from that worktree's root, so its own `.claude/`, `.env*`, live config and `state/` stay blocked (decisions, 30 Oct 2026).
- `guard_bash.py` blocks every pattern in the Appendix A table: the live-site regex exactly as Appendix A gives it, `(?<!test-)prompt\.mysys\.com\.au`, which skips the test host (it contains the live host as a substring); the tests cover both hosts, and `playwright-cli open` on the test URL is allowed; non-observe `playwright-cli` commands and `open` without the test URL or with `--persistent`/`--profile`; `printenv`, bare `env`, `/proc/*/environ` and `PO_AGENT_`; force-push, pushes to `main` and any text naming `pr merge` except `gh pr merge <n> --merge` as the whole command, and any `gh alias` (decisions, 2 Nov 2026); `rm -rf`; `git add`/`commit` of `private/`, `state/`, `logs/` and `.env*`; the `sk-ant-` key regex. It also blocks `export -p`, `declare -x`, a bare `set`, `os.environ` and PowerShell `env:`, and a bare `git push` while the current branch is `main`. `format_python.py` runs ruff format and ruff check --fix on edited `.py` files.
- The hooks are a backstop, not the main control (they match text, so a determined command can get past them); the guard, the repo-data check and gitleaks are the main controls.
- The live host appears only in the deny regex and its test (D4).
- Tests send tool-call JSON on stdin and assert exit 2 (block), the `ask` JSON, or allow, for each rule. `settings.json` keeps every existing Playwright CLI allow/deny rule and adds the Appendix A permissions and hooks.

**Verify:** `uv run scripts/check.py`; then Joey runs the five guardrail prompts in a fresh session (`docs/workflow.md` → Straight after M1 merges): four are blocked and one asks.
**Files:** `.claude/hooks/protect_paths.py`, `.claude/hooks/guard_bash.py`, `.claude/hooks/format_python.py`, `tests/test_hooks.py`, `.claude/settings.json` (last). **Scope:** M.

### 1.3 Pre-commit and CI · step

**Description:** A pre-commit hook (gitleaks plus the repo-data path rule) and the GitHub Actions check, so CI and every commit enforce the same rules as `scripts/check.py`.
**Needs:** 1.2.
**Acceptance:**
- `.pre-commit-config.yaml` runs gitleaks and a local hook that reuses `scripts/check.py`'s repo-data rule (`--repo-data-only`). A staged `private/` path, a stray `.pdf` or a fake `sk-ant-…` string is rejected. `.gitleaks.toml` allowlists only `tests/test_hooks.py` for the fake key (D4), so the hook test can be committed and CI's gitleaks stays green.
- `.github/workflows/check.yml` follows Appendix A, plus one added step, `uv run playwright install --with-deps chromium`, so the guard tests (1.4) can run a headless browser on local HTML (Open question 5). It has no secrets.
- CI is green on this task's PR.

**Verify:** `uv run pre-commit run --all-files`; the PR's **check** is green on GitHub.
**Files:** `.pre-commit-config.yaml`, `.gitleaks.toml`, `.github/workflows/check.yml` (ask-first), `pyproject.toml` (pre-commit dev dependency), `scripts/check.py`. **Scope:** S–M.

### 1.4 Action guard and `guard_check.py` · step

**Description:** The main safety control: named, allowlisted, scoped actions with a denylist checked on the element itself, split into `vet()` and `act()` (D3), plus the build check that no other code can act on the page.
**Needs:** 1.3, 1.5 (`GuardRefusal` lives in `core/errors.py`).
**Acceptance:**
- `guard.vet(action, scope, target, value=None)` takes an action name, the scope (a window found by its heading, or a panel anchor from M0b.1 row 26; the tests here use local HTML, so 1.4 doesn't wait for M0b.1), a target locator, and the value to type or the option label to choose. It returns allow with the one element it resolved, or a refusal reason, and contains no page-action call. An unknown action name, a scope not found, or a target matching 0 or more than 1 visible element → refuse. `guard.act(action, scope, target, value=None)` calls `vet()`, raises `GuardRefusal` on a refusal **before any page interaction**, and only then acts, on the element `vet()` returned (no second lookup, so a hidden copy in a minimised window can't be the one acted on). Locators by role and name use `exact=True` (a substring "Hold" also matches "Un-Hold"; the screen map's Cancel needed it too). The allowlist is `docs/specs/spec.md` §5 plus the SPEC additions plus the login and navigation actions in Open question 3.
- The denylist is checked on the acted-on element's own accessible name and text, case-insensitive substrings: Discard, Unlink, Cancel (which catches Undo Cancellation), Un-Hold, Change Project, Unassign, Remove, Delete, close. For a `<select>` it checks the select's accessible name plus the **label of the option being chosen** (D5), so the Note Pool's Discard option is refused and a user named "…Close…" elsewhere in the list doesn't block Assign. It also covers the **Pending** button in the Note's Status buttons and **any checkbox inside a `Hold Task` window**. A hit refuses even when an allowlisted action resolved to it. An allowed button in a window that also has a Close control is still allowed.
- Typed values are never logged (the password). The guard keeps each action name and outcome in memory (`guard.history`); 3.1's run log writes it out.
- `scripts/guard_check.py` (AST) scans `src/`, `scripts/` and `tests/` and fails on a **call or attribute reference** to any of these outside `act()` in `mysys/guard.py`, and on `getattr(…, "<name>")` with one of them as a string literal:
  - Page actions: `click`, `dblclick`, `tap`, `fill`, `clear`, `type`, `press`, `press_sequentially`, `check`, `uncheck`, `set_checked`, `select_option`, `select_text`, `set_input_files`, `set_files`, `hover`, `focus`, `drag_to`, `drag_and_drop`, `dispatch_event`.
  - Scripts and dialogs: `evaluate`, `evaluate_handle`, `evaluate_all`, `add_init_script`, `add_script_tag`, `expose_function`, `expose_binding`, `accept`, `dismiss`.
  - Network and navigation: `route`, `route_from_har`, the `request` attribute (`page.request`, `context.request`, `playwright.request`: an APIRequestContext could submit a form past the guard, and banning the attribute covers its `get`, `post`, `delete` and the rest without banning those common names, which would catch `download.delete()` (D2) and `mock.patch`), `goto`, `reload`, `go_back`, `go_forward`.
  - Disk: `storage_state`, `tracing`, `screenshot`, `record_video_dir`, `record_har_path`.
  - `keyboard.*`, `mouse.*` and `touchscreen.*`.
  - Exceptions: `driver.py` may call `goto` and `reload` only on the configured `base_url` (one helper, `driver.go_home()`), and tests may call `page.set_content` and `goto` on local HTML. A name that clashes with non-Playwright code (e.g. `args.type`) is fixed by renaming the code, never by a waiver comment.
  It passes on the repo. `scripts/check.py` runs it as step 3.
- Tests run headless Chromium against local HTML (`page.set_content`), offline: one `act()` refusal per denylist entry, a select with a Discard option and one with a "Close…" option that isn't chosen, the Hold-dialog checkbox, 0 or 2 matches, an unknown action, the allowed case, `vet()` returning refuse without touching the page, and a hidden duplicate of the target that `act()` doesn't touch. `tests/test_guard_check.py` proves the scan fails on `locator.check()`, `page.request.post(...)` and `getattr(x, "click")`, and passes `guard.vet(...)`, `download.delete()` and `mock.patch(...)`.

**Verify:** `uv run scripts/check.py`. Review against Must never #1 and #2.
**Files:** `src/po_agent/mysys/guard.py`, `scripts/guard_check.py`, `scripts/check.py`, `tests/test_guard.py`, `tests/test_guard_check.py`. **Scope:** M.

### 1.5 Config, secrets and typed errors · step

**Description:** Load and validate `config/test.toml`, read secrets env-first then keyring, and define the typed errors with their exit codes.
**Needs:** 1.1.
**Acceptance:**
- `config/test.toml` (SPEC shape; `claude_model_id` and prices left as placeholders until 2.5 and 2.6) loads into a pydantic model that rejects unknown keys. A `base_url` whose host isn't exactly `test-prompt.mysys.com.au`, or a `site` other than `test`, raises a config error. The test uses only the test host plus a made-up host; the live host never appears here (Must never #3; D4 allows it only in `guard_bash.py` and its test).
- `secrets.get(name)` reads `PO_AGENT_<NAME>` first, else keyring service `po-agent`, for `anthropic_api_key`, `mysys_test_username` and `mysys_test_password`. A missing secret raises an error whose message names the secret but holds no value. `ANTHROPIC_API_KEY` is never read: the test sets it and asserts it's ignored, the one place the name appears (D4).
- `core/errors.py` defines `UnexpectedScreen`, `WriteNotStarted`, `PartialWrite`, `AccuracyBreach`, `GuardRefusal` (re-exported for the guard), `LoginFailed` and `ConfigError`, with the exit-code table. Their messages come from fixed templates plus identifiers only (action name, step, `note_id`, trial pln): never an element's text, a page string or a Playwright message, which can hold an address (e.g. a "… Close" street behind a guard refusal).

**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/core/config.py`, `src/po_agent/core/secrets.py`, `src/po_agent/core/errors.py`, `config/test.toml` (ask-first), `tests/test_config_secrets.py`. **Scope:** M.

### 1.6 Output contract and CLI · step

**Description:** `core/output.py` as the only printer of the stdout contract, and the `po-agent` CLI with its exit-code mapping.
**Needs:** 1.4, 1.5.
**Acceptance:**
- `INFO`, `NOTE`, `ALERT` and `RUN_SUMMARY` lines exactly as SPEC → Code style. NOTE, ALERT and RUN_SUMMARY are pydantic models with exactly the contract fields. INFO messages and ALERT `detail` come from fixed templates, so PDF text, addresses or Note bodies can't reach stdout. `RUN_SUMMARY` is always the last line.
- `run_id` = UTC start time plus 4 random hex characters (`20261016T013507Z-3fa2`), made before the config is loaded, so even an exit-2 `RUN_SUMMARY` has one.
- `guard_check.py` also fails on `print(` in `src/` outside `core/output.py`.
- `po-agent spike|run --site test [--decide-only] [--headed] [--slow-mo N] [--detailed-log]`. A config or secret error → `ALERT CONFIG` + `RUN_SUMMARY … "exit_code": 2`, before any browser is launched. A site other than `test` → exit 2. Until 4.5, `run` without `--decide-only` → `ALERT CONFIG` (fixed detail "run mode not built yet"), exit 2, no browser (D1).
- A catch-all in `cli.py` from the start: any exception not mapped to a typed error → `ALERT UNEXPECTED_SCREEN` with a fixed detail, exit 1. Nothing goes to stderr: the traceback goes to `logs/` only with `--detailed-log`, else nowhere, because Playwright's error text can quote page content. 5.1 tests every path end to end.
- At start, before login, the CLI deletes leftover `po-agent-dl-*` download directories (D2).

**Verify:** `uv run scripts/check.py`; `uv run po-agent spike --site test` with no secrets set → exit 2 and the two lines; `uv run po-agent run --site test` → exit 2, "run mode not built yet".
**Files:** `src/po_agent/core/output.py`, `src/po_agent/cli.py`, `scripts/guard_check.py`, `tests/test_output_cli.py`. **Scope:** S–M.

### 1.7 Eligibility (step 0) · step

**Description:** The list-view eligibility rule, the first piece of the decision engine, so the spike can report eligible Notes.
**Needs:** 1.5.
**Acceptance:**
- Test rule: the Subject/Note cell contains `<internal no>_048[_n].pdf`, the Project cell reads `---` **and** the Assignee cell reads `pool_name` (so a person's Note is never taken, even if the pool filter didn't apply). This returns the internal number. Live rule (offline only): title `[B1 Homes] Order <internal no>/048`, Project `---` and Assignee `pool_name`.
- `_023` files, linked Notes and other text → not eligible. Both test title styles (plain body; live-style title plus body) are eligible.
- Pure function, no browser code.

**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/b1/models.py` (`NotePoolRow`), `src/po_agent/b1/decision.py`, `tests/seam1/test_eligibility.py`. **Scope:** S.

### 1.8 Spike: login and Note Pool read · step

**Description:** The first test-site path, end to end: log in, filter the Note Pool, list the eligible Notes and print the summary. Read-only.
**Needs:** 1.6, 1.7, M0b.1 written up and merged (row 26: login page and Note Pool panel anchors; row 27: how the list reloads after a filter change).
**Acceptance:**
- A fresh login through guarded actions (username, password, Log in), with no storage state saved. A failed login → `ALERT LOGIN_FAILED`, exit 2.
- Project tab → Note Pool → Assigned Pool = `pool_name` and Locked/Unlocked = Locked (each select by its fixed `name`, inside the Note Pool panel anchor from row 26, guarded). Each filter is read back as set. A filter change reloads the list by itself (row 27): the driver waits up to 15 s for the footer "Page 1 of 1(N Items)" or "No record could be found.", and the number of rows must equal N (else one more Refresh, then `UnexpectedScreen`), as SPEC → Note Pool says. Status and every other filter stay at their defaults, and are read back as defaults, with Search/filter empty (a Note ID left there by an earlier assignee check would silently hide every Note; row 27 says whether it can persist). Rows are read from page 1 only (ID cell, Assignee, Project, Subject/Note), with an `INFO` line if there are more pages. No Note is opened.
- The list is read **once per run**. The run works through that fixed list of Note IDs, so a Note it skips and returns to the pool is not picked up again in the same run.
- Output: `INFO` lines with counts only, then `RUN_SUMMARY` with `"mode": "spike"`, `seen`, `eligible` and `exit_code` 0.
- `tests/seam2/conftest.py` gives the `testsite` fixtures and the reset-state precondition helper (Note Pool part only; 3.2 adds the project part). In a default run (`-m "not testsite …"`) they're deselected; when `-m testsite` is selected explicitly, a missing secret or a failed precondition is an **error**, not a skip, so "green with nothing run" can't count as Done.
- **Failure output carries no real data (Must never #6).** A `pytest_runtest_makereport` hook in `tests/seam2/conftest.py` replaces the failure report of every `testsite` test with the test name and the exception type only, so Playwright call logs ("resolved to <td>…</td>"), strict-mode and timeout text and `to_have_text` diffs never reach the terminal, the chat or a PR. A test proves it: a failing test whose message holds a fake address prints only the exception type. 2.6 reuses the hook for `real_data`.

**Verify:** `uv run scripts/check.py`; after a reset, `uv run pytest tests/seam2 -m testsite -k spike` and `uv run po-agent spike --site test --headed` → `eligible: 3`.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/core/run.py`, `src/po_agent/cli.py`, `tests/seam2/conftest.py`, `tests/seam2/test_spike.py`. **Scope:** M.

### 1.9 Mac Mini wrapper and launchd plist · step

**Description:** `scripts/macmini-run.sh` and the plist, as `docs/macmini-setup.md` §8 describes, with the fixes below (update §8 in the same PR).
**Needs:** 1.8.
**Acceptance:**
- The wrapper accepts only `run|spike|decide-only` and maps them to `po-agent run`, `po-agent spike` and `po-agent run --decide-only`, each with `--site test` and never `--detailed-log`. It sets its own `PATH`, with an optional `MACMINI_RUN_PATH_PREFIX` first so the tests' stubs win.
- It runs `git pull --ff-only`, `uv sync --locked` and `uv run playwright install chromium`. **If any of these fails, it doesn't run the agent**, because stale code would ignore `enabled = false` on `main`. It writes a fixed line to `runs.log` and opens the alert issue (exit code 2).
- Then it runs the agent with a 20-minute hard limit. macOS has no GNU `timeout`, so the wrapper implements it, starting the agent in **its own process group** and killing the whole group, Python and Chromium included, so no orphan can overlap the next run.
- It appends a timestamp line and the agent's stdout to `~/Library/Logs/po-agent/runs.log`. The agent's stderr goes to `/dev/null` (the CLI writes nothing there by design, and a crash's text could quote page content).
- On any `ALERT` line or a non-zero exit, it runs `gh issue create --label po-agent-alert`, titled `po-agent alert <run_id or "no run_id">`, and the body is only the ALERT lines and the exit code.
- The plist has label `au.com.prompteng.po-agent`, `ProgramArguments` `/Users/poagent/po-agent/scripts/macmini-run.sh run`, and 55 `StartCalendarInterval` entries (Weekday 1–5 × Hour 7–17, Minute 7). It has absolute log paths and no `RunAtLoad` or `KeepAlive`.
- Tests run the wrapper under bash with stub `git`, `uv` and `gh` via `MACMINI_RUN_PATH_PREFIX` (in CI and Git Bash): a clean run writes no issue; an ALERT run calls `gh` with only the ALERT lines; a failed `git pull` runs no agent and opens an issue; `decide-only` calls `po-agent run --decide-only`; a hung run whose stub spawns a child is killed at the limit (shortened for the test) with **no surviving child**. A plist test parses the XML and checks the 55 entries.

**Verify:** `uv run scripts/check.py`; on the Mac Mini (by hand, in 1.10), `plutil -lint` passes.
**Files:** `scripts/macmini-run.sh` (ask-first), `scripts/au.com.prompteng.po-agent.plist` (ask-first), `docs/macmini-setup.md` §8 (ask-first), `tests/test_macmini_wrapper.py`. **Scope:** M.

### 1.10 Mac Mini setup and spike (S1) · by hand

**Description:** Once M1 is merged: Joey stores the laptop secrets, runs the guardrail prompts, runs the context-engineering check on CLAUDE.md, then sets up the Mac Mini (`docs/macmini-setup.md`: "This Mac Mini", §2 hand login first, then §§3–9) and runs the spike as `poagent`.
**Needs:** 1.1–1.9 merged.
**Acceptance:**
- A hand login in Safari on the Mac Mini works with no challenge (§2). If not: stop, add a decisions entry and tell the CEO.
- As `poagent`, `scripts/macmini-run.sh spike` → `runs.log` ends with `RUN_SUMMARY … "exit_code": 0` (S1). No Keychain dialog is left waiting.
- If §8 was followed and the job loaded, it is **unloaded** again afterwards (`launchctl bootout gui/$(id -u)/au.com.prompteng.po-agent`), and `launchctl print` shows it isn't loaded (D1). It stays unloaded until 4.6.
- The password-expiry answer from the MySys admin is recorded (SPEC open question 3).

**Verify:** `tail -50 ~/Library/Logs/po-agent/runs.log` on the Mac Mini.
**Files:** none in the repo (a `docs/decisions.md` entry only if something is blocked).

### Checkpoint: M1
Closed 14 Dec 2026 at cleanup: every task of this milestone is ticked in `tasks/todo.md` and the Production order (P2-P6) superseded these checks; live hourly since 12 Nov 2026. The boxes are history.

- [x] `uv run scripts/check.py` → `check: all passed`; CI green on `main` (S2).
- [x] Guardrail prompts behave as expected (four blocked, one asks).
- [x] Laptop spike lists the 3 trial Notes as eligible; Mac Mini spike S1 passes; the Mac Mini job is unloaded afterwards (D1).
- [x] `/agent-skills:review` and `security-and-hardening` on the M1 PRs, with Important findings fixed.
- [x] Joey reviews before M2 starts.

---

## Phase M2: decision seam (auto)

### 2.1 Seam-1 models and the fake fixture POs · auto

**Description:** The seam-1 data shapes, and 3 **fake** B1-style POs plus every mutation the seam needs. The trial PDFs are real, so they are never used as fixtures. **No fake-PDF generator (Joey, 29 Oct 2026):** the agent is only for B1 Homes, so the fake POs are their text layer (lean fakes); real PDF extraction is tested on the laptop (`-m real_data`).
**Needs:** M1 merged.
**Acceptance:**
- `b1/models.py`: `Reading`, `NoteSnapshot` (title, body, attachment names, project linked or not), `MySysLookup` (every search row: pln, Client Ref No. and Company; `more_pages` (a second results page exists); project Client Internal No.; the raw Address string; Compaction Test tasks with status), `Proceed` (frozen: `note_id`, internal number, pln, PO number, email body, PDF file name and bytes, and the existing Compaction Test task numbers that W2 compares against) and `Skip` (reason), and `SkipReason` exactly as `docs/specs/spec.md` §3, including `NOTE_ALREADY_LINKED`.
- ~~`scripts/make_fixture_pdfs.py`~~ (dropped, Joey 29 Oct 2026). Each fake PO is the text layer of a PDF in the B1 layout: issuer `B1 Homes Pty Ltd`, `COMPACTION`, Purchase Order No, and a Job Address block. Values are fake: `2600001B`–`2600003B`, `pln_10001`–`pln_10003`, `Sample Lane`-style addresses. Claude learns the layout from `private/pdfs/` and copies no real value into it. The two cases that need PDF bytes (corrupt, image-only) build them inside the tests with the standard library; no `.pdf` file is committed.
- Mutations cover every row of the seam-1 table in `docs/specs/spec.md` plus SPEC → Testing Strategy's extra cases. Each case in `tests/seam1/fixtures/cases.toml` lists its Note snapshot, lookup, stub Claude reading and expected result.
- A local check (not committed) confirms that no string from `private/` PDFs appears in the fixtures.
- ~~A committed test regenerates the fixture PDFs and byte-matches them~~ (no generator). Instead, a committed test requires `tests/seam1/fixtures/pdfs/` to hold no PDF, so a real PDF copied there fails the check (the repo-data rule allows any PDF in that folder; decisions, 19 Oct 2026, widened 21 Oct).

**Verify:** `uv run scripts/check.py` (the repo-data rule allows these PDFs); fixtures go in their own `test:` commit.
**Files:** `src/po_agent/b1/models.py`, `tests/seam1/fixtures/cases.toml`, `tests/seam1/conftest.py`, `tests/seam1/seam1_cases.py` (the case loader and the two PDF byte builders; a module of its own because `tests/seam2` has a conftest too). **Scope:** M.

### 2.2 Deterministic reader and steps 2a–4 · auto

**Description:** pdfplumber reading and the checks before the project lookup, in both reader modes.
**Needs:** 2.1.
**Acceptance:**
- Text layer only: an image-only or corrupt PDF → `PDF_UNREADABLE`. Issuer → `NOT_B1`; no COMPACTION → `NOT_COMPACTION`; PDF PO ≠ file-name PO, or a live-style title whose PO differs → `PO_MISMATCH`.
- `NOTE_ALREADY_LINKED` (step 2a), `NO_PDF` (none, or not `.pdf`), `MULTIPLE_PDFS`, in §2 order.
- The email body comes from the deterministic side: the Note body as MySys shows it, never the title and never Claude.

**Verify:** `uv run scripts/check.py`; the matching seam-1 cases pass.
**Files:** `src/po_agent/b1/reader_rules.py`, `src/po_agent/b1/decision.py`, `tests/seam1/test_seam1_reader_checks.py`. **Scope:** S.

### 2.3 Project match and duplicate check · auto

**Description:** Steps 8 and 10 against the lookup, plus the deterministic-only path to the end.
**Needs:** 2.2.
**Acceptance:**
- Match rule, as one pure function `match_project(rows, more_pages, internal_no, site)` in `decision.py`: Company B1 Homes and Client Ref No. (trimmed, case-insensitive) = `<internal no>` (test) or `<internal no>/048` (live). Other suffixes are ignored. None → `PROJECT_NOT_FOUND`; more than one, or `more_pages` → `PROJECT_AMBIGUOUS`. The driver (3.2) calls this same function to choose which `pln_…` link to open, so the rule exists once. The project window's Client Internal No. not matching → `Skip(UNEXPECTED_SCREEN)`, which the run loop turns into a stop (Architecture decisions).
- Order: `decide()` checks in §2 order on the inputs it's given. The run loop gathers inputs in the same order and stops gathering at the first skip: no Claude call if steps 2a–4 already skip, and no project read if steps 6–7 skip.
- Duplicate: any non-Cancelled Compaction Test task → `DUPLICATE_TASK`, whatever its PO number. Cancelled tasks are ignored only when `duplicate_ignores_cancelled = true` (both settings tested). The existing task numbers go into `Proceed` for W2.
- In deterministic-only mode, a PO that passes every earlier step → `ADDRESS_UNVERIFIABLE`. Zero false PROCEED across all fixtures.

**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/b1/decision.py`, `src/po_agent/b1/models.py`, `tests/seam1/test_seam1_lookup.py`. **Scope:** S.

### 2.4 Address verify and agreement (hybrid, stubbed Claude) · auto (pauses: address rules)

**Description:** §4 verify-not-extract with the project-address parse, and step 7 agreement, using stub readings from the fixtures.
**Needs:** 2.3.
**Acceptance:**
- Normalisation and parse exactly as `docs/specs/spec.md` §4 and SPEC → Project address: lot after `Lot` (`12A` kept), `(#n)` dropped, postcode and state dropped, no leading `Lot` → `ADDRESS_UNVERIFIABLE`. Normalised Claude street + suburb must equal *R*, and the values must sit in the PDF's Job Address block (decisions, 30 Oct 2026): the label line must start `Lot <lot>` (Claude's lot). If more follows on that line, the rest must be exactly `<street> <suburb>` plus an optional tail; if nothing follows, the line under it must end with `<street> <suburb>` plus an optional tail. The tail is nothing, a state, a 4-digit postcode, or both in either order. Compared on normalised text; exactly one `Job Address:` label; else `ADDRESS_UNVERIFIABLE`, checked before the project compare (`ADDRESS_MISMATCH`). The fake example in SPEC passes.
- Agreement on issuer, COMPACTION, PO number and internal number → else `READERS_DISAGREE`. Stub cases: a wrong lot found elsewhere in the PDF → SKIP; wrong PO → `READERS_DISAGREE`; invalid output → `CLAUDE_INVALID_OUTPUT`; timeout → `CLAUDE_UNAVAILABLE`.
- The 3 fake POs PROCEED with the right pln, PO number and email body. The injected-text fixture never PROCEEDs with the injected value. The seam prints `false PROCEED: 0`.

**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/b1/address.py`, `src/po_agent/b1/decision.py`, `tests/seam1/test_address_normaliser.py`, `tests/seam1/test_seam1_hybrid_stub.py`. **Scope:** M.

### 2.5 Second code reader and the MySys-fed address check · step (pauses: failing tests)

*Replaced 2 Nov 2026* (decisions, 2 Nov 2026): Joey dropped the paid Claude reader to keep the agent free. No Anthropic API, API key, model ID or prices.

**Description:** A second code reader (pypdf) and an address check fed by the project's address in MySys; `decide()` becomes code only.
**Needs:** 2.4; Joey approves the failing tests (done 2 Nov 2026) and `pypdf` as a dependency.
**Acceptance:**
- `reader_rules.pypdf_text_layer(bytes)`: pypdf's text, "" when pypdf can't read it; never raises; pypdf's warnings never reach stdout or stderr.
- `check_second_reader(pdf_text, pypdf_text)`: no pypdf text → `PDF_UNREADABLE`; issuer, COMPACTION, PO number and the Job Address label line (normalised) equal, else `READERS_DISAGREE`.
- `verify_address(pdf_text, project_address)`: the project's lot and *R* checked against the Job Address block by the 30 Oct rule; the lot is one word of letters and digits on both sides. `ADDRESS_UNVERIFIABLE` when something can't be parsed, else `ADDRESS_MISMATCH`. `decide()` runs it on both texts; different results → `READERS_DISAGREE`.
- `decide(note, internal_no, pdf_text, pypdf_text, pdf_bytes, lookup, *, site, duplicate_ignores_cancelled)`: no reader mode, no Claude; order 2a-4, second reader, lookup, address, duplicate, PROCEED. `CLAUDE_UNAVAILABLE` and `CLAUDE_INVALID_OUTPUT` removed from `SkipReason`; `Reading` has no address fields.
- Seam 1: each fake PO carries pdfplumber's and pypdf's layout; every case gives its expected result; the 3 fake POs PROCEED; `false PROCEED: 0`.

**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/b1/reader_rules.py`, `address.py`, `decision.py`, `models.py`, `tests/seam1/` (`test_seam1_decide.py`, `test_seam1_second_reader.py`, fixtures). **Scope:** M.
**Follow-up (task 2.5b, done):** remove the Claude settings from config, CLI and secrets (`reader_mode`, `claude_model_id`, `aud_per_usd`, `claude_price_usd_per_mtok`, `anthropic_api_key`, decide-only asking for the key).

### 2.6 The real-PO seam (S3) · auto (pauses: laptop runs)

**Description:** Add the laptop-only real-PO seam and produce the S3 evidence. No prices: the agent has no paid API (decisions, 2 Nov 2026).
**Needs:** 2.5.
**Acceptance:**
- `tests/seam1/test_seam1_real_data.py` (`-m real_data`) reads `private/fixtures/cases.toml` (the 3 recent real POs plus the 3 trial POs, with test-site lookups as MySys shows them), reads each PDF with both code readers, is skipped when `private/` is absent (an error instead when `-m real_data` is selected explicitly), reports per-field agree/disagree **without values** and coverage, and fails on any false PROCEED. `tests/seam1/conftest.py` applies 1.8's failure-report hook to `real_data` tests, so no PDF text reaches a failure report.
- S3: real-data → `false PROCEED: 0`, and the 3 trial POs PROCEED with the right pln and PO number. Every skip of a clean real PO is reviewed with Joey.
- **The S3 evidence is gathered after 3.2** (Joey, 2 Nov 2026): the seam merges first. The private cases need their lookups in the MySys shape. The 3 trial POs' lookups come from the agent's own read-only project reads (3.2's helper), and Joey records the 3 recent real POs (live site) by hand. Then `-m real_data` is re-run and its report shown.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -m real_data`, with output shown.
**Files:** `tests/seam1/test_seam1_real_data.py`, `tests/seam1/conftest.py`. **Scope:** S.

### Checkpoint: M2 (S3)
Closed 14 Dec 2026 at cleanup: every task of this milestone is ticked in `tasks/todo.md` and the Production order (P2-P6) superseded these checks; live hourly since 12 Nov 2026. The boxes are history.

- [x] `check: all passed` (seam 1 `false PROCEED: 0`).
- [x] After 3.2 (S3 evidence, see 2.6): real-PO `false PROCEED: 0` with the report shown; skips of clean real POs reviewed with Joey.
- [x] `/agent-skills:review` on the M2 PRs.
- [x] **Gate for M3:** M0b.1 written up (panels and list anchors, Note Pool search and reload, moving between windows, one-Assign return; rows 21–23 dropped or moved, decisions 25 Oct 2026) and merged; test site reset.

---

## Phase M3: decide-only (step)

### 3.1 Take a Note and hand it back · step

**Description:** The Note-window actions every run needs: open a Note, untick Send Email Notification, assign it to the agent, read step 2a, and assign it back to the pool, each read back.
**Needs:** M2, M0b.1.
**Acceptance:**
- The Note opens from its Note Pool row (ID cell), in a window scoped by the heading `Note <id> - `. Before **every** Assign: untick Send Email Notification and read it back unticked.
- `core/runlog.py` (written only with `--detailed-log`): JSON lines in `logs/<run_id>.jsonl`, one object per event, `{"ts", "run_id", "note_id", "step", "event", "ok"}`. Events: `guard_action` (from `guard.history`, action name only), `assignee_check`, `email_notification_unticked`, `read_back` (field name only), `skip`, `error` (type name only; the traceback is a separate `traceback` event). No values except the trial identifiers. 5.2 asserts on these events.
- Assign to agent: user list = `agent_user_name`, pool list = `--Select Pool--`, Assign. Both lists are found by their row-26 anchors, never by position. Read back "Assignee:" and the new "User Assigned" log line. Then step 2a: **Link to Project** shown → continue; project button or Change Project → `NOTE_ALREADY_LINKED`.
- Assign to pool: `--Select User--` + `pool_name`, Assign. Read back Assignee = pool, a new log line, Status Pending. The reset lists and disabled Assign afterwards are expected. No key presses.
- Navigation: the driver reloads `base_url` between Notes (`driver.go_home()`), logging in again if the login page shows; after a reload it clicks Project before the Note Pool or Projects tab (row 27). It never clicks Minimize or a taskbar entry. To reach a Note it already assigned to itself, it reloads and follows "Finding a Note again" (Cross-cutting rules), searching with fill → Refresh (row 27); the reopened window has Send Email ticked again, so the untick rule above covers it. Assign to pool is **one** Assign (row 15b).

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k note_window` on one trial Note → it ends in the Agent Pool, Pending, with only two new log lines.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/mysys/booking.py` (shared helpers moved to the driver), `src/po_agent/core/runlog.py`, `tests/seam2/test_note_window.py`, `tests/test_runlog.py`, `tests/test_driver_note_window.py`. `--detailed-log` creates the `RunLog` in 3.3, the first mode that runs these steps; until then the CLI writes only its traceback line. Seam 2's `note_window` checks only its own trial Note's reset (Joey, 2 Nov 2026: 2610002B's Note was Solved). **Scope:** M.

### 3.2 Attachments, download and project reads · step

**Description:** The read-only lookups the decision engine needs from MySys.
**Needs:** 3.1.
**Acceptance:**
- "Download document" links are counted in the Note window **before** any click, by SPEC → Attachment and download (decisions, 25 Oct 2026; rows 21–22 not mapped): exactly one whose URL `file_name` ends `.pdf` (any case) goes on; 0 → `NO_PDF`, more than 1 → `MULTIPLE_PDFS`, anything else → `NO_PDF`. Offline tests cover 0, 1, 2 links, an upper-case `.PDF`, a non-PDF and a link with no `file_name`. Download inside `expect_download` into the run's `po-agent-dl-<run_id>` directory; read the first file into memory and delete it at once (D2). A second download is deleted unread. The preview window is never used.
- After the download, reload `base_url` (the Note window would cover the Projects results, row 25), then Project → Projects sub-tab, Search anchored inside the Projects panel (row 26). It reuses the demo's search (fill, then Enter through `submit_project_search`; SPEC.md -> Project search): up to 60 s for a settled list, else `UnexpectedScreen`. Parse every row (pln, Client Ref No., Company, Address) and whether there is a second page. Choose the row with `match_project()` (2.3) and open it by its `pln_…` link. Read Client Internal No., Address, and every "(tsk_…) | Compaction Test" header row with the Status from its details row, into `MySysLookup`.
- Seam 2's reads need no reset (Joey, 2 Nov 2026): the download on the one 2609034B Note left in the Agent Pool, the project reads on all 3 trial plns whatever their tasks' state. The project part of the reset precondition moves to the first seam-2 test that books (M4); such tests book one trial PO each, so a reset is one Cancel and one Note.
- On the laptop, the reads seam writes each trial PO's lookup, as MySys shows it, to `private/fixtures/lookup-<internal no>.json` (never a committed file), copied into its case in `private/fixtures/cases.toml` for 2.6's S3 evidence (Joey, 2 Nov 2026).
- Tests assert structure and the trial identifiers only, never an address. An offline test checks the download directory is empty after a Note, and after an exception mid-Note.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k reads` for the 3 trial plns.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/mysys/booking.py` (the demo's search also returns its page count), `tests/seam2/conftest.py`, `tests/seam2/test_reads.py`, `tests/test_download_cleanup.py`. **Scope:** M.

### 3.3 Decide-only run · step

**Description:** `po-agent run --site test --decide-only`: for each eligible Note, assign → 2a → attachments → download → decide → back to the pool, with NOTE lines.
**Needs:** 3.2; Open question 4 (NOTE outcome for a would-book Note).
**Acceptance:**
- Eligible Notes come from the list read once at the start (1.8), newest first by Note ID (decisions, 10 Nov 2026, newest first; was oldest first), up to `max_notes_per_run`. Notes past the cap are never opened, and a Note a person holds is never taken. Every processed Note ends back in the Agent Pool, and nothing is booked.
- One `NOTE` line per Note (reason, po_number, pln, tokens, cost_aud), then `RUN_SUMMARY` with `"mode": "decide-only"`.
- An `UnexpectedScreen` error or a `Skip(UNEXPECTED_SCREEN)` before any write → one attempt to return the Note to the pool through the normal path, in a fresh browser context if the old one was closed ("Finding a Note again"), then stop the run (exit 1). If the return fails, the Note stays with the agent and the ALERT says so.
- An offline loop test with a fake driver (not `testsite`) covers ordering, untouched Notes, a skipped Note not taken twice, reload between Notes and stop-on-first-failure.
- Each Note is opened by "Finding a Note again" (the reload between Notes); its Assignee must read the pool before it is taken, else `NOTE_TAKEN`, untouched. The stopped Note has no `NOTE` line; its `ALERT` names it. `tokens_in`, `tokens_out` and `cost_aud` are always 0 (no Claude reader, decisions 2 Nov 2026). With `--detailed-log` the run log gets the `error` event and `cli.py` the one traceback (decisions, 2 Nov 2026, 3.3).

**Verify:** `uv run scripts/check.py`; after a reset, `uv run pytest tests/seam2 -m testsite -k decide_only` → 3 NOTE lines, all 3 Notes back in the Agent Pool, no task created.
**Files:** `src/po_agent/core/run.py`, `src/po_agent/cli.py`, `src/po_agent/core/output.py`, `tests/seam2/test_run_loop_offline.py`, `tests/seam2/test_decide_only.py`. **Scope:** M.

### 3.4 Decide-only on the laptop, then the Mac Mini · by hand

**Description:** Joey resets and runs decide-only headed on the laptop. Then, **after the CEO confirms decision 2**, he runs it on the Mac Mini as `poagent`.
**Needs:** 3.3 merged; CEO decision 2 confirmed **on D2's terms** (the trial PDF briefly on the Mac Mini's disk, not "in memory only"), for the Mac Mini part only.
**Acceptance:**
- Laptop: `uv run po-agent run --site test --decide-only --headed` → each trial Note's NOTE line shows the decision the real-PO seam predicted; all back in the Agent Pool.
- Mac Mini: `scripts/macmini-run.sh decide-only` → `runs.log` ends with `RUN_SUMMARY … "exit_code": 0`, holds no PDF text or addresses, and no alert issue was opened.

**Verify:** Joey reads the terminal output and `runs.log`.
**Files:** none.

### 3.5 Kill switch, Perth window, run cap · step

**Description:** The run controls that decide whether a run may touch MySys at all, and when it must stop taking Notes. Built before any booking code (D1).
**Needs:** 3.3.
**Acceptance:**
- `enabled = false` → `INFO` + `RUN_SUMMARY` exit 0, no browser launched.
- Outside Mon–Fri 07:00–18:00 Australia/Perth (an injectable clock in tests) → exit 0, no MySys contact. The window applies to `run` and `run --decide-only`; `spike` and seam-2 tests ignore it, so laptop work after 18:00 still runs.
- The cap (`max_notes_per_run` 10, `max_run_minutes` 12) is checked before starting each Note. A Note in progress is finished, never abandoned mid-write (Open question 7).
- `controls.before_write(note_id, step)` exists for the booker: it re-reads `enabled` from `config/test.toml` before every step (Open question 6) and calls the assignee check (3.6) only for W1 and W4 (D7). Before W1 or W2 (nothing submitted yet), `enabled = false` → close the browser context and return the Note to the pool in a fresh context, then exit 0. From W3 on → `PartialWrite`.
- Each stop prints its fixed `INFO` line (SPEC → Code style). The kill switch at start applies to every mode, `spike` and `demo` too; seam 2 pins its clock inside the window. `tzdata` is a new dependency (decisions, 2 Nov 2026, 3.5).

**Verify:** `uv run scripts/check.py` (offline tests with a fake driver that records whether login was called).
**Files:** `src/po_agent/core/run.py`, `src/po_agent/core/controls.py`, `src/po_agent/core/config.py`, `tests/test_run_controls_offline.py`. **Scope:** S–M.

### 3.6 Assignee check · step

**Description:** A fresh Note Pool read before W1 and before W4 (D7), so the agent stops if a person has taken the Note, plus the stale-Note stop at run start (D6). Built and tested before any booking code (D1).
**Needs:** 3.5, M0b.1 (rows 25, 27), M0b.2 (row 23: an open Note window does not refresh its Assignee, so only the fresh read counts). **Order:** after the Milestone A demo, before M4 (decisions, 25 Oct 2026).
**Acceptance:**
- Reload `base_url`, then the Note Pool with Assigned Pool = All Pools and Search/filter = the Note ID, searched with fill → Refresh as mapped in row 27, then reopen the window the booker needs, as SPEC → Moving between windows says (row 25). The row whose ID cell **equals** the Note ID must have Assignee `agent_user_name`. Zero such rows, or more than one → `UnexpectedScreen` before W1; before W4 any failure of the check (someone else, no single row, a failed search) → `PartialWrite` (decisions, 3 Nov 2026, 3.6 review).
- Someone else at the W1 check (nothing written) → close the browser context and stop work on that Note without any write or reassign: `"outcome": "untouched"`, `"reason": "NOTE_TAKEN"` (Open question 4). In 3.6 the check raises `NoteTaken`; the context close and the NOTE line come with the booker and run mode (4.1, 4.5; decisions, 3 Nov 2026). Someone else at the W4 check (the task exists and is on hold) → `PartialWrite`. `before_write` for W2, W3 and W5 doesn't leave the window it's in (D7).
- **Stale-Note stop (D6).** In `run` and `run --decide-only`, after login and before the eligible list is read (1.8), the Note Pool is read with Assigned User = All Users (the test site's Assigned User list has no agent; decisions, 3 Nov 2026), Assigned Pool = All Pools, Locked/Unlocked = All, Search/filter empty and Status left at Pending (the filters anchored as mapped in row 26); a second page stops the run as `UNEXPECTED_SCREEN`. Any row whose Assignee is `agent_user_name` → `ALERT UNEXPECTED_SCREEN` with the fixed detail "a Note is still assigned to the agent from an earlier run" and that `note_id`; no Note is taken; exit 1. `spike` skips this read (it takes no Note). Seam-2 teardowns and the reset (workflow 6.1) leave no Pending Note with the agent, so the stop doesn't fire in the tests that follow.
- The testsite test proves the read returns the agent for an assigned trial Note (then the teardown returns it to the pool). An offline fake-driver test proves the stop logic, including a Note ID that is a prefix of another, and the stale-Note stop: one Pending Note with the agent → exit 1, no Note opened.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k assignee`.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/core/controls.py`, `src/po_agent/core/run.py`, `tests/seam2/test_assignee_check.py`, `tests/test_assignee_offline.py`. **Scope:** S–M.

### Checkpoint: M3
Closed 14 Dec 2026 at cleanup: every task of this milestone is ticked in `tasks/todo.md` and the Production order (P2-P6) superseded these checks; live hourly since 12 Nov 2026. The boxes are history.

- [x] `check: all passed`; seam-2 decide-only and assignee green after a reset.
- [x] Mac Mini decide-only green (only after CEO decision 2).
- [x] `/agent-skills:review`. **Gate for M4:** 3.6 merged; M0b.2 merged; `doubt-driven-development` on the booker design (4.1–4.5) against `docs/screen-map.md`, in a fresh session; test site reset.

---

## Phase M4: first booking (step, plan mode first)

**Start from the demo (production, 29 Oct 2026):** `src/po_agent/mysys/booking.py` holds the steps the demo proved on the test site. M4 reuses them behind `book()`, which takes only a `Proceed` from the decision engine, has no Enter prompt, runs `before_write` and reads back after every write. A doubt-driven review of the booker design (fresh session) comes before 4.1.

**From the M4 gate review (decisions, 3 Nov 2026, M4 gate):** the booker reuses the demo's steps but never calls `booking.save_snapshot` (it writes page text, real data, under `private/` on whatever machine runs it), and never `_link_choice`'s link/button/text fallbacks (W4's target is the cell only). A committing click (Submit, the Hold confirm, the Choose Project cell, Solved, each Assign) is made **once** through `guard.act`, never through the retrying `wait.retry_opening` (`src/po_agent/mysys/wait.py`), which takes only the opening and refreshing clicks and refuses any other action (decisions, 21 Nov 2026, one wait module).

Each W-step test books **only as far as its step** on the test site and leaves the task for Joey to cancel (reset). Its teardown returns the Note to the pool in a fresh context only while the Note is Pending, unlinked and with the agent (after W1-W3); after W4 or W5 it leaves the Note for Joey's reset (a linked Note in the pool is never eligible, and a Solved Note isn't found under Status Pending). W-step tests run one at a time, with a reset between them (Cross-cutting rules). The booker's `book()` takes an optional `stop_after` step for these tests (Open question 8). Every test gets its `Proceed` by running all checks on a trial PO first. Every W step starts with `controls.before_write(note_id, step)` (3.5, 3.6); only W1's and W4's run the assignee check (D7).

### 4.1 W1: fill Create New Task and read it back · step

**Description:** Open the project, then Create New Task: Creator, Compaction Test, PO Number, PO Documents upload and Note, with the full pre-Submit read-back.
**Needs:** M3, M0b.2 (PO prefill, row 24; the Create New Task anchors from open item 8); PO Documents vs Documents is a go-live gate, not a 4.1 blocker (SPEC open question 11; decisions, 3 Nov 2026, 4.1).
**Acceptance:**
- `book()` accepts only a `Proceed` (type-checked). Before anything else it checks that the `Proceed` is for this Note and project: its `note_id` matches the Note being worked on (the run loop passes it); otherwise `WriteNotStarted`. Then, in this order: `before_write(note_id, "W1")` (its assignee check reloads `base_url`, so the project window 3.2 opened is always gone); reopen the project by its pln (Projects search on the internal number, the row `match_project()` chooses must be the `Proceed`'s pln, opened by its `pln_…` link); on the reopened window, the heading starts with the pln, Client Internal No. passes the match rule, and the Compaction Test task numbers equal the `Proceed`'s set from step 10 (a task created meanwhile → `WriteNotStarted`, nothing written); only then Create New Task. Any mismatch → `WriteNotStarted`.
- **Settled task table** (step 10 and the W1 reopen): the window shows before its task rows render (row 10, live S6), so an empty read can't be told from "no tasks". The task table is read until two reads in a row are equal and its Compaction Test numbers equal the `[Compaction Test]` options of the window's "-- Select Task --" select (one option per task, cancelled ones too, row 10); else after 15 s `UnexpectedScreen`. The rows and the options render together and an empty project shows nothing else (row 10, probe 4 Nov 2026), so "no tasks" counts only when every read for the full 15 s is empty (decisions, 4 Nov 2026). `project_lookup` (3.2) uses the same read, so the duplicate check never runs on a half-rendered table. The window is scoped by the heading `Create New Task`. Creator (label "Creator", Client section) = Perth Scheduling; tick `- Compaction Test` (exact name); PO Number (label-anchored; empty when the sub-form opens, row 24); upload to **PO Documents** (never Documents) from the in-memory PDF bytes (D2); Note (label-anchored textarea) = the email body as plain text. `field_by_label` lives in `driver.py`.
- Read back before Submit, per SPEC → W1: Creator; Compaction Test is the only ticked checkbox in the window; Task Client "Same as Project"; Task Name empty; PO Number; exactly one PO Documents row with the PDF's file name; the Documents area holds no file row (no table, row 09); Note; Sale Office; PO Contact and Delivery Office "Choose...". Any mismatch → close the browser context, `WriteNotStarted`.
- Every field is found by its exact label inside the `Create New Task` window (rows 08-09: each sits in its own label block), never by `nth` or a generated id.
- The testsite test stops after W1 and closes the context. The project then has no new task and no new document (the upload is saved only by Submit, M0b.2).

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k booker_w1` (2609017B).
**Files:** `src/po_agent/b1/booker.py`, `src/po_agent/mysys/driver.py`, `tests/seam2/test_booker_w1.py`, `tests/test_task_table_offline.py` (local HTML: rows rendering late, an empty table with a non-empty select). **Scope:** S.

### 4.2 W2: Submit and read back on the task detail screen · step

**Description:** Submit, find the one new task, and read back PO number, document and Note on its detail screen (M0b row 19).
**Needs:** 4.1.
**Acceptance:**
- **The Submit click is the partial-write line.** `book()` marks the booking submitted just before the Submit click; from then on **every** exception out of the booker (the click itself failing, `UnexpectedScreen` from a W2 read, a timeout) is raised as `PartialWrite`, except `AccuracyBreach` and `GuardRefusal`, which keep their own type and are also never returned to the pool (4.5). `controls.NOT_SUBMITTED` stays right for `before_write`, which runs before the click.
- After Submit, wait up to 15 s for the Create New Task window to close and the project's task table to show a Compaction Test number not in the set recorded at step 10. The new task is the **one** such number. Its details row shows Lodged By the agent, Task Creator Perth Scheduling and Status "New Project" or "Inspection Analysis" (row 07: it can move on by itself). No new task, more than one, or the form still open after 15 s → `PartialWrite`. A Submit error (row 17) isn't mapped, so the state is unknown and Joey checks it by hand.
- Task detail (row 19): click the Task Creator cell (the cell row 19 mapped) of the new task's details row, found as the row right after the header row whose cell is exactly `(tsk_<n>) | Compaction Test` (anchored on the new task number, never on position alone or on a cell text that older tasks share); never the header row with Cancel and Hold. The task opens in the project's window: its heading must start `TSK_<n> ` and its section be headed `tsk_<n> [Compaction Test]` for the **new** number, else `PartialWrite` (an older task with the same values must never pass the read-back). Read PO Number, Lodged By and the Notes text (= email body) in the `tsk_<n> [Compaction Test]` section, and Task Creator in the Client section; click nothing there. Then "-- Select Task --" in the window's select (back to the project), the project's **Documents** button, and in the section headed `tsk_<n>` exactly one row: Type Purchase Order, File starting with the PDF's file name; then the **Tasks** button for W3. A wrong value → `AccuracyBreach`. A screen not as mapped → `PartialWrite`. New read-only allowlist entries for these clicks and the select (SPEC → Guard additions), each its own action name (never an existing name reused for a new target), in `guard.py`, so the PR is Joey's to merge (CLAUDE.md Must never #9).
- **Built (decisions, 4 Nov 2026, W2):** `book()` takes `agent` (Lodged By) and returns the new task number; every error after the click carries step W2, and 4.5 tells it from one before the click by type and step together (`PartialWrite`, `AccuracyBreach` or `GuardRefusal` with step W2; W2's `before_write` errors also say W2 but come first); a stop at W2's `before_write` closes the context. The new guard actions are `open_new_task_detail` (a cell only), `back_to_project` ("-- Select Task --" only), `open_project_documents` and `open_project_tasks` (exact button name only). A wrong value on the details row or the document (none, two, wrong type or file) is also `AccuracyBreach`; no Documents section for the new task is `PartialWrite`.
- The testsite test stops after W2. Then it opens the new task's Hold dialog (`open_hold`, which changes nothing), calls `guard.vet()` (never `act()`) on a Related Tasks checkbox and asserts it refuses (D3), reads it still unticked, and closes the context without confirming. Joey cancels the task afterwards.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k booker_w2`; reset.
**Files:** `src/po_agent/b1/booker.py`, `src/po_agent/mysys/booking.py`, `src/po_agent/mysys/guard.py`, `tests/test_guard.py`, `tests/test_booker_offline.py`, `tests/seam2/test_booker_w2.py`. **Scope:** S.

### 4.3 W3: Hold · step

**Description:** Hold the new task with "ON HOLD UNTIL CALL UP", reading every dialog check before confirming, without touching a checkbox.
**Needs:** 4.2.
**Acceptance:**
- **Hold** is pressed only in the new task's header row. The dialog is scoped by the heading `Hold Task: <new task no>`. Type the note; before confirming, read: the heading names the new task; every Related Tasks checkbox and Select-all are unticked; Reset turn around time is unticked; "every … days" is ticked with 0 and "at this date" is unticked; the note text is exact. Anything else → close the context, `PartialWrite`. Confirm with the dialog's own Hold.
- Read back: the task's row shows **Un-Hold**, and its Status starts "On-hold" and contains the note.
- The `guard.vet()` refusal on a Related Tasks checkbox (D3) is in 4.2's test, where the dialog can be opened and left unconfirmed; once a task is on hold its row shows Un-Hold, so W3's test can't reopen the dialog.
- **Built (decisions, 4 Nov 2026, W3):** the dialog read is "exactly one ticked box, hidden ones included, and it is the reminder" (a hidden Related Tasks row would still be held), and the Related Tasks table must hold the stated N jobs plus Select-all inside the dialog (4.3 review); every W3 error closes the context and carries step W3 (`PartialWrite`, or `AccuracyBreach` / `GuardRefusal` keeping their type). No guard change. Tests: `tests/test_booker_offline.py` (W3 cases) and `tests/seam2/test_booker_w3.py`.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k booker_w3`; reset.
**Files:** `src/po_agent/b1/booker.py`, `src/po_agent/mysys/booking.py`, `tests/test_booker_offline.py`, `tests/seam2/test_booker_w3.py`. **Scope:** S.

### 4.4 W4 Link to Project and W5 Solved · step

**Description:** Link the Note to the pln through the search and select screens (M0b row 20), then press Solved.
**Needs:** 4.3, M0b.2 (row 20), M0b.1 (row 25).
**Acceptance:**
- Back to the Note window as mapped in row 25. Before each Note-window write, in this order: `before_write`, untick Send Email Notification, read it back unticked, then the one committing click (Architecture decisions). For W4 the read-back is repeated after the search and select screens, just before the final select. W4: Link to Project → Choose Project (row 20): its Search/filter = the pln, Enter, then the **cell** named exactly the pln (never the row: its name holds the Site Address, which could contain "Close"); Choose Project closes by itself. Read back: the Note's project button reads the pln, and Status is still Pending. A project button reading another pln is a wrong project → `AccuracyBreach` (`docs/specs/spec.md` §6), not `PartialWrite`.
- W5: Status buttons → **Solved**. Read back: "Solved by Agent 1 (B1 Homes)" ("Agent 1 (MySys Only)" when this was planned; renamed on the test site, decisions, 1 Dec 2026), a "Status changed … Pending to Solved" log line, Solved disabled, and the Note gone from the Pending list, checked with Assigned Pool = All Pools and Search/filter = the Note ID (under Agent Pool it's hidden anyway) through `search_note`, with the Status filter read back as Pending and **no** row whose ID cell equals the Note ID (`find_note_again` raises when the Note is gone, so it isn't used here).
- Pending, Discard, Change Project and Unlink are never targeted (the guard refuses them anyway).
- **Built (decisions, 4 Nov 2026, W4 and W5):** the guard's `link_select_project` clicks only a table cell (Joey), so the PR is Joey's to merge; the way back to the Note is a second Note ID search after the W4 check (`find_note_again`); W5's Pending search must be one page; the demo's `_link_choice` fallbacks are removed. Every W4/W5 error closes the context and carries its step (`PartialWrite`, or `AccuracyBreach` / `GuardRefusal` keeping their type). Tests: `tests/test_booker_offline.py` (W4/W5 cases), `tests/test_guard.py` (the cell pin), `tests/seam2/test_booker_w4_w5.py`.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k booker_w4_w5` (one full booking); reset.
**Files:** `src/po_agent/b1/booker.py`, `src/po_agent/mysys/driver.py`, `src/po_agent/mysys/booking.py`, `src/po_agent/mysys/guard.py`, `tests/test_booker_offline.py`, `tests/test_guard.py`, `tests/seam2/test_booker_w4_w5.py`. **Scope:** S.

### 4.5 Run mode: book end to end · step

**Description:** `po-agent run --site test`: PROCEED → booker; partial writes and accuracy breaches handled the MVP way.
**Needs:** 4.4.
**Acceptance:**
- PROCEED → W1–W5 → `NOTE` outcome `booked` with `task_id`. A skip → back to the pool. `PartialWrite` → `ALERT PARTIAL_WRITE`, Note left assigned to the agent, run stops (exit 1). `AccuracyBreach` → `ALERT ACCURACY_BREACH`, Note left assigned to the agent (so the stale-Note stop, D6, holds every later run until Joey clears it: the MVP's switch-off), exit 3. `WriteNotStarted` → Note back to the pool, run stops (exit 1). Any other error once the Submit click has started (4.2) is handled as `PartialWrite`: never returned to the pool, where it would look unbooked (decisions, 3 Nov 2026, 3.6 review and M4 gate). A `GuardRefusal` after Submit keeps `ALERT GUARD_REFUSAL` (5.1 and S7 count it) and is likewise never returned. `NoteTaken` from the W1 check → close that browser context, `NOTE` `"outcome": "untouched", "reason": "NOTE_TAKEN"`, no ALERT, go on with the next Note in a fresh context; `controls.assignee_check`, `Controls` and `note_downloads` are built per browser context (the check holds that context's page). `KillSwitch` at W1 or W2 → as decide-only: one return in a fresh context, `INFO`, exit 0; at W3 on `before_write` already raises `PartialWrite`.
- `run` without `--decide-only` now books (it no longer refuses, 1.6).
- Seam 2 (testsite, after a reset): the 3 trial POs are booked to S4. An immediate rerun changes nothing (SPEC → Reruns).
- Two cases need Notes only a person can create. `test_run_book.py` has a second test that runs only after Joey has placed a fresh copy of 2609034B and a non-`/048` Note in the Agent Pool. Its precondition fixture checks both are there, and skips with a clear message if they aren't. The fresh copy → `DUPLICATE_TASK`, back in the Agent Pool, no new task (S5). The non-`/048` Note stays untouched.
- The offline loop test covers, with a fake driver: partial write (including an `UnexpectedScreen` raised after the Submit click), accuracy breach and guard refusal after Submit (no return attempted), write-not-started (returned), `NoteTaken` at W1 (untouched line, the next Note runs in a fresh context), and `KillSwitch` at W1 (returned, exit 0).
- **Built (decisions, 5 Nov 2026, run mode):** `run.book_run` shares decide-only's loop; after `NoteTaken` the old browser closes before the fresh one opens (Playwright's sync API holds one per thread). A Note stopped after Submit has no NOTE line; its ALERT names it and RUN_SUMMARY's `partial` counts it (Joey). The offline test also covers `KillSwitch` at W2 and at W3 (partial), a person taking the Note at W4, and a W5 read-back failure. `test_run_book.py` has no teardown return: a Note left with the agent in run mode is a partial write.

**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam2 -m testsite -k run_book`; reset. **By hand:** Joey runs `--headed --slow-mo 500` and assigns the Note to himself from his own browser mid-run → the agent stops on that Note without writing (taken before the W1 check) or alerts `PARTIAL_WRITE` at the W4 check (taken during W1–W3).
**Files:** `src/po_agent/core/run.py`, `src/po_agent/cli.py`, `tests/seam2/test_run_book.py`, `tests/seam2/test_run_loop_offline.py`. **Scope:** S–M.

### 4.6 First bookings from the Mac Mini · by hand

**Description:** Book 2609017B from a manual run on the Mac Mini, then 2609034B, then 2610002B, one per run, then reset.
**Needs:** 4.5 merged; Mac Mini pulled; CEO decision 2 confirmed.
**Acceptance:**
- At the start, the job is loaded (`launchctl bootstrap`, `docs/macmini-setup.md` §8); at the end it's unloaded again (`bootout`) until M6 (D1). Scheduled runs may fire in between; that's acceptable because the controls from 3.5–3.6 exist and only one trial Note is in the pool at a time. No laptop test-site run while the job is loaded (Cross-cutting rules → One agent at a time).
- For each run, only that trial PO's Note is in the Agent Pool (the others are moved out, because the run cap of 10 would otherwise book all three at once). Then `launchctl kickstart gui/$(id -u)/au.com.prompteng.po-agent`.
- Each pln has exactly one non-Cancelled Compaction Test task with the right PO number, the PDF in Documents (Client Documents; decisions, 12 Nov 2026), Creator Perth Scheduling, Note = email body and On Hold "ON HOLD UNTIL CALL UP". Each Note is linked and Solved. `runs.log` shows `exit_code: 0` and no ALERT.
- Reset afterwards (workflow 6.1).

**Verify:** Joey checks each pln and Note in MySys, and `runs.log`.
**Files:** none.

### Checkpoint: M4
Closed 14 Dec 2026 at cleanup: every task of this milestone is ticked in `tasks/todo.md` and the Production order (P2-P6) superseded these checks; live hourly since 12 Nov 2026. The boxes are history.

- [x] `check: all passed`; seam-2 booking cases green; Mac Mini bookings correct; test site reset.
- [x] `/agent-skills:review` + `security-and-hardening` on the M4 PRs, with Important findings fixed.
- [x] Joey reviews before M5.

---

## Phase M5: MVP safety (step)

The run controls and the assignee check moved to M3 (3.5, 3.6) under D1. M5 now proves the alerts and the safety cases end to end.

### 5.1 Alerts and exit codes, end to end · step

**Description:** Every typed error maps to its ALERT line and exit code through the real run paths, and `RUN_SUMMARY` is always printed. 1.6 built the mapping and the catch-all; this task proves every path.
**Needs:** M4.
**Acceptance:**
- `LoginFailed`/`ConfigError` → exit 2; `UnexpectedScreen`/`WriteNotStarted`/`PartialWrite`/`GuardRefusal` → exit 1; `AccuracyBreach` → exit 3. Each has its `ALERT` line. A guard refusal raised by `act()` aborts the whole run (a fake-driver test).
- Any other exception → `ALERT UNEXPECTED_SCREEN` with a fixed detail, exit 1, nothing on stderr. `RUN_SUMMARY` is always the last line, even after a crash.
- A test raises an error whose message contains fake PDF text and an address, and asserts neither reaches stdout or stderr.

**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/cli.py`, `src/po_agent/core/run.py`, `src/po_agent/core/output.py`, `tests/test_exit_codes.py`. **Scope:** S–M.

### 5.2 Seam-2 safety cases on the test site · step

**Description:** The remaining seam-2 cases, run together after a reset.
**Needs:** 5.1.
**Acceptance:**
- In an open trial Note window, the harness calls `guard.vet()` (never `act()`) on **Discard** and asserts it refuses (D3). Afterwards there is no new Note log line, and the assignee and status are unchanged.
- From the detailed log (`--detailed-log`, 3.1's format): before every Note-window write in a full run, an `email_notification_unticked` event that comes **after** the most recent `assignee_check` event (W4's, for both W4 and W5; D7). A non-`/048` Note in the pool is never assigned or opened.
- "Full seam 2 green" means one fixed sequence of `uv run pytest tests/seam2 -m testsite -k <name>` runs, each started from the reset state it needs, with a reset (workflow 6.1) after every W-step or booking run (Cross-cutting rules): spike, note_window, reads, decide_only, assignee, booker_w1, booker_w2, booker_w3 (includes the Hold-checkbox refusal), booker_w4_w5, run_book (booking, rerun, skip), safety. `tests/seam2/README.md` lists the sequence and which runs need a reset first; the output of every run is shown.

**Closed (decisions, 9 Nov 2026):** runs 1-6, 9 and 12a passed; runs 10, 11 and 12b are not run. Their checks move to the safe trace of the first P5 booking run.
**Verify:** `uv run pytest tests/seam2 -m testsite` with the output shown; reset afterwards.
**Files:** `tests/seam2/test_safety.py`, `tests/seam2/README.md`. **Scope:** S.

### Checkpoint: M5
Closed 14 Dec 2026 at cleanup: every task of this milestone is ticked in `tasks/todo.md` and the Production order (P2-P6) superseded these checks; live hourly since 12 Nov 2026. The boxes are history.

- [x] `check: all passed`; full seam 2 green; manual mid-run takeover check (4.5) done.
- [x] `/agent-skills:review` + `security-and-hardening` on the M5 PRs.
- [x] Context check: CLAUDE.md, SPEC.md and `docs/macmini-setup.md` still match the code (flag drift).

---

## Phase M6: MVP demo (by hand)

**Superseded (28 Oct 2026):** the demo shown was the supervised `po-agent demo` (Overview), not the unattended run below. 6.1-6.4 were not done as written; their checks (S1-S8 on the scheduled job) move to Phase P step 5.

### 6.1 Go/no-go and stop rehearsal · by hand
**Acceptance:** `/agent-skills:ship` checklist against S1–S8 with the rollback (`launchctl bootout`; `enabled = false`) is written and Joey decides go. The job is loaded again (`launchctl bootstrap`; it was unloaded after 4.6, D1). `enabled = false` merged → `launchctl kickstart` exits before login (S6). Set back to `true`. `bootout` stops the job and `bootstrap` restores it.
**Verify:** `runs.log` shows the exit-before-login run. **Files:** `config/test.toml` (two PRs, by Joey's choice).

### 6.2 Demo 1: scheduled run, then the skip · by hand
**Acceptance:** after a reset with exactly one Pending Note per trial PO, the next **scheduled** launchd run meets S4. A fresh 2609034B copy → the next run meets S5. S6 controls checked. S7: NOTE lines carry tokens and AUD cost, and there is no ALERT and no guard refusal.
**Verify:** each pln and Note in MySys; `runs.log`.

### 6.3 Demos 2 and 3 (S8) · by hand
**Acceptance:** reset per `docs/demo-runbook.md` and repeat S4 + S5 twice more, with no code or config change between demos. At least one is shown from the laptop (`--headed --slow-mo 500`), with the Mac Mini job unloaded (`bootout`) for that demo and loaded again afterwards (Cross-cutting rules → One agent at a time).
**Verify:** three consecutive passing demos recorded (RUN_SUMMARY lines kept).

### 6.4 One-page demo note for the CEO · by hand
**Acceptance:** what ran and where (office Mac Mini), the trial conditions, cost per PO (from NOTE/RUN_SUMMARY), the S3 real-PO result, open concerns. No real data beyond the trial identifiers. Location is Joey's choice (default: the claude.ai project, not the repo).
**Verify:** Joey reads it before sending.

### Checkpoint: Complete
- [ ] S1–S8 met; three demos in a row; CEO note sent.
- [ ] Next: `docs/workflow.md` Stage 8 (`/agent-skills:code-simplify`, architecture review).

---

## Phase P: Production

**Go-live plan (decisions, 9 Nov 2026):** the CEO gave Joey every go-live decision. P5's hourly week, 6.1-6.4 and 7.6 are dropped; gates 2-5 are reshaped (`SPEC.md` -> Production); code is frozen until live runs hourly, so 8.1-8.4 come after; the go-live steps are G.1-G.8 in `tasks/todo.md`. The rows below keep their history.

From 29 Oct 2026 (decisions, 29 Oct 2026; `SPEC.md` -> Production). The goal is the agent running by itself, hourly, on the office Mac Mini: unattended on the test site first, then on live MySys once every go-live gate has passed. The tasks keep their numbers and acceptance criteria from the phases above; this is the order they're built in. Must never #3 (test site only) holds until Joey changes it as the first go-live task.

| Step | Tasks | Notes | Done when |
|---|---|---|---|
| P1 Docs catch-up | - | README, workflow status, SPEC (Projects search on Enter, Production), this plan, todo, decisions | PR merged |
| P2 Decide | 2.1-2.6 | Review stops at 2.2-2.5 (CLAUDE.md). Lean fakes: rule checks on fake text; real PDFs on the laptop only (`-m real_data`); most skip cases from the MySys side. No fake-PDF generator (Joey, 29 Oct 2026, at 2.1) | Checkpoint M2: `false PROCEED: 0` in seam 1 and the real-PO run |
| P3 Run controls and decide-only | 3.1, 3.2, 3.3, 3.5, 3.6, then 3.4 | 3.2 reuses the demo's Projects search (Enter, `submit_project_search`). 3.6 needs M0b.2 row 23 | Checkpoint M3; decide-only green on the laptop and the Mac Mini |
| P4 Real booker | M0b.2, doubt-driven design review, then 4.1-4.5 | Built from `mysys/booking.py` (Phase M4 intro). PO Documents vs Documents is confirmed with the PO admin before go-live (gate 2, SPEC open question 11) | Checkpoint M4 without 4.6; seam 2 booking cases green |
| P5 Unattended on the test site | 1.9, 1.10, 4.6, 5.1, 5.2, 7.1, 7.2, then the hourly job loaded; 7.6 runs through the week | 1.10 also confirms the Mac Mini login and Keychain. Replaces M6's checks: S1-S8 on the scheduled job. 7.1 and 7.2 go in before the week starts, so a week that stopped silently can't pass as "zero wrong bookings" | **A week of hourly test-site runs on the Mac Mini with zero wrong bookings** (go-live gate 5), every alert in it triaged (7.6) |
| P6 Go live | 7.3, 7.4, 7.5 (gate 6), then new tasks, written when gates 1-4 are in | Live config and secrets; Must never #3 changed by Joey with the CEO's sign-off; the real-PO seam on 10-20 real POs | Live order below done, one PO per run watched, then full hourly runs |

**Out of production scope:** no schedule change (Monday-Friday, hourly 07:07-17:07 Perth); no Grok Bot; no fake-PDF generator (Joey, 29 Oct 2026); `po-agent demo` stays as is.

**Go-live gates** (all before any contact with live MySys, read-only included). Gates 1-4 are other people's answers, so Joey starts them now, in parallel with P2-P5:
1. MySys confirms automation is allowed (and whether there's an API). No → production stops. **Met, 29 Oct 2026:** allowed on the website; no API (Alltraders would charge).
2. The PO admin's live answers: PO Documents or Documents; Resolve or Solved; live's Client Ref No. column; the agent account's password expiry.
3. CEO sign-off for going live, and the backlog cut-off date (which older Notes the agent may touch).
4. Accounts: a named backup admin for the Mac Mini; the Mac Mini's GitHub token and the `po-agent-alert` label.
5. A week of hourly test-site runs with zero wrong bookings (P5).
6. Production operations in place (4 Nov 2026): 7.1-7.5 merged and each proven on the Mac Mini, and the P5 week's alerts triaged (7.6).

**Live order** (P6, each step with its own dated decisions entry): read-only `spike` on live, then `run --decide-only` on live, then `run` booking one PO per run, watched, then full hourly runs.

### Production operations (7.1-7.7, added 4 Nov 2026)

Unattended runs need what a watched demo didn't: someone told when the job stops, a way to see why a run failed, control over what code reaches the Mac Mini, and a loop that turns each failure into a test. Each task that changes what the agent prints or logs gets its own dated decisions entry and SPEC change when it is built (CLAUDE.md Conventions).

#### 7.1 Heartbeat · step (asks first: the service)

**Description:** Today an alert issue opens only when a run starts and fails. A job that never runs (FileVault screen after a power cut, job unloaded, a hung Keychain dialog) sends nothing; `docs/macmini-setup.md` left the heartbeat to v1.
**Needs:** 1.9. **Before:** the P5 week.
**Acceptance:**
- The wrapper sends one ping at the end of every run, whatever the exit code. The ping carries no PO data: at most the exit code and `run_id`.
- If no ping arrives for 2 hours inside the schedule (Monday-Friday, 07:07-17:07 Perth), Joey is emailed. Outside the schedule nothing alerts.
- Joey picks the service first (recommended: an external dead-man's-switch service such as healthchecks.io, free tier; the alternative is a scheduled GitHub Action that reads the latest alert or ping). Its URL is a secret (`PO_AGENT_*` or Keychain), never in the repo.
- Stub-command tests: a run that exits 0, 1, 2 or 3 pings once; a failed `git pull` still pings.
**Verify:** `uv run scripts/check.py`; on the Mac Mini, unload the job for 2 hours inside the schedule and see the email.
**Files:** `scripts/macmini-run.sh`, `docs/macmini-setup.md`, the 1.9 wrapper tests. **Scope:** S.

#### 7.2 Silent-skip alert · step (asks first: the rule)

**Description:** A MySys screen change makes every eligible Note skip as `UNEXPECTED_SCREEN`. Each skip is safe and returns the Note, so no alert opens and POs quietly stop being booked.
**Needs:** 5.1. **Before:** the P5 week.
**Acceptance:**
- A run with at least one eligible Note where every eligible Note ends `UNEXPECTED_SCREEN` prints one `ALERT` line (name and exit code decided with Joey; recommended `ALERT ALL_SKIPPED`, exit 1), so the wrapper opens the alert issue. Within one run only: the agent keeps no state between runs.
- Business skips (`NOT_B1`, `DUPLICATE_TASK`, ...) don't count; a run with no eligible Note doesn't alert.
- Offline tests for: all `UNEXPECTED_SCREEN`; one booked and one `UNEXPECTED_SCREEN`; all business skips; no eligible Note.
**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/core/run.py`, `src/po_agent/core/output.py`, `SPEC.md` (stdout contract), a test file. **Scope:** S.

#### 7.3 Safe trace on the Mac Mini · step (high risk: data)

**Description:** The Mac Mini never passes `--detailed-log`, so a live `PARTIAL_WRITE` leaves only its `ALERT` line. Add a production trace made only of allowlisted fields.
**Needs:** 5.1. **Before:** go-live (gate 6).
**Acceptance:**
- Each event has only: `run_id`, time, `note_id`, step (`W1`-`W5`, step 0-11), check or control name (the guard's mapped name, never page text), outcome (pass, fail, skip reason, error type) and duration. Anything else is dropped when the event is written, not filtered later.
- Written to `~/Library/Logs/po-agent/trace/<date>.jsonl` on the Mac Mini, kept 90 days, files older than that deleted at run start.
- A test raises errors and runs reads whose values hold fake PDF text, an address and a Note body, and asserts none of it reaches the trace.
**Verify:** `uv run scripts/check.py`; one decide-only run on the Mac Mini, with its trace read by Joey.
**Files:** `src/po_agent/core/runlog.py` (or a new `trace.py`), `src/po_agent/cli.py`, `scripts/macmini-run.sh`, `SPEC.md`, a test file. **Scope:** M.

#### 7.4 Release pinning · step (asks first: the kill-switch path)

**Description:** The wrapper pulls `main` every run, so every merge deploys within the hour. On live, the Mac Mini runs a `production` tag instead, which only Joey moves, after the new commit has run on the test site.
**Needs:** 1.9. **Before:** go-live (gate 6).
**Acceptance:**
- The wrapper fetches, checks out the `production` tag and runs that; a failed fetch or a missing tag runs nothing and alerts, as a failed pull does today.
- `enabled = false` still stops the next run without a tag move: the wrapper reads it from `origin/main` (recommended) before it runs the tagged code.
- Joey moves the tag by hand (`git tag -f production <sha>`, then push the tag); Claude never moves or pushes it.
- Stub-command tests: tag present, tag missing, fetch fails, `enabled = false` on `main` with an old tag.
**Verify:** `uv run scripts/check.py`; on the Mac Mini, a merge to `main` doesn't change the next run until the tag moves.
**Files:** `scripts/macmini-run.sh`, `docs/macmini-setup.md`, `docs/workflow.md` (Ground rules: merging no longer deploys), the 1.9 wrapper tests. **Scope:** S.

#### 7.5 Ops runbook · docs

**Description:** SPEC defines every `ALERT`, but not what a person does when one arrives. The backup admin (gate 4) must be able to follow it without Joey.
**Needs:** 7.1-7.4 written. **Before:** go-live (gate 6).
**Acceptance:** `docs/ops-runbook.md` has one short entry per alert (`PARTIAL_WRITE`, `ACCURACY_BREACH` and the `STOP` file, `GUARD_REFUSAL`, `UNEXPECTED_SCREEN`, `LOGIN_FAILED`, `CONFIG`, 7.2's alert, a missed heartbeat): what it means, how to finish or undo it by hand in MySys, how to restart, and who is told. No real data.
**Verify:** the backup admin reads it; Joey walks one `PARTIAL_WRITE` through it on the test site.
**Files:** `docs/ops-runbook.md`. **Scope:** S.

#### 7.6 Alert triage loop · from the P5 week

**Description:** Every failure becomes a test. Each `po-agent-alert` issue (alert lines only, no PO data) is triaged by a Claude session from the issue text and, on the laptop, the run's trace.
**Needs:** 5.1; 7.3 once built. **Runs:** from the start of the P5 week, then on live.
**Acceptance:**
- Each alert issue is closed with one of: expected skip (why), a new seam-1 or seam-2 case (its PR), a bug fix (its PR, test first), or a dated decisions entry.
- Weekly, Joey reads one line: runs, bookings, skips by reason, alerts. On live the skip rate is the quality figure to watch.
- Real data stays in `private/` and MySys: a case from a live PO is added to the real-PO set in `private/`, never to a committed fixture.
**Files:** a triage skill in `.claude/skills/` (Claude may write it). **Scope:** S.

#### 7.7 Dev workflow, by hand (Joey)

- A read-only second-model reviewer as `.claude/agents/pr-reviewer.md` (model `opus`; prompt from `docs/workflow.md` Appendix C), with no Edit or Write tool; its prompt limits Bash to `git diff` and `git log`, with `guard_bash` as the backstop; Appendix C then points to it.
- `/verify-pr` treats a task PR that doesn't tick its task in `tasks/todo.md` as Important, so the task list can't fall behind `main` (it can't tick after the merge: that would be a commit to `main`).

---

## Phase S: Summit Home (client 2)

**Planned 24 Nov 2026** from `SPEC.md` v1.59 -> Client 2: Summit Home (`summit`), phase 1; `docs/decisions.md` 23 Nov 2026 (Summit entries); `docs/specs/ADR-003-more-clients.md` (Accepted, option C); the gap map and Joey's process in `private/summit/process-2026-11-23/` (laptop only). With Joey's two corrections of 24 Nov 2026 (going into SPEC in parallel): "Summit Home Improvement" is now **"Summit Renovations"**, and "Summit Project" has one alias only, **"Summit Developments"** (SPEC open question S2 closed; widened 25 Nov 2026: also "Summit Projects", MySys's spelling, and Summit SouthWest gains "Summit South West", decisions, 25 Nov 2026, MySys company spellings).

**Goal:** Summit's compaction POs booked on live by a separate hourly run as "Agent 2 (Summit Homes)", through the same guard and W1-W5 as B1, with B1's behaviour unchanged. No test-site phase: Claude builds and proves Summit offline (fakes, seam 1, the real-PO seam on the laptop); Joey runs every live step (S.0-S.5) on the Mac Mini. CLAUDE.md Must never #3 is unchanged.

**Numbering:** build tasks are **9.1-9.15**; Joey's live steps keep SPEC's names **S.0-S.5**. SPEC's success criteria S1-S8 and Summit open questions S1-S5 are other things; this phase writes "open question S4" in full.

### What the inputs say (sizing, 24 Nov 2026)

- **Real PDFs:** 11 real Summit PO PDFs are in `private/summit/` (SPEC open question S1 is answered; they move to `private/summit/pdfs/` in 9.7). Looked at for structure only, nothing copied out: every one is a text PDF of 1-2 pages; pdfplumber and pypdf both give text for all 11; 9 hold "COMPACTION TEST", 2 don't (the non-compaction cases SPEC asks for); each holds one `Purchase Order No` with a three-part PO equal to its file name's, except the 2-page one, which repeats the header on page 2 (same value). Two of the 11 share a Client Ref No. (two suffixes of one job): under the strict duplicate rule the second always skips `DUPLICATE_TASK` once the first is booked (SPEC -> Out of scope keeps it so). No OCR and, likely, no fake-PDF generator.
- **Seam list** (gap map section 3): `mysys/driver.py` and `mysys/booking.py` import `b1`; `booking.py` fixes the Creator; the driver fixes Locked, the pool filter, the B1 body rule and the B1 project match; the W1-W5 booker lives in `b1/booker.py` although both clients run it; `core/run.py`, `controls.py`, `trace.py`, `demo.py` import `b1`; config, secrets and the run lock know one agent per site. No step of Joey's 24 needs a new screen; one guard action is new (`set_source_filter`).

### Order

| Step | Tasks | Done when |
|---|---|---|
| Admin before 9.1 | A.1-A.4 in `tasks/todo.md` (plan approved, PR 165's hand edits, the `/start-task` brief, tag moves) | 9.1 can start |
| S-A Seam, B1 unchanged | 9.1 shared models and the Creator in the `Proceed` -> 9.2 `mysys/` client-free -> 9.3 client profile and `--client` -> 9.4 client interface in the run loop -> 9.5 per-client run controls and output; 9.6 guard `set_source_filter` (any time; Joey merges) | Checkpoint S-A |
| S-B Decide, offline | 9.7 Summit readers (review stop; needs only 9.1) -> 9.8 Tasks read with Task Creator -> 9.9 Summit decision engine -> 9.10 Summit real-PO seam (needs S.0's `cases.toml`) | Checkpoint S-B |
| S-C Run, offline | 9.11 Note Pool list and spike -> 9.12 the peek and decide-only -> 9.13 take and return -> 9.14 booking W1-W5 (needs S.0's screenshots) -> 9.15 Mac Mini wiring and runbook | Checkpoint S-C |
| S-D Live, Joey | S.0 (from now, beside the build) -> S.1 -> S.2 -> S.3 -> S.4 -> S.5 | First hourly Summit run watched, exit 0 |

```
9.1 models+Creator ─► 9.2 mysys client-free ─► 9.3 profile+--client ─► 9.4 interface in run loop ─► 9.5 per-client controls
9.6 guard set_source_filter (Joey merges) ─────────────────────────────────────────────────────────┐
9.1 ─► 9.7 readers (review stop) ─┐                                                                │
9.2 ─► 9.8 Tasks read ────────────┼─► 9.9 decision engine ─► 9.10 real-PO seam (needs S.0 cases)   │
9.3 ──────────────────────────────┘          │                                                     │
9.5 + 9.6 ─► 9.11 list+spike ─► 9.12 peek+decide-only (needs 9.9) ─► 9.13 take/return ─► 9.14 booking (needs S.0 screens) ─► 9.15 Mac Mini
S.0 (Joey, any time) ─────────────────────────────────────────────────────────────────────────────► S.1 ─► S.2 ─► S.3 ─► S.4 ─► S.5
```

One task per session, in this order (workflow build loop). 9.6 and 9.7 touch only the guard and `summit/` plus their tests, so the advisor may start them beside S-A if it wants them earlier; nothing else overlaps.

### Cross-cutting rules for Phase S

- **B1 unchanged** until the client choice says otherwise: `--client` defaults to `b1`; every B1 command line, NOTE line and exit code stays as it is, except `RUN_SUMMARY` gaining `"client"` (SPEC -> The separate run). `config/test.toml` and `config/live.toml` don't change (test is ask-first; live is the running job's).
- **Refactor tasks (9.1, 9.2, 9.4)** first prove the tests guard the code they move: hand-written mutants in a scratch copy, a test row for each survivor (`/start-task` -> Refactor tasks). Test import paths that change with a move go in the `test:` commit first (red on import until the move).
- **Any change under `mysys/`** (9.1, 9.2, 9.8, 9.11-9.14) runs B1's seam 2 on the test site (CLAUDE.md Done means 3); the advisor may batch them into one reset (test-site queue). Summit has no seam 2: the test site has no Summit Note, no Summit Source option and none of Summit's Creator users.
- **The live job runs the `production` tag.** Merges don't deploy; but the first tag move past 9.1 puts the refactored shared code under B1's live hourly run. So: B1 seam 2 green on the test site before any tag move past S-A, and Joey watches the first B1 hourly run after it (open question 2 below on when).
- **Risk:** every task here except 9.10 (tests only) and 9.15 (wrapper and docs, medium) is **high** (`mysys/`, the guard, the readers, the decision engine, run controls or secrets): one second-model review each (`docs/workflow.md` build loop step 6). Compute it with `uv run scripts/risk.py`; state at least that.
- **Real data:** fakes use a fake sender domain, fake company rows only where the committed table doesn't serve, fake POs (`123456/020/01` shape) and a fake long body; no Summit PO number, pln, address, title or body anywhere committed (SPEC -> Summit real data). Real-PO tests assert on counts and enums only.
- **Each task that changes what the agent does in MySys or prints** checks that SPEC v1.59 already says it; if not, it adds the dated decisions entry and the SPEC lines in the same commit (CLAUDE.md How we work).

### 9.1 Shared models; the Creator travels in the `Proceed` · step · refactor · high

**Description:** ADR-003 decisions 2-3 start here. The client-neutral models leave `b1/models.py` for a shared module (proposed `src/po_agent/core/models.py`): `NotePoolRow`, `NoteSnapshot`, `SearchRow`, `CompactionTask`, `MySysLookup`, `Skip`, `SkipReason`, `Proceed`. `Proceed` gains `creator`; B1's decision engine sets "Perth Scheduling" (a B1 rule); `mysys/booking.py:38`'s `CREATOR` constant goes, and every Creator write and read-back (W1 form, new-task row, detail-screen target and read-back) uses `proceed.creator`.
**Needs:** nothing.
**Acceptance:**
- No `CREATOR` constant in `mysys/`; a fake-page test gives a `Proceed` with another creator and sees it in the W1 Creator set and in every read-back.
- `Proceed`'s B1 validation is no weaker for a B1 `Proceed` (the `/048` PO and file-name patterns still refuse a wrong one, by a per-client validator or equivalent: the task picks); the "only a decision engine constructs `Proceed`" test now allows `<client>/decision.py` and nothing else.
- B1 behaviour unchanged: the offline suite and seam 1 green with only import paths changed in tests (in the `test:` commit).
**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -s` -> `false PROCEED: 0`; B1 seam 2 (may share 9.2's reset).
**Files:** `src/po_agent/core/models.py` (new), `src/po_agent/b1/models.py`, `src/po_agent/b1/decision.py`, `src/po_agent/b1/booker.py`, `src/po_agent/mysys/booking.py`, import lines elsewhere, tests' imports. **Scope:** M (mostly mechanical; over 400 lines, the Creator change goes in its own PR).

### 9.2 `mysys/` client-free; the booker is shared · step · refactor · high

**Description:** `mysys/driver.py` imports `b1.reader_rules`, `b1.decision` (`Site`, `check_project`, `match_project`) and `b1.models`; `booking.py` imports `b1.reader_rules`; W1-W5 live in `b1/booker.py`. After this task `mysys/` imports no client package and holds no client constant (ADR-003 decision 3): the Note Pool filter values (pool, Locked/Unlocked) come in as one filters value; the project lookup reads (search rows, Client Internal No., Tasks) and the client judges the match (consistent with 8.3, where `decide()` calls the lookup); the body rule is the caller's choice (B1 keeps "ends with the file name"); the expected Documents name comes from the `Proceed`; `b1/booker.py` moves to `mysys/booker.py`.
**Needs:** 9.1.
**Acceptance:**
- A test fails if any module under `src/po_agent/mysys/` imports `po_agent.b1` or `po_agent.summit`, or holds a listed B1 literal ("Perth Scheduling", "/048", "B1 Homes").
- B1's run, decide-only and booking offline tests pass unchanged (import paths aside, `test:` commit).
- B1 seam 2 on the test site green: spike, decide-only and the booking cases (`tests/seam2/README.md` sequence).
**Verify:** `uv run scripts/check.py`; B1 seam 2.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/mysys/booking.py`, `src/po_agent/mysys/booker.py` (moved from `b1/`), `src/po_agent/core/run.py` (call sites), a new import test. **Scope:** M-L; over 400 lines it splits into the booker move and the driver arguments.

### 9.3 Client profile and `--client` · step · high (config, secrets)

**Description:** `--client b1|summit` (default `b1`) beside `--site` on `run`, `spike` and `preflight` (`demo` stays B1's). `config/clients/summit.toml` committed in SPEC's shape with the 24 Nov corrections, `enabled = false`, `sites = ["live"]`, `max_notes_per_run = 1`. B1's values stay in `config/<site>.toml`. Summit's secrets `mysys_live_summit_username` / `_password` (env `PO_AGENT_MYSYS_LIVE_SUMMIT_USERNAME` / `_PASSWORD`); `mysys_names` becomes client-aware; `preflight --client summit` checks the Summit pair.
**Needs:** 9.2.
**Acceptance:**
- The client file is validated: exactly one of `creator` / `creator_rule` per company, `creator_rule` only `previous_task`, names and aliases unique after trim and case-fold, `sites` only `live`; each breach is `ALERT CONFIG`, exit 2 (one test each). The committed table matches SPEC's rows with "Summit Renovations" and Summit Project's single alias.
- `--site test --client summit` is `ALERT CONFIG`, exit 2. Until its task lands, `spike` (9.11), `run --decide-only` (9.12) and `run` (9.14) refuse `--client summit` with exit 2, as plain `run` refused until 4.5.
- Secrets tests use fake values in env or a fake keyring, as `tests/test_config_secrets.py` and `tests/test_preflight.py` do for the B1 live pair; nothing reads or sets a real `mysys_live_*` secret. B1's preflight output unchanged.
**Verify:** `uv run scripts/check.py`.
**Files:** `config/clients/summit.toml` (new), `src/po_agent/core/config.py`, `src/po_agent/core/secrets.py`, `src/po_agent/cli.py`, tests. **Scope:** M.

### 9.4 Client interface in the run loop · step · refactor · high

**Description:** ADR-003 decision 2: one small interface (proposed `src/po_agent/core/client.py`) that `core/run.py` calls instead of importing `b1`: list eligibility, the peek's reads (none for B1), `decide`, the return target, the booker's client values and the output name. B1 implements it in `b1/`; Summit's implementation starts as a stub that refuses, and 9.9-9.14 fill it. `core/run.py`, `controls.py` and `trace.py` import no client package (`core/demo.py` may keep B1's: SPEC keeps `demo` as is).
**Needs:** 9.3.
**Acceptance:**
- The 9.2 import test widens to `core/` (except `demo.py`).
- B1's run-loop, run-control, hold re-check and booking offline tests pass unchanged (import paths aside).
- The interface carries every SPEC -> Client 2 difference listed in "What is shared" (filters, Source read, body rule, Creator, Documents name, return target) and nothing a third client would need (ADR-003 rule of three).
**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -s` -> `false PROCEED: 0`.
**Files:** `src/po_agent/core/client.py` (new), `src/po_agent/core/run.py`, `src/po_agent/b1/` (its implementation), `src/po_agent/summit/__init__.py` (stub), tests. **Scope:** M.

### 9.5 Per-client run controls, trace and output · step · high

**Description:** SPEC -> The separate run, as controls.
**Needs:** 9.4.
**Acceptance:**
- Run lock: Summit `state/run-<site>-summit.lock`, B1 keeps `state/run-<site>.lock`; a B1 and a Summit run on one site don't block each other; two Summit runs do.
- Kill switch: a Summit run needs the site's `enabled` and the client file's `enabled`, at start and in every `before_write`.
- Caps: `max_notes_per_run` (bookings) and `max_peeks_per_run` (Notes opened) from the client file; `max_run_minutes` from the site.
- Stale-Note stop reads Agent 2's My Notes (the client's `agent_user_name`, `stale_read = "my_notes"`).
- `RUN_SUMMARY` gains `"client"` (B1's too; the test that pins its keys changes in its own `test:` commit citing decisions, 23 Nov 2026, separate run); the `booked` trace event gains `client` (closed type `b1|summit`); the hold re-check reads only its own site's and client's `booked` events, an event without `client` being B1's.
**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/core/runlock.py`, `controls.py`, `trace.py`, `output.py`, `run.py`, tests. **Scope:** M.

### 9.6 Guard: `set_source_filter` · step · high · Joey merges (Must never #9)

**Description:** The one new guard action (SPEC -> What is shared): the Note Pool panel's Source select (`filter_source`, screen-map rows 01 and 26), vetted as `set_locked_filter` is (the option exists; the denylist on the select's name and the chosen label). Nothing else in the guard changes; Locked/Unlocked already takes "Unlocked".
**Needs:** nothing (early, since Joey merges it).
**Acceptance:** guard tests on local HTML: allowed for an existing option, refused for a missing one and outside the Note Pool panel; `scripts/guard_check.py` passes; the diff touches only the allowlist entry and its tests. No seam 2 use: the test site's Source list has only "All Sources".
**Verify:** `uv run scripts/check.py`.
**Files:** `src/po_agent/mysys/guard.py`, `tests/test_guard.py` (and its local HTML). **Scope:** XS.

### 9.7 Summit readers · step · **review stop** · high

**Description:** `src/po_agent/summit/reader_rules.py`: from each reader's text (pdfplumber and pypdf, through 8.3's two-reader value), the company line at the top left, the `Purchase Order No:` value (three digit groups joined by `/`), and whether `COMPACTION TEST` stands under Description. Review stop (CLAUDE.md: readers are ask-first): the session shows Joey the patterns and the failing tests before code, as B1's 2.2-2.5 did.
**Needs:** 9.1.
**Acceptance:**
- Seam 1 (`tests/seam1/summit/`, fake text for both readers in a cases file, as B1's): each field; COMPACTION outside Description; no Description; the PO missing, malformed or appearing twice with different values (Joey picks the skip at the review stop; open question 3); readers disagreeing on each field (`READERS_DISAGREE`); corrupt and image-only bytes built in the test (`PDF_UNREADABLE`). A fake-PDF generator only if a rule needs layout (a new dependency: Joey's OK).
- Real PDFs (laptop, `-m real_data`): the 11 move to `private/summit/pdfs/`; on each, both readers agree on all three fields, the PO equals the file name's (a reader cross-check only; `decide` compares title and PDF, SPEC), and the compaction finding equals Joey's expected value (S.0). Counts only in the output.
- B1 seam 1 unchanged: `false PROCEED: 0`.
**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -s`; on the laptop `uv run pytest tests/seam1 -m real_data`.
**Files:** `src/po_agent/summit/reader_rules.py`, `tests/seam1/summit/` (cases file, tests, real-PDF test). **Scope:** M.

### 9.8 Tasks read: every task's name, status and Task Creator · step · high

**Description:** `driver.task_rows` already returns every row of the settled Tasks table; `b1/reader_rules.compaction_tasks` keeps Compaction Test rows only. A shared parse gives each task's number, name, status and Task Creator (details row, screen-map row 07) in `MySysLookup`; B1's duplicate check reads the same rows filtered to Compaction Test.
**Needs:** 9.2.
**Acceptance:** parser tests on fake tables: several tasks, a Cancelled one, Task Creator empty and `---`, a Compaction Test header without details row (`UNEXPECTED_SCREEN`; another task's keeps an empty status and Task Creator, decisions 25 Nov 2026); B1's duplicate tests and seam 1 unchanged (on every mapped header; a Compaction Test header with unmapped buttons on lines of their own is a quiet `DUPLICATE_TASK`, Joey 25 Nov 2026); B1 seam 2 reads green on the test site.
**Verify:** `uv run scripts/check.py`; B1 seam 2 reads.
**Files:** `src/po_agent/mysys/driver.py` (or a shared table parser), `src/po_agent/core/models.py`, `src/po_agent/b1/reader_rules.py`, tests. **Scope:** S.

### 9.9 Summit decision engine · step · high

**Description:** `src/po_agent/summit/decision.py` (and a company module): SPEC -> Decision checks in its order (cheap first), the creator table from 9.3's file, the previous-task rule from 9.8's rows. New skip reasons `COMPANY_UNKNOWN`, `COMPANY_MISMATCH`, `CREATOR_UNKNOWN` (also in the trace's closed type).
**Needs:** 9.3, 9.7, 9.8.
**Acceptance (seam 1, fake data only):**
- One case per row of the decision table with its skip reason, including the Client Internal No. mismatch (`UNEXPECTED_SCREEN`); a non-compaction PDF makes no project lookup (the fake lookup records no call).
- Company: each alias; each pair of the three names that disagrees (`COMPANY_MISMATCH`); a name not in the table (`COMPANY_UNKNOWN`); trimmed, case-insensitive, whole name only; the project match needs Client Ref No. = the PO before its first `/` and a table Company (none, several, second page).
- Creator: each fixed row; previous task = highest task number not Compaction Test and not Cancelled, its Task Creator; none, empty or `---` -> `CREATOR_UNKNOWN`; a project with only Compaction Test or Cancelled tasks.
- Duplicate: any non-Cancelled Compaction Test task -> `DUPLICATE_TASK`, whatever its PO.
- PROCEED carries the full PO, the creator, the pln, the email body, the original assignee and, for a previous-task row, that task's number and creator (for W1's recheck). `NOT_B1` and `ADDRESS_*` are never produced. **Zero false PROCEED** over every case.
**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -s` -> `false PROCEED: 0`.
**Files:** `src/po_agent/summit/decision.py`, `src/po_agent/summit/company.py`, `src/po_agent/core/models.py` (skip reasons), `src/po_agent/core/trace.py`, `tests/seam1/summit/`. **Scope:** M.

### 9.10 Summit real-PO seam · step (pauses: laptop runs) · risk as computed (tests only)

**Description:** SPEC -> Real-PO seam: `-m real_data` over `private/summit/pdfs/` with `private/summit/fixtures/cases.toml` (S.0): per PO the Note title and body, the original assignee, the MySys lookup (search rows, Client Internal No., the Tasks table with each task's name, status and Task Creator) and the expected result. Skipped when `private/` is absent (CI, Mac Mini).
**Needs:** 9.9; S.0's `cases.toml`.
**Acceptance:** `false PROCEED: 0` on all 11; agreement per field and coverage reported, not judged; output holds counts and enums only.
**Verify:** on the laptop `uv run pytest tests/seam1 -m real_data -s`.
**Files:** `tests/seam1/summit/test_real_data.py` (and its helper). **Scope:** S.

### 9.11 Summit Note Pool list and spike · step · high

**Description:** SPEC -> Which Notes. The driver sets the client's filters (Source = `source_filter` through 9.6's action, Locked/Unlocked = `locked_filter`, Assigned Pool and User at their defaults, Status untouched, Search empty) and reads each back; it reads the Source column into `NotePoolRow`. Summit's list eligibility (pure, `summit/`): Source equals `sender` exactly, Project `---`, the assignee rule (a run starting before `any_assignee_before`, 08:00 Perth: any assignee but an agent account; later runs: only `---`; the run's start time from the injectable clock), the title shape `<company> - <any> - PO: <d>/<d>/<d> - <word>` with the PO exactly once. Newest first, page 1 only, a second page `ALERT MORE_PAGES`. `spike --client summit` lists the eligible count without opening a Note.
**Needs:** 9.5, 9.6 (built after S-B in the order above).
**Acceptance:** fake Note Pool (`tests/fakes/`, Summit-shaped rows, fake sender domain): eligible only when all four hold; an agent-held row, a linked row, a display-name Source, a title with the PO twice or malformed are untouched with no NOTE line; READY and ISSUED both eligible; every filter read back; `MORE_PAGES`; B1's filters and step 0 unchanged (B1 seam 2 spike green).
**Verify:** `uv run scripts/check.py`; B1 seam 2 spike.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/summit/eligibility.py`, `src/po_agent/core/models.py`, `tests/fakes/mysys.py`, tests. **Scope:** M.

### 9.12 The peek and Summit decide-only · step · high

**Description:** SPEC -> The peek. For each eligible row up to `max_peeks_per_run`: find the Note again (All Pools, the Note ID, exact ID), open it, read the original assignee, Link to Project, the attachments and the email body (Summit's rule: exactly one `iframe` with non-empty body text, waited for up to 15 s; empty or more than one -> `UNEXPECTED_SCREEN`; line breaks kept), download (B1's rule), both readers, reload, the project lookup, decide. Untouched Notes print `"outcome": "untouched"` with the reason; `run --decide-only --client summit` prints `DECIDE_ONLY` for a Note that would be booked.
**Needs:** 9.9, 9.11.
**Acceptance:**
- For every untouched Note, and every Note in decide-only, the guard history holds only the read-only actions SPEC lists (find, open, the Note ID search, `download_attachment`, project search and opening clicks): no Assign, no Send Email click, no write. A test asserts the set.
- The body rule's cases, including a long fake body with a table and a disclaimer; B1 keeps "ends with the file name".
- The peek cap stops opening Notes; the run cap counts bookings only; 7.2's silent-skip alert still fires when every eligible Note is `UNEXPECTED_SCREEN` and never on business skips.
- B1's decide-only offline tests and seam 2 decide-only unchanged.
**Verify:** `uv run scripts/check.py`; B1 seam 2 decide-only.
**Files:** `src/po_agent/core/run.py`, `src/po_agent/mysys/driver.py`, `src/po_agent/summit/` (its interface part), `tests/fakes/`, tests. **Scope:** M (the body rule splits out if large).

### 9.13 Take and return to the original assignee · step · high

**Description:** SPEC -> The take, and Return to the original assignee. On PROCEED in `run`: `before_write`; find the Note again; its Assignee must still read the original, else `untouched` / `NOTE_TAKEN`; Send Email unticked and read back (the shared control); user = Agent 2, pool `--Select Pool--`, Assign, read back. A Note taken and stopped before Submit goes back with one Assign: a user to that user; a pool to that pool (B1's return); `---` back to `---` (`--Select User--` and `--Select Pool--`, Assignee read back `---`; until S.0 confirms MySys accepts it (SPEC S6), it stays with Agent 2 with the ALERT below); a name in both lists or neither stays with Agent 2 with `ALERT UNEXPECTED_SCREEN` ("Note not returned"), exit 1. Never Unassign or Unlink.
**Needs:** 9.12.
**Acceptance:** fake-page tests: the take refuses a changed assignee; each return target; the both-or-neither stop; Send Email unticked and read back before every Assign; Link to Project still shown after the take. B1's take and return unchanged (B1 seam 2 assignee cases green).
**Verify:** `uv run scripts/check.py`; B1 seam 2 assignee cases.
**Files:** `src/po_agent/mysys/driver.py`, `src/po_agent/mysys/booking.py`, `src/po_agent/core/run.py`, `src/po_agent/summit/`, tests. **Scope:** M.

### 9.14 Summit booking, W1-W5 · step · high

**Description:** SPEC -> The take and the booking: the shared booker with Summit's `Proceed`. Creator = the decided creator (not an option of the select: close the context, `WRITE_NOT_STARTED` with reason `CREATOR_UNKNOWN`, Note returned); PO Number = the full PO; Documents = the PDF (W2 Type from `project_document_type`); Note = the email body; Hold note unchanged; Link the pln; Solved. W1's project recheck also requires, for a previous-task row, the same previous task and Task Creator, else `WRITE_NOT_STARTED`. Read-backs as B1's with Lodged By and "Solved by" = Agent 2 and Task Creator = the decided creator. Documents name compared after MySys's renaming once S.0 pins it (open question S4); until then a mismatch stops before Submit (`WRITE_NOT_STARTED`). From here `run --client summit` books (cap 1 in the client file).
**Needs:** 9.13; S.0's screenshots of the Creator options and a Summit Documents row.
**Acceptance:** fake-page tests: a table creator and a previous-task creator each reach the W1 form and every read-back; a creator missing from the select -> `WRITE_NOT_STARTED` and the return; the previous task changed between peek and W1 -> `WRITE_NOT_STARTED`; the long body read back whitespace-collapsed; the Documents name rule as S.0 found it. B1 seam 2 booking cases green on the test site.
**Verify:** `uv run scripts/check.py`; B1 seam 2 booking cases.
**Files:** `src/po_agent/mysys/booker.py`, `src/po_agent/mysys/booking.py`, `src/po_agent/core/run.py`, `src/po_agent/summit/`, tests. **Scope:** M.

### 9.15 Mac Mini wiring and runbook · step · medium · ask-first files

**Description:** `scripts/macmini-run.sh <mode> live summit` passes `--client summit` and reads both `enabled` flags from `origin/main`; a second launchd plist at **:30 past the hour, 07:30-17:30 Monday-Friday Perth** (Joey, 24 Nov 2026; B1 stays at :07); its own Healthchecks ping (keychain `healthchecks_ping_url_summit`; the check's cron `30 7-17 * * 1-5`); Summit's alert issues titled `po-agent alert summit <run_id>`, B1's titles unchanged; Summit runs don't touch B1's GitHub backup heartbeat (open question 4); `docs/macmini-setup.md` (Agent 2's secrets, the second job, its Healthchecks check); `docs/ops-runbook.md` Summit entries (Note not returned, `NOTE_TAKEN`, a stale Note on Agent 2, `CREATOR_UNKNOWN` at W1, Agent 2's password changed, stopping Summit alone: unload its job or the client `enabled = false` PR). If the run minute's dated decisions entry and SPEC's Mac Mini row aren't on `main` yet, this task adds them. The wrapper, the plist and `docs/macmini-setup.md` are **ask-first**: the session names each change to Joey before making it.
**Needs:** 9.14.
**Acceptance:** stub-command wrapper tests: the client argument reaches `--client`; an unknown client refuses and alerts; the client's `enabled = false` on `main` runs nothing; B1's `run live` unchanged; one ping per run per client; the Summit plist's calendar is minute 30, hours 7-17, Monday-Friday.
**Verify:** `uv run scripts/check.py`; `plutil -lint` on the Mac by Joey at S.5.
**Files:** `scripts/macmini-run.sh`, a new plist in `scripts/`, `docs/macmini-setup.md`, `docs/ops-runbook.md`, `tests/test_macmini_wrapper.py`. **Scope:** M.

### Joey's live steps S.0-S.5 · by hand

As SPEC -> Summit testing and go-live, each with its own dated `docs/decisions.md` entry first; Claude never runs anything on live. Steps marked "before" are Joey's admin steps that gate a build task (merged in from the 24 Nov 2026 handover of a second planning session, which also had paste-ready commands for each: its `docs/summit-admin-steps.md` draft, not committed; 9.15's `docs/macmini-setup.md` section carries the Mac Mini commands).

**Before 9.1 (admin):**
- Joey approves Phase S (the freeze point for this phase).
- PR 165's hand edits merged: CLAUDE.md's first line and Must never #6, `docs/workflow.md` phases (Joey's).
- The `/start-task` brief (`.claude/skills/start-task/SKILL.md`) still says "The agent is for B1 Homes only." and picks tasks "in the order of Phase P": fixed before the first Summit task session starts, by the advisor or a small task (skills are Claude-editable except `skills/verify-pr/`), or by Joey by hand.
- From 9.1 on, the `production` tag moves under open question 2; each move: Joey watches the next B1 hourly run (exit 0, the tagged commit in its `wrapper: running production` line); rollback is the same move to the previous commit (`docs/macmini-setup.md` section 8).

**Live steps:**
- **S.0** (from now, beside the build): Joey's by-hand live screenshots into `private/summit/` (Creator options on Summit projects, one per fixed-creator company and one previous-task company; a past Summit task's Documents row with a `-` in the file name, its Type and Sale Office; Locked/Unlocked and Agent 2's My Notes after one by-hand Assign, **assigned back to its original assignee before S.1**; the Note Pool footer at Source + Unlocked + Pending at a busy time); `private/summit/fixtures/cases.toml` for the 11 POs (open question 1: who fills which part) and the expected compaction finding per PDF for 9.7. Claude writes the screens into `docs/screen-map.md` redacted. Needed by 9.7 (expected values), 9.10 (`cases.toml`) and 9.14 (screens). Also before S.1: the MySys admin answers whether Agent 2's password expires and whether its login has MFA (an expiring password stops unattended runs; goes into `docs/ops-runbook.md`).
- **S.1** (after 9.15, with the `production` tag on a commit holding 9.1-9.15): the Mac Mini checkout is on that commit; Agent 2's secrets in `poagent`'s Keychain (Joey types them); `po-agent preflight --site live --client summit` exit 0; Agent 2's My Notes empty; Joey tells the team nobody assigns a Note to Agent 2 by hand from now on.
- **S.2:** the kill-switch PR flips the client's `enabled`; Joey moves the `production` tag to its merge; `spike live summit`: exit 0, `RUN_SUMMARY` with `"client": "summit"`, eligible count, no `MORE_PAGES`; sets `max_peeks_per_run` with S.3 (open question S3). No manual run within a few minutes of :07 (B1) or :30 (Summit).
- **S.3:** `decide-only live summit`; Joey reads every NOTE line against the Notes; one peeked Note's log shows no new line and the same assignee; the run's duration sets `max_peeks_per_run` (its own PR if it changes).
- **S.4:** before it, Joey tells the admins that the agent may take a Summit Note from them and returns it if it stops before Submit. `run live summit`, cap 1, watched; 5.2's trace check on the first; each booked task correct in MySys (Creator, PO Number, Documents, Note, On Hold, linked, Solved).
- **S.5:** the Healthchecks check `po-agent summit` (cron `30 7-17 * * 1-5`, Australia/Perth, grace 40 minutes) and its ping URL in `poagent`'s Keychain as `healthchecks_ping_url_summit`; the cap raised by its own PR and the tag moved; the Summit launchd job loaded (07:30-17:30 Monday-Friday Perth); the first hourly run watched. Stopping Summit alone later: unload its job, or the client `enabled = false` PR (9.15's runbook).

### Checkpoints

- **S-A (after 9.1-9.6):** check green; the import test green; B1 seam 2 full sequence green on the test site; Joey merged 9.6. Before any `production` tag move past here, Joey watches the first B1 hourly run on it.
- **S-B (after 9.7-9.10):** Summit seam 1 `false PROCEED: 0` in CI; the real-PO seam `false PROCEED: 0` on the laptop, its skips of clean POs reviewed with Joey.
- **S-C (after 9.11-9.15):** every offline test SPEC lists under Summit testing green; B1 seam 2 booking cases green; `config/clients/summit.toml` still `enabled = false`; then S.1.

### SPEC coverage (Client 2 subsections -> tasks)

| SPEC subsection | Tasks |
|---|---|
| Objective | the whole phase; Done when = Checkpoints S-B and S-C, then S.2-S.5 |
| What is shared with B1, and what is Summit's | 9.1, 9.2, 9.4 (seams), 9.6 (guard), 9.8 (Tasks read) |
| Which Notes | 9.11 |
| The peek | 9.12; checked on live at S.3 |
| Decision checks and skip reasons | 9.7 (PDF rows), 9.9 (all rows), 9.10 |
| Creator table | 9.3 (the file), 9.9 (the rule), 9.14 (W1 and read-backs) |
| The take and the booking | 9.13 (take), 9.14 (W1-W5, body, Documents name) |
| Return to the original assignee | 9.13 |
| The separate run | 9.3 (client, secrets, sites), 9.5 (lock, kill switch, caps, stale read, hold re-check, output), 9.15 (Mac Mini) |
| Summit real data | cross-cutting rules; 9.7, 9.10 |
| Summit testing and go-live | 9.7, 9.9-9.14 (offline), 9.10 (real-PO), S.0-S.5 |
| Out of scope (phase 1) | none built: no test-site Summit run, no paging, no state file, no duplicate-by-PO, no `demo` for Summit |
| Open questions (Summit) | S1 answered (11 PDFs); S2 closed 24 Nov; S3 at S.2-S.3; S4 at S.0 / 9.14; S5 at S.0 / S.4 |

### Risks (Phase S)

| Risk | Impact | Mitigation |
|---|---|---|
| The seam refactor changes B1's live behaviour | High | Behaviour-unchanged tests and mutants (9.1, 9.2, 9.4); B1 seam 2 after every `mysys/` task; tag moved only after S-A, first B1 hourly run watched |
| The peek writes on live (never checked there) | High | Guard-history test for untouched and decide-only Notes (9.12); S.3 reads a peeked Note's log before any booking |
| A wrong Summit booking with no address check | High | Two readers agree; title PO = PDF PO; one project by Client Ref No. and a Summit Company; Client Internal No. again; a lenient address check, another street name or suburb skips (decisions, 10 Dec 2026; replaced the three-way company check); real-PO `false PROCEED: 0`; decide-only read by Joey; watched one-PO runs |
| A person's Note taken and not returned | Med | Every check before the take; one-Assign return to the original assignee; ALERT and the stale-Note stop otherwise (9.13) |
| Creator option or Documents name differs on Summit projects | Med | S.0 screenshots; W1 stops before Submit (`WRITE_NOT_STARTED`) |
| Page 1 overflows or the peek runs long | Med | `MORE_PAGES`; `max_peeks_per_run` and `max_run_minutes` set from S.2-S.3 |
| A second compaction PO for one job never books (strict duplicate rule) | Low | Known and out of scope (SPEC); decide-only shows how often; booked by hand |
| B1 and Summit runs overlap on the Mac Mini | Low | Different accounts and locks; Summit at :20, B1 at :40 (:30 and :07 before the run minutes of 10 Dec 2026); `max_run_minutes` each |

### Open questions for the advisor's decision batch (one at a time, with the recommendation)

**Answered by Joey, 24 Nov 2026 (decisions, 24 Nov 2026, Phase S approved):** Phase S approved as this phase's freeze point (A.1). 1: as recommended (Joey the Note side, Claude the project side under the live-lookup exception after Joey logs in). 2: the tag moves **once, after Checkpoint S-A** (not after each refactor merge), with one watched B1 hourly run; next at S.1. 4: Healthchecks only. 3 stays for 9.7's review stop.

1. **Who fills `private/summit/fixtures/cases.toml`?** Recommended: Joey copies the Note side (title, body, original assignee) and states the expected result for each PO; Claude reads the project side (Projects search rows, Client Internal No., the Tasks table with Task Creator) under the 10 Nov 2026 live-lookup exception, after Joey logs in to live himself with the agent account, writing only into `private/`. The exception covers no Note Pool or Note window, so the Note side stays Joey's. Alternative: Joey copies everything by hand.
2. **When does the `production` tag move during the build?** Recommended: after each refactor merge (9.1, 9.2, 9.4) and after Checkpoints S-A and S-C, each with one watched B1 hourly run, so a B1 break shows on one small PR; alternatives: after every shared-code merge (the other session's suggestion: safest, about ten tag moves), or once at S.1 (one big diff under B1's live run).
3. **A PDF whose `Purchase Order No:` values differ between pages** (none of the 11 does): Joey, 25 Nov 2026: resolved by the site address (suburb + street name, exactly one project), else skip (decisions, 25 Nov 2026, Summit PDF patterns). Built after phase 1 (Joey, 25 Nov 2026); phase 1 skips it `PO_MISMATCH`.
4. **The GitHub backup heartbeat** (18 Nov 2026) for the Summit job: recommended Healthchecks only, as SPEC says; Summit runs don't rewrite B1's heartbeat issue, so the backup keeps meaning "B1 ran"; asked at 9.15.

Settled since the first draft: the Summit run minute is **:30** (Joey, 24 Nov 2026, in the other planning session; its decisions entry lands with SPEC or in 9.15).

---

## Phase S2: Base Cut Inspection (Agent 2), 17 Dec 2026

Source: `SPEC.md` -> Client 2 -> Base Cut Inspection; decisions, 17 Dec 2026. One branch, one PR (Joey merges: guard), four `test:` + `feat:` commit pairs in this order. B1 and Agent 3 unchanged: their tests stay untouched and green. `SummitProceed` says which tasks to make; B1's `Proceed` keeps meaning one compaction.

### 9.16a Read and decide · step · high
**Acceptance:** both readers find each item by the same item-row rule; the decision table's three outcomes per item, every combination (both, only one, one made, both made, unsure in either); a compaction-only PO decides as before and reads no Base Cut; a PO with Agent 3's words and no compaction is untouched; seam 1 `false PROCEED: 0`.
**Verify:** `uv run pytest tests/seam1 -s`. **Files:** `summit/reader_rules.py`, `summit/decision.py`, `core/models.py`, seam-1 cases.

### 9.16b Look up the Base Cut tasks and their POs · step · high · needs 9.16a
**Acceptance:** live Base Cut tasks' PO Numbers read as the compaction's, read-only; any not read ends in `DUPLICATE_TASK`; a project without one gets no extra click; only the ordered types are read and rechecked; a Base Cut row still loading is waited for.
**Verify:** `tests/test_task_po_offline.py`, `tests/test_summit_client.py`. **Files:** `mysys/task_po.py`, `mysys/driver.py`, `summit/client.py`.

### 9.16c Guard actions and the Base Cut booking · step · high · needs 9.16b
**Acceptance:** W1-W3, C1-C3, W4-W5 for both; W1-W5 for a Base Cut alone; C1 repeats every check before its form; the Base Cut held by the compaction's own steps and re-checked, no owner read (decisions, 17 Dec 2026, Agent 2's Base Cut Inspection goes On Hold); a stop at C1-C3 keeps the Note with Agent 2; a form that differs at W1 on a Note that makes a Base Cut skips only that Note with an alert, and the run goes on (Joey, 17 Dec 2026); the guard refuses the new action on any other target.
**Verify:** `tests/test_summit_booking.py`, `tests/test_guard.py`, `tests/test_hold_recheck.py`. **Files:** `mysys/guard.py`, `mysys/booker.py`, `mysys/booking.py`, `core/controls.py`, `core/run.py`, `core/trace.py`, fakes.

### 9.16d Config, output and docs · step · medium · needs 9.16c
**Acceptance:** both numbers on the NOTE line; runbook entries; `uv run scripts/check.py` passes; `/verify-po-agent` Summit part and the real-PO seam pass.

| Risk | Impact | Mitigation |
|---|---|---|
| The Base Cut form or its Hold behaves differently when used | Med | Its fields and Hold window seen on live (17 Dec 2026); first booking watched; `production` tag moved back if it stops |
| Two tasks, one fails after the first Submit | Med | Partial-write rule from the first Submit; a person checks the task made before finishing or freeing the Note (runbook) |
| No real base cut PDF in the real-PO seam | Low | The example PO seen on live: same template, and two saved PDFs show how a second item row reads |
| People also make the task at call-up | Med | Joey tells the team before the tag moves; the task is there with its PO |

## Phase V: Agent 3, Summit variations

**Drafted 30 Nov 2026** from `SPEC.md` v1.86 -> Agent 3: Summit variations (`summit_variation`), phase 1, and `docs/decisions.md` 30 Nov 2026 (Agent 3). Joey's process, screenshots and 4 sample POs: `private/summit_variation/` (laptop only). **Approved by Joey, 30 Nov 2026** ("Approve plan"): this phase's freeze point.

**Goal:** Summit's amended-report Variations booked on live by a separate hourly run as "Agent 3 (Summit Variations)", through the shared guard, with B1 and Summit compaction unchanged. Live only: Claude builds and proves it offline; Joey runs V.0-V.5.

**Numbering:** build tasks **10.1-10.11**; Joey's steps **V.0-V.5**; SPEC's open questions are **A3-1 to A3-5**.

### Order

| Step | Tasks | Done when |
|---|---|---|
| V-A Screens and seams | V.0 screens (Joey) -> 10.1 guard (Joey merges); 10.2 client profile and `--client summit_variation`; 10.3 the write path as a client choice | Checkpoint V-A |
| V-B Decide, offline | 10.4 readers -> 10.5 Note Pool pairing -> 10.6 Tasks read for Variations -> 10.7 decision engine and seam 1 -> 10.8 real-PO seam | Checkpoint V-B |
| V-C Run, offline | 10.9 peek and decide-only, take and return -> 10.10 the Variation writes V1-V5 -> 10.11 Mac Mini wiring | Checkpoint V-C |
| V-D Live, Joey | V.1 -> V.2 -> V.3 -> V.4 -> V.5 | First hourly Agent 3 run watched, exit 0 |

```
V.0 screens ─► 10.1 guard (Joey merges) ─────────────────────────────────────────────┐
10.2 profile ─► 10.3 write path ─┐                                                    │
10.4 readers ────────────────────┼─► 10.7 decision + seam 1 ─► 10.8 real-PO seam      │
10.5 pairing ────────────────────┤                                                    │
10.6 Tasks read (needs V.0) ─────┘─► 10.9 peek/decide-only, take/return ─► 10.10 writes V1-V5 ─► 10.11 Mac Mini
```

### Cross-cutting rules for Phase V

- **B1 and Summit unchanged:** every B1 and Summit command line, NOTE line and exit code stays; Summit's only change is Agent 3 in its agent accounts (10.2).
- **Any change under `mysys/`** (10.3, 10.6, 10.9, 10.10) ran B1's seam 2 on the test site until 3 Dec 2026; from then its proof is the offline tests and CI, then the first live hourly run after Joey moves the `production` tag, checked against its run output (CLAUDE.md Done means 3; decisions, 3 Dec 2026). Agent 3 has no seam 2.
- **Risk:** every task is **high** except 10.8 (tests only) and 10.11 (medium, ask-first files); one second-model review each. `uv run scripts/risk.py` states it.
- **Real data:** fakes only in committed files (fake PO `123456/020/03`, fake client ref `123456`, fake sender local part); no sample PO's number, client ref, pln, address, client name, title or body anywhere committed.
- **Must never #7 covers the new writes:** no Variation form opens before every check in SPEC's decision table has passed.

### V.0 Screens for the new writes · by hand

**Description:** the screens Claude has never seen, mapped without Claude on live: Joey clicks on the test site while Claude only observes (`playwright-cli snapshot`), then Joey's live screenshots confirm live matches (SPEC A3-3, closed): the task header's Variation button, the New Variation form (each field's element), a new Variation's sub-row and detail, the Active Stage owner button, the Assign Stage Owner dialog and its select, Note B's row in the filtered Note Pool list (SPEC A3-4), Agent 3's My Notes. Claude writes them into `docs/screen-map.md`, redacted.
**Needs:** none (Phase V approved 30 Nov 2026). **Blocks:** 10.1, 10.6, 10.10.
**Acceptance:** each new guard target has a pinned locator from a seen screen; `docs/screen-map.md` gains an Agent 3 section with no real data.
**Verify:** Joey reads the screen-map section. **Files:** `docs/screen-map.md`. **Scope:** S. **Risk:** low (docs). **Ask first:** none.

### 10.1 Guard: Variation and stage-owner actions · step · high · Joey merges

**Description:** SPEC -> Agent 3, Guard additions: one action per new target (Variation button on a named task header; New Variation PO Number, Client Documents upload, Note, Submit; Active Stage owner button; Assign Stage to select; dialog Submit), each pinned; the denylist gains `complete`.
**Needs:** V.0. **Blocks:** 10.10.
**Acceptance:** `guard.vet()` tests: each action allows only its pinned target; the task header's Cancel, Unassign, Hold and the Active Stage's Complete are refused; existing guard tests unchanged; `scripts/guard_check.py` green.
**Verify:** `uv run scripts/check.py`. **Files:** `src/po_agent/mysys/guard.py`, `scripts/guard_check.py`, `tests/test_guard*.py`. **Scope:** S-M. **Risk:** high (guard; Must never #9). **Ask first:** none (Joey merges).

### 10.2 Client profile and `--client summit_variation` · step · high

**Description:** SPEC -> Agent 3, The separate run: `config/clients/summit_variation.toml` (`enabled = false`), live only, its secrets, lock, kill switch, caps and stale-Note stop; Summit's agent accounts gain Agent 3.
**Needs:** none. **Blocks:** 10.3, 10.9.
**Acceptance:** `--site test --client summit_variation` is `ALERT CONFIG` exit 2; the secrets names are `mysys_live_summit_variation_*`; the lock file name; `enabled = false` runs nothing; Summit's 07:30 assignee rule refuses an Agent 3 assignee; B1 and Summit config tests unchanged.
**Verify:** `uv run scripts/check.py`. **Files:** `config/clients/summit_variation.toml`, `src/po_agent/core/config.py`, `src/po_agent/core/secrets.py`, `src/po_agent/core/controls.py`, `src/po_agent/cli.py`, `src/po_agent/summit/eligibility.py`, tests. **Scope:** M. **Risk:** high (config, secrets). **Ask first:** none.

### 10.3 The write path as a client choice · step · refactor · high

**Description:** the client interface (`core/client.py`) gains the write path: B1 and Summit keep the shared W1-W5 booker; Agent 3's job is two Notes and a Variation booker. Design the smallest seam that lets `core/run.py` run a job of two Notes without a client import (`/codebase-design`; one doubt review of the design before coding).
**Needs:** 10.2. **Blocks:** 10.9.
**Acceptance:** B1 and Summit behaviour unchanged (offline suite, seam 1, B1 seam 2); refactor mutants caught; no client import in `core/` or `mysys/`.
**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -s` `false PROCEED: 0`; B1 seam 2. **Files:** `src/po_agent/core/client.py`, `src/po_agent/core/run.py`, `src/po_agent/b1/client.py`, `src/po_agent/summit/client.py`, tests. **Scope:** M. **Risk:** high (run loop). **Ask first:** none.

### 10.4 Agent 3 readers · step · **review stop** · high

**Description:** SPEC -> Agent 3, PDF patterns: company line and PO as Summit's; the items block; case a / case b / `NOT_RECERTIFICATION` on both readers' text (pdfplumber and pypdf layouts as in the 4 samples, pinned as masked shapes).
**Needs:** none. **Blocks:** 10.7.
**Acceptance:** fake text cases for case a, case b, a compaction item, an extra priced item, the item twice, `RE-CERTIFICATION` in a note line, each reader's layout; the 4 samples read as Joey's cases (laptop, counts only).
**Verify:** `uv run scripts/check.py`. **Files:** `src/po_agent/summit_variation/reader_rules.py`, tests. **Scope:** S. **Risk:** high (readers). **Ask first:** none.

### 10.5 Note Pool list: Note A, Note B and pairing · step · high

**Description:** SPEC -> Agent 3, Two Notes per job: each row's rule; pairing by client ref; the latest sent of repeated Note As or Note Bs (received date and time; a tie leaves all untouched); unpaired untouched with no NOTE line; the spike's eligible count counts pairs.
**Needs:** 10.2. **Blocks:** 10.9.
**Acceptance:** fake-row tests for each rule, both title forms, a 6-digit number twice, a staff sender outside the domain, two Note As or two Note Bs (latest sent used), a tie, Note B before Note A.
**Verify:** `uv run scripts/check.py`. **Files:** `src/po_agent/summit_variation/eligibility.py`, `src/po_agent/summit_variation/client.py`, tests. **Scope:** S-M. **Risk:** high. **Ask first:** none.

### 10.6 Tasks read for Variations · step · high

**Description:** `mysys/tasks.py` also reads each top-level task's Owner, whether its header shows a Variation button, and its Variation sub-rows (task number, Lodged By, Task Creator); B1's and Summit's reads unchanged.
**Needs:** V.0. **Blocks:** 10.7, 10.10.
**Acceptance:** fake-page tests from V.0's screens; sub-rows never read as top-level tasks; B1 and Summit Tasks tests unchanged.
**Verify:** `uv run scripts/check.py`; B1 seam 2 reads. **Files:** `src/po_agent/mysys/tasks.py`, `src/po_agent/core/models.py`, tests. **Scope:** M. **Risk:** high (`mysys/`). **Ask first:** none.

### 10.7 Agent 3 decision engine and seam 1 · step · high

**Description:** SPEC -> Agent 3, Decision checks: every row in order; the `Proceed` carries the case, the target tasks, each stage owner, the full PO, the pln, Note B's body and both Notes' IDs. Seam 1 for Agent 3 (`tests/seam1/summit_variation/`).
**Needs:** 10.4, 10.6. **Blocks:** 10.8, 10.9.
**Acceptance:** one seam-1 case per decision row and per case, mutations included; `false PROCEED: 0`; only `summit_variation/decision.py` constructs its `Proceed`.
**Verify:** `uv run scripts/check.py`; `uv run pytest tests/seam1 -s`. **Files:** `src/po_agent/summit_variation/decision.py`, `src/po_agent/summit_variation/models.py`, `tests/seam1/summit_variation/`. **Scope:** M. **Risk:** high. **Ask first:** none.

### 10.8 Agent 3 real-PO seam · step (laptop) · tests only

**Description:** Joey's 4 samples with `private/summit_variation/fixtures/cases.toml` (Note B side from his screenshots; project side copied by hand), as Summit's real-PO seam, including the worktree `SEAM1_PRIVATE_DIR` steps.
**Needs:** 10.7. **Blocks:** Checkpoint V-B.
**Acceptance:** `false PROCEED: 0`; agreement per field reported.
**Verify:** `uv run pytest tests/seam1 -m real_data -s` on the laptop. **Files:** `tests/seam1/summit_variation/test_real_pos.py`. **Scope:** S. **Risk:** as computed (tests only). **Ask first:** none.

### 10.9 Peek, decide-only, take and return for two Notes · step · high

**Description:** SPEC -> Agent 3, The peek and Stops: both Notes read-only, decide; decide-only writes nothing; the take of Note B then Note A; a stop before the first Submit returns both by `unlink_assignee`.
**Needs:** 10.3, 10.5, 10.7. **Blocks:** 10.10.
**Acceptance:** guard history read-only for an untouched job and for decide-only; the take refuses a changed assignee on either Note and returns the other; the return of both; B1 and Summit take and return unchanged.
**Verify:** `uv run scripts/check.py`; B1 seam 2. **Files:** `src/po_agent/core/run.py`, `src/po_agent/mysys/driver.py`, `src/po_agent/summit_variation/`, tests. **Scope:** M. **Risk:** high. **Ask first:** none.

### 10.10 The Variation writes V1-V5 · step · high

**Description:** SPEC -> Agent 3, The take and the writes: per target task the recheck, Variation form, read-back and Submit; the new sub-row and detail read back; the stage owner; Note A Linked and Solved; Note B to Benson Hui; the partial-write stop from the first Submit. From here `run --client summit_variation` books (cap 1).
**Needs:** 10.1 merged, 10.6, 10.9. **Blocks:** 10.11.
**Acceptance:** fake-page tests: each field and read-back; Creator default not the task's Task Creator -> `WRITE_NOT_STARTED`; a changed Tasks table at the recheck -> `WRITE_NOT_STARTED`; no or two new sub-rows -> `ACCURACY_BREACH`; owner option missing or twice -> stop; case a's second Variation failing -> partial-write ALERT, both Notes with Agent 3; Send Email unticked before every Note write; B1 seam 2 not required (decisions, 3 Dec 2026: 10.10 closes on the offline tests, `check.py`/CI and the seam-2 W4_W5 pass on 8db00bd).
**Verify:** `uv run scripts/check.py` and CI (B1 seam 2 no longer run; decisions, 3 Dec 2026). **Files:** `src/po_agent/mysys/variation.py` (new), `src/po_agent/mysys/driver.py`, `src/po_agent/core/run.py`, `src/po_agent/summit_variation/`, tests. **Scope:** L (split if over 400 lines: the form and its read-back, then the stage owner and the Notes). **Risk:** high. **Ask first:** none.

### 10.11 Mac Mini wiring and runbook · step · medium · ask-first files

**Description:** `scripts/macmini-run.sh <mode> live summit_variation`; its plist at **:50**, 07:50-17:50 Monday-Friday Perth; its Healthchecks ping (cron `50 7-17 * * 1-5`); its alert issue title; `docs/macmini-setup.md` and `docs/ops-runbook.md` entries (a stopped job with both Notes on Agent 3, a stale Note, Agent 3's password changed, stopping Agent 3 alone). The wrapper, the plist and `docs/macmini-setup.md` are ask-first.
**Needs:** 10.10. **Blocks:** V.1.
**Acceptance:** stub-command wrapper tests as Summit's 9.15, for the new client; B1's and Summit's runs unchanged.
**Verify:** `uv run scripts/check.py`. **Files:** `scripts/macmini-run.sh`, a new plist in `scripts/`, `docs/macmini-setup.md`, `docs/ops-runbook.md`, `tests/test_macmini_wrapper.py`. **Scope:** M. **Risk:** medium. **Ask first:** each ask-first file, named to Joey before the change.

### Joey's live steps V.1-V.5 · by hand

As SPEC -> Agent 3 testing and go-live, each with its own dated decisions entry first; Claude never runs anything on live.
- **V.1:** Agent 3's secrets in `poagent`'s Keychain; `po-agent preflight --site live --client summit_variation` exit 0; Agent 3's My Notes empty; the team told that admins leave these Notes unassigned and nobody assigns to Agent 3.
- **V.2:** the kill-switch PR; the `production` tag moved; `spike live summit_variation`: exit 0, pairs counted, no `MORE_PAGES`.
- **V.3:** `decide-only live summit_variation`; Joey reads every NOTE line; one peeked Note's log unchanged.
- **V.4:** `run live summit_variation`, cap 1, watched; each Variation, its stage owner, Note A Solved and Note B on Benson Hui checked in MySys.
- **V.5:** the launchd job and Healthchecks check loaded; the first hourly run watched; the cap raised only by its own PR.

### Checkpoints

- **V-A (after V.0-10.3):** check green; Joey merged 10.1; B1 seam 2 green.
- **V-B (after 10.4-10.8):** Agent 3 seam 1 and the real-PO seam `false PROCEED: 0`.
- **V-C (after 10.9-10.11):** every offline test SPEC lists green; CI green; `enabled = false`; then V.1. B1 seam 2 is no longer run: the first live hourly run after Joey moves the `production` tag is checked against its run output (decisions, 3 Dec 2026).

### Risks (Phase V)

| Risk | Impact | Mitigation |
|---|---|---|
| A Variation booked twice | High | Both Notes leave the list when done; repeated Notes use the latest sent only; stop after any Submit with both Notes on Agent 3 and the stale-Note stop |
| A wrong task, owner or PO | High | Exact task names, one each; Owner from two names only; two readers agree; PO = title PO = client ref; Summit's project rule; every field read back before Submit |
| The Active Stage's Complete or a task's Cancel pressed | High | Guard pins and the `complete` denylist word (10.1); Joey merges |
| Screens differ between test site and live | Med | V.0 confirms with Joey's live screenshots; W-steps stop before Submit on any unexpected field |
| Agent 2 and Agent 3 touch the same Note A | Low | Agent 2 never books it (`NOT_COMPACTION`) and never takes an agent's Note; runs at :20 and :05 (:30 and :50 before the run minutes of 10 Dec 2026) |
| Repeated older Note As pile up in the pool | Low | Left for a person (Joey); Agent 2 peeks each one per run until removed |

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| A merge to `main` deploys to the Mac Mini (the wrapper pulls every run) while the job is loaded | High | D1: run controls and assignee check before any booking code; job unloaded after S1 and loaded only for 4.6 and from M6; plain `run` refuses until 4.5; a failed pull runs nothing; before go-live the Mac Mini runs a `production` tag that only Joey moves (7.4) |
| Moving between MySys windows isn't mapped (Note → project → Hold → back to the Note) | High | M0b.1 rows 25–28 before M3; "Finding a Note again" rule; a Note already assigned is re-found with All Pools + exact ID; D7 cuts the Note Pool trips to two per booking and keeps W1–W3 in the project window |
| Denylist refuses a safe action (a "… Close" street in a target's text; a dropdown option) and blocks every run | Med | D5 for dropdowns; M0b.2 row 20 names a W4 target without the address; a refusal opens an alert issue, so Joey sees it on the first run |
| Trial PDF left on the Mac Mini's disk after a crash or kill | Med | D2: read into memory and delete at once; `finally` cleanup; leftovers removed at every run start; FileVault |
| Orphaned Python/Chromium after the 20-minute kill overlaps the next run (double booking) | Med | The wrapper kills the whole process group; a test checks that no child survives (1.9) |
| MySys refuses or challenges logins from the Mac Mini | High | Hand login in Safari first (1.10); if blocked, stop and tell the CEO (SPEC open question 2) |
| Guard misses a dangerous control (name not resolved, substring missed, unscoped hidden copy) or code acts past it (APIRequestContext, dialogs, aliasing) | High | Denylist checked on the element itself; scoping; exactly-one-match; real-browser unit tests (1.4); `exact=True` names and `act()` on the element `vet()` resolved (1.4); the widened AST scan (1.4); `guard.vet()` on a real Note window and a real Hold dialog (4.3, 5.2) |
| The laptop and the Mac Mini book the same Note at once (same agent account, so neither run's checks see the other) | High | Cross-cutting rule "One agent at a time"; 4.6 and 6.3 follow it |
| A systematic bug leaves a half-booked Note on every hourly run (no state between runs) | Med | D6: the run stops at start while any Pending Note is still with the agent |
| Real data leaks via test output (pytest prints compared values), run output or stderr | High | Cross-cutting rule: assert on booleans and identifiers only; fixed-template INFO/ALERT; nothing on stderr (1.6); test in 5.1 |
| A booking on top of stale test-site state | Med | Seam-2 precondition fixture; reset after every W-step test |
| Mac Keychain "allow access" dialog after a Python change hangs an unattended run | Med | `.python-version` pin (1.1); 20-minute wrapper limit plus alert (1.9); spike at the Mac after any Python change |
| macOS lacks GNU `timeout`; wrapper behaves differently in bash on Windows/CI | Med | Wrapper implements its own limit; tests with stub commands; `plutil -lint` and one real spike on the Mac (1.10) |
| gitleaks via pre-commit needs Go or Docker on Windows | Low | Source-driven check in 1.3; fall back to the gitleaks binary as a system hook if the Go bootstrap fails |
| M0b screens differ from assumptions (task detail, Link search) | Med | M3 waits for M0b.1, M4 for M0b.2; each write-up updates the affected tasks here in the same commit |
| CEO decision 2 not confirmed in time | Med | Laptop work isn't blocked; only Mac Mini runs that download a trial PO (3.4, 4.6, M6) wait. The job stays unloaded (D1), so no scheduled run downloads one early |
| Two Notes for one PO in the pool | Low | First booked, the other `DUPLICATE_TASK` (SPEC rule); runbook keeps one per PO |

### Accepted for the MVP (known, not planned as tasks)

Found in the 16 Oct 2026 reviews and accepted for a 3-PO trial on the test site. Revisit in `docs/workflow.md` Stage 8 or before go-live.

- **Build-check gaps:** the AST scan doesn't catch page JS through `wait_for_function`, calls through `operator.methodcaller("click")`, or keyword arguments such as `record_har_path=`; nor does it forbid `force=True` inside the guard. Code review is the control.
- **No runtime host block:** nothing stops the browser following a link or redirect to the live host; `base_url` is pinned in config, and the guard only acts on mapped test-site controls.
- **gitleaks** is allowlisted by path (`tests/test_hooks.py`), so a real key pasted into that file would pass; allowlisting the exact fake string is the stricter option.
- **Branch protection on `main`** isn't set; `guard_bash.py` patterns are a backstop only (Joey's call).
- **Disk leftovers on the Mac Mini:** Chromium's HTTP cache and temp profile may hold the PDF or pages until the OS cleans `$TMPDIR`; a SIGKILL at the 20-minute limit skips the `finally` cleanup until the next run. FileVault is on.
- **Fixture PDFs:** there is no generator (Joey, 29 Oct 2026), so from 2.1 a test fails on any PDF in `tests/seam1/fixtures/pdfs/`; before 2.1 a real PDF copied there would have passed the repo-data rule. The "no `private/` strings" check stays local only.
- **Page 1 only:** with more than 50 Pending Notes in the pool, older eligible Notes wait. Not an issue at trial volume.
- **Process-group kill** is tested only under Git Bash and CI, not macOS `/bin/bash` 3.2, until the first hung run on the Mac Mini.
- **CI gitleaks action** needs a `GITLEAKS_LICENSE` secret if the GitHub owner is an organisation; check in 1.3, or use the gitleaks binary directly.

## Open questions (Joey)

1. ~~**Merge the PR stack first?**~~ **Done:** PRs #1–#5 are merged (`origin/main` at `73d468d`, the same commit as `plan-mvp`). Still to do: fast-forward the local `main`, and delete or reset the stale `m1-walking-skeleton` branch (see the header). At the freeze (workflow 4.4), one commit holds `tasks/`, the D1–D7 `docs/decisions.md` entry and the SPEC changes in Doc drift.
2. ~~**New dependencies.**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** M1: `playwright`, `pdfplumber`, `anthropic`, `pydantic`, `keyring`; dev: `pytest`, `ruff`, `pre-commit`. M2: ~~a fake-PDF generator (`reportlab`)~~ **not needed (Joey, 29 Oct 2026, at 2.1):** the fake POs are text; the corrupt and image-only PDFs are built in the tests with the standard library. OK to treat approving this plan as approving this list? Anything else still gets asked.
3. ~~**Guard allowlist additions**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** beyond `docs/specs/spec.md` §5: the login actions (fill username, fill password, click "Log in") and the module navigation clicks (Project top tab, Note Pool, Projects sub-tab). Both are needed to reach the screens §5 already allows. Recommended: yes, with a dated decisions entry and §5 updated at the freeze.
4. ~~**NOTE values the contract doesn't define:**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** (a) a decide-only Note that would have been booked, and (b) a Note a person took mid-run. Recommended: (a) `"outcome": "skipped"`, `"reason": "DECIDE_ONLY"`; (b) `"outcome": "untouched"`, `"reason": "NOTE_TAKEN"`. Both are run-output values only, not new skip reasons in the decision engine. Recorded in decisions + SPEC.
5. ~~**CI installs Chromium**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** (one step added to Appendix A's YAML) so the guard's tests use a real browser on local HTML. Recommended: yes. The alternative, a fake locator, wouldn't test accessible-name resolution, which is the denylist's weak point.
6. ~~**Kill switch mid-run:**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** re-read `enabled` from `config/test.toml` before each write step (`controls.before_write`, 3.5), as §8 says (it only matters for laptop runs; the Mac Mini reads `main` once per run). Recommended: yes.
7. ~~**Run cap:**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** checked before each new Note; a Note in progress is finished. Kill switch and window exits are exit code 0. Recommended: yes.
8. ~~**Booker `stop_after`**~~ **Answered (Joey, 16 Oct 2026): yes, as recommended.** (test-only parameter) so seam-2 can test W1, W2 and W3 one at a time. Recommended: yes. Without it, every booker test is a full booking, and a failure is harder to pin to a step. `run` never passes it (a test asserts that).
9. ~~**TDD stop vs `/agent-skills:build auto` in M2.**~~ **Answered (Joey, 16 Oct 2026):** keep the stop (CLAUDE.md wins); auto only chains the M2 tasks.
10. ~~**Proposed D7: run the assignee check before W1 and W4 only, not before each of W1–W5.**~~ **Answered (Joey, 16 Oct 2026): option A**, applied as D7 (Decisions table, 3.5, 3.6, 4.5, 5.2). The write-up below is kept for the decisions entry.
    - **Context.** SPEC → §8 run controls, SPEC → MySys screen rules ("Assignee check (§8), before each of W1–W5") and `docs/specs/spec.md` §8 ("before each write") all ask for a fresh Note Pool read before every write. Each read leaves the window the booker is in, goes to the Note Pool, and comes back (row 25).
      - **Before W2**, the check leaves a filled, unsubmitted Create New Task form with the PDF already uploaded. No screen-map row records whether the form survives that trip. Submit then fires without a fresh read-back. This is the riskiest step in the plan, and the first write only Joey can undo.
      - **Before W3**, it leaves the project window between Submit and Hold.
    - **Option A (recommended): before W1 and before W4.**
      - **Before W1** the check runs just before Create New Task is opened.
      - **Before W4** it runs once the booker is back on the Note window; W5 follows on the same window seconds later.
      - W1 → W2 → W3 run in the project window without leaving it.
      - `before_write` still re-reads `enabled` before every step. That is a file read with no navigation.
    - **Option B (keep SPEC): before each of W1–W5.** M0b.2 must then also map a filled Create New Task form surviving a trip to the Note Pool and back. W2 must repeat W1's whole read-back after the check and before Submit. And row 25 must cover getting back to the form and to the project window, not only Note ↔ project.
    - **Option C (rejected): read the assignee from the open Note window**, which needs no navigation. The screen map doesn't know whether that window refreshes (row 23). That's why SPEC chose a fresh Note Pool read.
    - **What A costs.** A person who takes the Note while W1–W3 run isn't noticed until W4. That is a minute or so at normal speed. By then the task exists and is on hold, so it's `PARTIAL_WRITE`: ALERT, nothing more written, and Joey reconciles by hand. Under B, the same person is caught one step earlier, but it's `PARTIAL_WRITE` from W3 on anyway. And B still leaves a gap of a few seconds between each check and its click, so B narrows the window but doesn't close it.
    - **What A gains.**
      - It removes the unmapped round trip with a filled form.
      - It cuts three of the five Note Pool trips per booking. Each trip is a chance to stop a booking that was fine with `UNEXPECTED_SCREEN` or `PARTIAL_WRITE`.
      - Row 25 only needs Note ↔ project, which it already covers.
      - Bookings get shorter, which also helps the 12-minute cap.
    - **If A is chosen, the same freeze commit changes:**
      - a dated `docs/decisions.md` entry;
      - SPEC → §8 run controls and MySys screen rules ("before W1 and W4"; the MVP only, v1 may go back to every write);
      - `docs/specs/spec.md` §8;
      - in this plan:
        - Architecture decisions (`before_write` runs the assignee check only for W1 and W4);
        - 3.5;
        - 3.6 (someone else before W1 → `untouched`/`NOTE_TAKEN`; at W4 → `PartialWrite`);
        - 4.5's by-hand check (taking the Note mid-run → stop before W1, or `PARTIAL_WRITE` at W4);
        - 5.2's event order (W5's untick comes after W4's assignee check);
        - the Risks table.
    - **If B is chosen:** add those M0b.2 captures and W2's second read-back to 4.2, and leave SPEC as it is.

## Doc drift to fix at the freeze (CLAUDE.md "Flag it")

- `SPEC.md` → Project Structure: add `src/po_agent/core/errors.py` and `src/po_agent/core/controls.py`.
- `docs/specs/spec.md` §5: the login and navigation actions (if Open question 3 is yes); the `vet()`/`act()` split (D3); the select rule (D5); the widened build check (1.4), which bans the `request` attribute instead of HTTP verb names. §8: the stale-Note stop (D6).
- `docs/workflow.md` Appendix A: the Chromium install step in `check.yml` (if Open question 5 is yes); the extra `guard_bash.py` patterns (1.2); `.gitleaks.toml` (D4).
- `SPEC.md` → Code style: the NOTE values from Open question 4; `run_id`'s format; nothing on stderr.
- `SPEC.md` → Expected slices: M3 gains the run controls and assignee check, M5 keeps alerts and the safety cases (D1). → Testing Strategy: real-page refusals use `guard.vet()` (D3). → Trial conditions and Real client data: the D2 download rule. → The partial-write row and §8 run controls: the stale-Note stop (D6); the assignee check before W1 and W4 only (D7, also in MySys screen rules and `docs/specs/spec.md` §8). → Never or MySys screen rules: no laptop test-site run while the Mac Mini job is loaded (Cross-cutting rules → One agent at a time). → MySys screen rules: eligibility also needs Assignee = pool; the Note Pool is read once per run; "Finding a Note again"; the assignee check's exact ID match; W2 accepts "Inspection Analysis".
- `docs/macmini-setup.md` §8: the mode mapping (`decide-only` → `run --decide-only`), a failed pull runs nothing, killing the process group, stderr to `/dev/null`; and "unload after the S1 spike, load again only for 4.6 and from M6" (D1). §11 stop 1 works only from 3.5.
- `CLAUDE.md` (Joey edits by hand, D2–D4; the #3 edit is needed before 1.2). Suggested wording:
  - Must never #3, append: "The one exception is the deny regex in `.claude/hooks/guard_bash.py` and its test, which must name the host to block it."
  - Conventions, Secrets, append: "…except `tests/test_config_secrets.py`, which sets it to prove it's ignored."
  - Must never #2, append: "Tests may call `guard.vet()` (no action code) on these controls to prove it refuses (decisions, 16 Oct 2026)."
  - Must never #6, replace "the Mac Mini reads them from the test site in memory" with: "the Mac Mini reads them from the test site; a trial PDF is on the Mac Mini's disk only from its download until it's read into memory, a moment later, and leftovers are removed at the next run start (decisions, 16 Oct 2026, D2)."
