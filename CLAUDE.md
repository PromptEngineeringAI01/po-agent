<!-- How this file is written (sources: Anthropic "Steering Claude Code", HumanLayer "Writing a good CLAUDE.md", Factory AGENTS.md, Stanford CS146S):
- It loads in every session, so it holds only what nearly every task needs; keep it to ~60 lines of content (these comments are stripped before loading).
- Fewer instructions = better adherence to all of them; every line must earn its place.
- Pointers, not copies: details live in SPEC.md, docs/ and skills.
- Procedures go in skills, "every time" actions in hooks, "never" rules in hooks/permissions/guard, style in ruff.
- Stale lines are worse than none: update this file when a decision changes what it says. -->

<!-- WHY + WHAT: one paragraph on what the agent does and how, so Claude starts every session oriented. -->
# PO Agent

Books B1 Homes `/048` compaction POs in MySys (third-party, browser only): Note → Compaction Test task on the project, PO PDF attached, On Hold, Note linked and Solved. A deterministic Playwright script does every click through the action guard. Two code readers (pdfplumber, pypdf) must agree, and the PDF's address is checked against MySys. Anything uncertain → skip → Note back to the pool.

Client 2, Summit Home (`src/po_agent/summit/`, `SPEC.md` → Client 2): the same shared guard and booker, its own MySys login (Agent 2) and run, live only. Its PDF must say COMPACTION TEST or BASE CUT INSPECTION; the project's Client Internal No. is checked, and the address only as a lenient second check (another street name or suburb skips; never the lot, street number or street type; decisions, 10 Dec 2026); a skipped Note goes back to its original assignee. A PO with `BASE CUT INSPECTION` (alone or beside the compaction) also gets a Base Cut Inspection task, never On Hold, owner `Site Works Allocation Pool` (decisions, 17 Dec 2026).

Agent 3, Summit variations (`src/po_agent/summit_variation/`, `SPEC.md` → Agent 3): its own MySys login (Agent 3) and run, live only. A job is two Notes, the PO Note and an amended report Note (title holding the word `AMENDED`); it books a Variation on the project's Residential Analysis task (and on Site Classification & Footing Details for a site report; only there for a site report without a re-certification), sets each Variation's stage owner, then Links and Solves the PO Note and assigns the request Note to Benson Hui, then Links it to the project (a site report alone: Links and Solves the request Note too, left with Agent 3).

<!-- Current phase and where the source of truth is. Update when the phase changes (stale phase text misleads every session). -->
**Now:** B1 Homes runs live hourly on the office Mac Mini (launchd, no state between runs); B1 changes are proven offline (tests + CI), then checked against the first live hourly run after the `production` tag moves; no more B1 seam-2 runs on the test site (decisions, 3 Dec 2026). Summit (Agent 2) runs live hourly since 27 Nov 2026. Agent 3 (Summit variations) runs live hourly since 10 Dec 2026, every eligible job its 12 minutes allow (cap 50; decisions, 15 Dec 2026, Agent 3 cap raise); Joey still checks its first scheduled booking (V.4's watched rerun waived; its Healthchecks check is set up, 10 Dec 2026; decisions, 10 Dec 2026); its changes are proven offline (no test-site runs). Each hour Agent 3 runs first at :05, Summit at :20, B1 at :40 (Joey; :50, :30 and :07 until he reloads the three jobs; decisions, 10 Dec 2026, run minutes), and Agent 3 once more at 17:50 (decisions, 15 Dec 2026). What's left and its status: `tasks/todo.md`. Active spec: `SPEC.md`. Decisions: `docs/decisions.md` (wins over any spec).

<!-- HOW: only the commands most tasks need, each with what "healthy" looks like. The full list stays in SPEC.md (progressive disclosure). -->
## Commands

All commands, flags and Mac Mini runs: `SPEC.md` → Commands.

- Check (= CI): `uv run scripts/check.py` - healthy: last line "check: all passed", exit 0. CI also runs gitleaks, and on PRs an advisory `verify-pr` job (`scripts/verify_pr.py`, not a required status)
- Install: `uv sync --locked`
- Seam 2 on the test site (by hand only, not a required step since 3 Dec 2026): `uv run pytest tests/seam2 -m testsite`
- Real-PO seam (laptop only): `uv run pytest tests/seam1 -m real_data`

<!-- Safety floor, near the top because it matters most. Deterministic controls (hooks, permissions, guard.py, check.py) do the enforcing; the text covers what they can't see. Each rule cites its decision as the "why". Removing or loosening one needs a docs/decisions.md entry. -->
## Must never

Hooks, permissions, `guard.py` and `check.py` enforce most of these; the rule still holds where they can't see.

1. Call click, fill, check, set_input_files, evaluate or dispatch_event outside `src/po_agent/mysys/guard.py`. With Playwright CLI only observe (`snapshot`, `screenshot`, `find`, `generate-locator`).
2. Press or target Discard, Unlink, Cancel, Undo Cancellation, Un-Hold, Change Project, Unassign, Remove, Delete, anything named "close", Complete, the Note's Pending button, or any Hold-dialog checkbox. Abandon a dialog by closing the browser context, except Agent 2's Assign Stage Owner window at C3, dropped by W4's reload (decisions, 17 Dec 2026). Tests may call `guard.vet()` on them (decisions, 16 Oct 2026, D3). One exception: the guard's pinned `unlink_assignee`, the Assignee block's `unlinkUser` Unlink, only to return a taken Summit Note whose original assignee was `---` (decisions, 27 Nov 2026).
3. Touch the live site (`prompt.mysys.com.au`) in code, config, tests or commands; run the agent or the wrapper on live; log in to live from any test, command or seam; or read or set a live secret (`mysys_live_*`): only Joey does, on the Mac Mini. The only exceptions, with their limits, are in `SPEC.md` → Boundaries → Live site.
   Exception: Claude's read-only look in the laptop's built-in pane, Joey signed in with the read-only account (`SPEC.md` → Live site; decisions, 2 Dec 2026).
4. Send, reply to, forward or delete email; access Outlook.
5. Put a secret anywhere (code, config, docs, logs, screenshots, run output, chat). Secrets come from `PO_AGENT_<NAME>` env vars, else keyring service `po-agent`. Never use the name `ANTHROPIC_API_KEY` (except `tests/test_config_secrets.py`, which proves it's ignored).
6. Commit or copy out anything from `private/`, `logs/`, `state/`, traces, or a recording with credentials. Real client data never goes into a committed file, PR, issue or run output. Only exception: B1's 3 trial POs' internal numbers, PO numbers and test-site plns; their PDFs, addresses and client names stay in `private/` and MySys (`SPEC.md` assumption 2; decisions, 16 Oct 2026, D2). No Summit identifier is excepted: its PDFs, Note titles, addresses and real PO numbers stay in `private/summit/`; its company names, creators and staff user names may be committed (decisions, 23 Nov 2026). The desktop app's side-session notes (`~/AppData/Local/Claude-Data/<folder>/side-session-notes/`) are outside `private/` too: no real client data in them; point to the file in `private/` instead (decisions, 24 Nov 2026).
7. Start a write (Create New Task, or a Variation) before every check in scope has passed (`SPEC.md` → In the MVP).
8. Edit a test, fixture or expected result to make it pass. An intended behaviour change may change one in its own `test:` commit, with its `docs/decisions.md` entry (decisions, 6 Nov 2026).
9. Push to `main`, force-push, or merge any way except `/verify-pr`. PRs touching the guard (`guard.py`, `scripts/guard_check.py`), hooks (`.claude/hooks/`, `.claude/settings*.json`) or CI (`.github/workflows/`) are Joey's to merge.

<!-- Verification as numbered, checkable steps: how Claude proves a change works before saying it's done. -->
## Done means

1. `uv run scripts/check.py` passes; show its output.
2. Touched the readers or address rules → run `uv run pytest tests/seam1 -s` and show `false PROCEED: 0`, then the real-PO seam on the laptop.
3. Touched `mysys/` or the booker → the offline tests and CI are the proof; after Joey moves the `production` tag, check the first live hourly run's output against the change (decisions, 3 Dec 2026: no more B1 seam-2 runs on the test site; `tests/seam2/` stays, by hand only). Summit's proof is the offline tests and the real-PO seam, then Joey's live steps.
4. Review the diff against Must never, `SPEC.md` and `tasks/plan.md` at the depth its risk sets (`docs/workflow.md`, build loop steps 5-6). Important = breaks behaviour, writes a wrong value to MySys, leaks data or breaks a Must-never rule. At most five Nits.
5. Flag it when the change makes this file, `SPEC.md` or `docs/macmini-setup.md` out of date.

Do only what the task asks: no mutation probes (except refactor tasks: `/start-task` -> Refactor tasks), no second review round unless the fixes were large.

<!-- Team norms that apply to every task. Multi-step procedures (start a task, verify and merge a PR) live in skills, not here. Candidates to move to ruff/check.py: the print rule and the em-dash rule. -->
## How we work

- TDD: failing test first, show it fails for the expected reason, commit it as `test:` and carry on. A behaviour choice that is Joey's and not decided: take the safe side (writes less to MySys, or skips and returns the Note; never one that loosens a control), record it in `docs/decisions.md` as "Safe side, Joey to confirm" and keep going; ask him (plain words, your recommendation) only when no option is safe (decisions, 2 Dec 2026).
- Branch per task from up-to-date `main`; Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).
- A change to what the agent does in MySys or prints, or one that loosens a safety control, needs a dated `docs/decisions.md` entry plus the `SPEC.md` lines it changes, in the same commit.
- `.claude/` is Joey's to change by hand, except `.claude/skills/` (not `skills/verify-pr/`).
- Python 3.12, uv, ruff, pytest, pydantic, type hints. Only `src/po_agent/core/output.py` prints (`SPEC.md` → Code style).
- You may read `private/` to understand pages; test-site captures count as real data. Committed files use fake or redacted values; seam-1 fixture PDFs are generated fakes.
- Use a plain dash "-", not the em dash. Never hand-edit `uv.lock` or other generated files.
- An unrelated failure you notice: report it, don't fix it in this task.
- Friction (stale doc, broken script, missing env var, a blocked permission) or the same mistake twice: log it in `tasks/friction-log.md` instead of working around it, then walk the correction ladder (`docs/factory-handbook.md` §4): propose a hook, test or skill change that prevents it; add a line here only if none fits.

<!-- Index (progressive disclosure, HumanLayer's agent_docs pattern): each line says when to read the doc, so Claude loads details only when a task needs them. The docs already exist; no separate agent_docs/ folder, so nothing is copied and goes stale. -->
## Read before you start

Read the docs that match your task before changing anything:

- Building, running, Mac Mini: `SPEC.md` → Commands; `docs/macmini-setup.md`
- Tests and seams: `SPEC.md` → Testing Strategy; `docs/workflow.md` (build loop, review depth)
- Code layout and conventions: `SPEC.md` → Project Structure, Code Style
- Architecture and why: `docs/specs/spec.md` (v1 design), `docs/intent.md`; ADR-001 still describes the Claude reader dropped on 2 Nov
- MySys screens, locators, guard targets: `docs/screen-map.md`; `SPEC.md` → MySys screen rules
- Safety and real data: `SPEC.md` → Boundaries, Trial conditions, Real client data
- Production and go-live: `SPEC.md` → Production; `docs/demo-runbook.md`; alerts on the Mac Mini: `docs/ops-runbook.md`
- What's decided: `docs/decisions.md` (newest first); current task: `tasks/plan.md`, `tasks/todo.md`
- Skills: `/start-task`, `/verify-pr`, `/verify-po-agent` (offline proof that a run works, and the after-the-tag checklist), and the agent-skills plugin (always the full name, e.g. `/agent-skills:build`; bare `/plan` and `/review` are built-ins).
