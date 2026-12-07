# Spec: PO Agent MVP (test site, run on the office Mac Mini)

**Status:** **Approved by Joey, 15 Oct 2026** · v1.98 (moves only at a checkpoint, not per PR, from 2 Dec 2026; history: docs/spec-changelog.md)
**Active spec.** Build this first. The full v1 design stays in `docs/specs/spec.md` and is built after the MVP has proved the agent works (roadmap phase 2).
**Built from:** `docs/intent.md`, `docs/decisions.md` (wins if anything disagrees), `docs/specs/spec.md` v1.2, `docs/specs/ADR-001-po-agent-architecture.md` (Accepted), `docs/specs/ADR-002-po-agent-hosting.md` (Accepted, CEO decision 3, 15 Oct 2026).

## Assumptions

1. **Two profiles: test and live** (decisions, 10 Nov 2026, live profile). `config/test.toml` and `config/live.toml` each refuse any URL but their own site's host. Live is run only by Joey (launchd, on the Mac Mini), in the live order under [Production](#production); Claude never runs anything against live (CLAUDE.md Must never #3).
2. **The agent may read real client data** (Joey, 14 Oct 2026; CEO to confirm as decision 2). Real PO PDFs and view-only captures of live screens are used to understand the pages and to test the readers. They stay on Joey's laptop in the git-ignored `private/` folder, never in GitHub or on the Mac Mini during the MVP. **The 3 trial POs are real B1 POs too** (found 16 Oct 2026: the test site's 2609017B PDF is byte-identical to the live one). Joey keeps them as the trial POs: their internal numbers, PO numbers and test-site plns may appear in committed files and run output; their PDFs, site addresses, client names and other PDF content may not. The Mac Mini handles them only as the agent reads them from the test site. See [Real client data](#real-client-data).
3. **The trial runs on the office Mac Mini** (CEO decision 3, 15 Oct 2026; ADR-002 Option D, Accepted): a launchd job as a separate standard macOS user, secrets in that user's Keychain. ADR-002's gates all pass there, so no waiver is needed; the trial still follows [Trial conditions](#trial-conditions). Setup: `docs/macmini-setup.md`.
4. **ADR-001 holds for the clicks; its Claude reader is superseded** (decisions, 2 Nov 2026). The script does every click; two code readers (pdfplumber and pypdf) read the PDF and must agree, and the address is checked against MySys. No paid API, so the agent costs nothing per PO. On the Mac Mini a shell script (`scripts/macmini-run.sh`) starts the agent; no Claude session is involved.
5. **No state between runs** (Joey, 14 Oct 2026, kept for MVP scope). MySys is the state: a Solved Note is done, the duplicate check stops double bookings, and a skipped Note is simply checked again next run. The Mac Mini appends each run's short output to a log for Joey; the agent never reads it. One exception, read only: the hold re-check reads the safe trace's `booked` events back ([Production](#production) → Hold re-check; decisions, 11 Nov 2026, hold re-check); no trace, nothing re-checked.
6. **Production runs on the same Mac Mini** (CEO decision 3), after the CEO's go-live sign-off. The code stays host-agnostic: secrets from env vars or keyring, and nothing Mac-specific in `src/` (launchd and the wrapper live in `scripts/` and `docs/macmini-setup.md`).
7. **CEO decisions 1 and 3 are made.** Decision 2 is Joey's call pending the CEO's confirmation. Because the trial POs are real, it now gates the **first Mac Mini run that downloads a trial PO** (M3 on the Mac Mini); work on the laptop isn't blocked.
8. **Built on Joey's Windows laptop** in VS Code with Claude Code; Python 3.12 via uv; GitHub repo, public so the CEO can read it (the Mac Mini fetches it and runs the `production` tag; decisions, 25 Oct 2026; 9 Nov 2026, release pinning); Addy Osmani's agent-skills.

9. **Client 2, Summit Home (`summit`), phase 1** (decisions, 23 Nov 2026): live only, its own login and run, no test-site phase; everything above stays B1's unless [Client 2: Summit Home](#client-2-summit-home-summit-phase-1) says otherwise.

→ Correct any of these before `/agent-skills:plan`.

## Objective

Prove, early and cheaply, that the hybrid PO Agent does the admin's job on the MySys test site with no human help, unattended, from the office Mac Mini.

The MVP proves that:

- the Mac Mini can reach the test site from the office, log in and drive it with headless Chromium (the biggest unknown, so first)
- the two readers agree on 3 fake fixture POs and their mutations, on the 3 trial POs **and on a set of real B1 POs**, and never approve a bad one
- the script books each trial PO exactly as the SOP says and reads every write back
- a PO it shouldn't book goes back to the Agent Pool, and a non-`/048` Note is left untouched
- a second run creates, changes or links no task and solves no Note (see [MySys screen rules](#mysys-screen-rules) → Reruns)
- the agent costs nothing per PO: no paid API (decisions, 2 Nov 2026).

**Users:** Joey (builds and runs the trial); the CEO (reads the one-page MVP demo note). The PO admin isn't affected.

**The 3 trial POs, everywhere:**

| Client internal no. | Project | M0 walkthrough | Seam 1 | M4 first bookings | Seam 2 and S4 trial |
|---|---|---|---|---|---|
| 2609017B | pln_66935 | Full SOP by hand, then reset | Real-PO case (laptop, `-m real_data`) | Booked first | Booked |
| 2609034B | pln_66938 | Read-only screens | Real-PO case (laptop) | Booked | Booked; its fresh copy is the S5 skip case |
| 2610002B | pln_66940 | Read-only screens | Real-PO case (laptop) | Booked | Booked |

**These 3 are real B1 POs** (assumption 2). Their PDFs live only in MySys and `private/`; they are never committed, so CI's seam 1 runs on **3 fake fixture POs** generated in M2 (fake internal numbers such as `2600001B`, fake addresses, the B1 layout), plus mutated copies of those.

### In the MVP

| `docs/specs/spec.md` section | MVP |
|---|---|
| §2 processing order | Steps 0, 2 (with 2a), 3–4 and 6–12. The decision engine knows **both title rules** (test: the Note Pool's Subject/Note cell, which joins title and body, contains `<internal no>_048[_n].pdf`; live: title `[B1 Homes] Order <internal no>/048` at the start of the cell, and no different internal number elsewhere in it as `<internal no>_048[_n].pdf` or `<internal no>/048`, decisions, 24 Nov 2026) each profile uses its own (`title_rule` in its config; live: `live-b1-title`, decisions, 10 Nov 2026). On both, step 0 also needs the row's Project cell to read `---` (not linked). A test Note whose title has the live form must also agree on the PO number (`PO_MISMATCH`). Step 1 (skip list) is v1; step 5 (live sender check) is v1 |
| §2 step 2a (new) | After Assign, a Note window that shows a project button instead of **Link to Project** → skip `NOTE_ALREADY_LINKED` (final), before any download or write |
| §3 reading schema and skip reasons | All, except live-only checks; plus `NOTE_ALREADY_LINKED` |
| §2 step 8 project lookup | Exactly one **matching** row, by the match rule in [MySys screen rules](#mysys-screen-rules) → Project search: Company B1 Homes and Client Ref No. exactly `<internal no>` on both sites (live: one row per internal number, Client Ref No. the bare number, Joey's look, 10 Nov 2026; `/048` is in the Note's title, not the project); rows with any other value are ignored |
| §4 address check | The project's address in MySys gives the lot and street-and-suburb; the PDF's Job Address block must hold them ([MySys screen rules](#mysys-screen-rules) → Project address; decisions, 2 Nov 2026). MySys holds one address string, not separate fields |
| §2 step 10 duplicate check | **Stricter than v1:** any Compaction Test task on the project counts as a duplicate, whatever its PO number, because the project's task table doesn't show PO numbers (screen map row 07). The **test profile ignores Compaction Test tasks whose status is Cancelled** (`duplicate_ignores_cancelled = true`), because Joey resets the test site by cancelling tasks. Every other status, and every status on live, counts |
| §5 action guard + build check | All, plus the denylist and allowlist additions in [MySys screen rules](#mysys-screen-rules). It's cheap and it's the main safety control |
| §6 booker W1–W5 with read-back | All, with the values and read-backs in [MySys screen rules](#mysys-screen-rules). W2's task-detail read-back and W4's search and select as mapped in slice M0b.2 (screen map rows 19-20) |
| §7 second reader | **Replaced** (decisions, 2 Nov 2026): pypdf reads the PDF's text again. Its issuer, COMPACTION, PO number and Job Address label line (normalised) must equal pdfplumber's, else `READERS_DISAGREE`; no pypdf text → `PDF_UNREADABLE`. The address check runs on both texts; different results → `READERS_DISAGREE` |
| §8 run controls | `enabled` kill switch (at start and before every write step), Perth window, run cap, fresh login, assignee check **before W1 and W4** (D7), the **stale-Note stop** at run start (D6), **stop the run on the first unexpected screen or failed write** |
| Skip → back to pool | Through **Assign** with the pool as assignee (C3 answered yes, 16 Oct 2026); exact steps in [MySys screen rules](#mysys-screen-rules) → Note window |
| `reader_mode` | Gone: one code-only mode, and no Claude setting in config, CLI or secrets (decisions, 2 Nov 2026; task 2.5b) |
| `--decide-only` | Runs every check, returns each Note to the pool, books nothing. Used before the first booking |

### Deferred to v1 (after the MVP demo)

| Deferred | MVP behaviour instead | Why it's acceptable on the test site |
|---|---|---|
| Skip list and 24 h retry of `PROJECT_NOT_FOUND` | Nothing persisted. A skipped Note is checked again every run | Same answer each time; costs nothing |
| Partial-write auto-resume | `ALERT PARTIAL_WRITE`, Note **left assigned to the agent**, run stops (exit 1). Joey finishes it by hand. Until he does, every later run stops at the start (the stale-Note stop, D6), so one systematic bug can't leave a half-booked Note every hour | Duplicate check blocks a second task anyway |
| `STOP` file written by the agent after an accuracy breach | `ALERT ACCURACY_BREACH`, Note **left assigned to the agent**, so the stale-Note stop (D6) holds every later run until Joey clears it; exit 3. Joey unloads the Mac Mini's launchd job and sets `enabled = false`; Joey decides the restart once the cause is fixed, with no CEO approval (decisions, 3 Dec 2026, No CEO approval to restart) | Joey is told by the GitHub alert issue |
| Email/Teams alerts | `ALERT` lines; the Mac Mini's run script opens a GitHub issue labelled `po-agent-alert` (GitHub emails Joey) | — |
| Circuit breaker (3 failures) | Stricter: the first unexpected screen or failed write stops the run | — |
| Single-run lock, start-of-run sweep | **Run lock** (decisions, 21 Nov 2026): an OS file lock on `state/run-<site>.lock` (`core/runlock.py`; Summit's is `state/run-<site>-summit.lock`, so a B1 run and a Summit run don't block each other: task 9.5, decisions, 23 Nov 2026, separate run), taken before anything else touches disk or MySys and held until the process ends; a run that finds it held does not start (INFO `run lock held: run not started`, exit 0, no ALERT), unless the holder began over an hour ago (ALERT `RUN_LOCK_STUCK`, exit 1). The OS frees it if the process dies. It is per site and per checkout (the Mac Mini has one); the laptop test-site and the live job use different sites, so both keep running. Instead of the sweep, the stale-Note stop (D6): a Pending Note still assigned to the agent stops the run before any Note is taken | Runs take minutes and are hourly; launchd never starts the job while it's still running; don't start a manual run near :07 |
| Daily log files and 90-day retention | Full detail only in local runs with `--detailed-log` (`logs/`, git-ignored; the Mac Mini never passes it). The Mac Mini appends the short run output to `~/Library/Logs/po-agent/runs.log`, and writes the safe trace (allowlisted fields only, one file per day, 90 days; [Production](#production) → Safe trace, 7.3) | MVP runs only touch the test site |
| Sender check (C6) | Not built. The live profile was built in G.3 (decisions, 10 Nov 2026) | — |
| Duplicate check by PO number | Any non-Cancelled Compaction Test task on the project → `DUPLICATE_TASK` | Only costs coverage on projects with an older compaction task; v1 reads PO numbers from the task detail screen |
| Note Pool paging | Page 1 of the filtered list only (50 rows by default; on live, B1's list as narrowed by its `/048` search, decisions, 7 Dec 2026); more pages is `ALERT MORE_PAGES`, exit 1, before any Note is taken (7.2) | The test site's Agent Pool holds a handful of Notes |

## Tech Stack

As `docs/specs/tech-stack.md`: Python 3.12 (uv, locked), Playwright for Python with Chromium (headless on the Mac Mini, headed on the laptop), pdfplumber (text layer only), pypdf (the second reader), pydantic v2, pytest, ruff, mypy, `zoneinfo`, `tomllib`, `keyring`.

**Host for the MVP:** the office Mac Mini (CEO decision 3). A standard macOS user `poagent` runs `scripts/macmini-run.sh` from a launchd LaunchAgent at 7 minutes past each hour, 07:07–17:07 Monday–Friday, clock on Australia/Perth. FileVault on; no Claude Code for that user. Exact steps: `docs/macmini-setup.md`.

**Secrets:** one function reads `PO_AGENT_<NAME>` from the environment first (CI and tests), else keyring service `po-agent` (laptop: Windows Credential Manager; Mac Mini: `poagent`'s login Keychain).

| Secret | Env var | keyring name |
|---|---|---|
| MySys test username | `PO_AGENT_MYSYS_TEST_USERNAME` | `mysys_test_username` |
| MySys test password | `PO_AGENT_MYSYS_TEST_PASSWORD` | `mysys_test_password` |

The Mac Mini wrapper (not the agent) reads one more: the Healthchecks.io ping URL, `PO_AGENT_HEALTHCHECKS_PING_URL` (tests only), else keychain item `healthchecks_ping_url` of service `po-agent` (decisions, 19 Nov 2026). A Summit run reads its own instead, `PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT` (tests only), else keychain item `healthchecks_ping_url_summit`, never B1's (task 9.15); an Agent 3 run `PO_AGENT_HEALTHCHECKS_PING_URL_SUMMIT_VARIATION` (tests only), else keychain item `healthchecks_ping_url_summit_variation`, never another client's (task 10.11).

No Anthropic key: the Claude reader was dropped (decisions, 2 Nov 2026). `ANTHROPIC_API_KEY` is never read.

## Commands

```text
Install:             uv sync --locked
Browser (laptop):    uv run playwright install chromium
Check (= CI):        uv run scripts/check.py        healthy: last line "check: all passed", exit 0
Quick check:         uv run scripts/check.py --quick <test paths>   fast steps + only those tests; not the gate
Run seam, test site: uv run pytest tests/seam2 -m testsite   always serial (never -n)
Spike (read-only):   uv run po-agent spike --site test       login, filter Agent Pool + Locked, list eligible Notes
Screen mapping (M0): playwright-cli open --headed "<test-site URL>"   Claude opens it; YOU log in and click; Claude runs snapshot / screenshot
Real-PO seam (laptop): uv run pytest tests/seam1 -m real_data   uses the main checkout's private/fixtures (or SEAM1_PRIVATE_DIR); skipped when absent, an error with -m real_data; never in CI
Decide only:         uv run po-agent run --site test --decide-only
Real run:            uv run po-agent run --site test
Supervised demo:     uv run po-agent demo --site test --headed [--until-check]   one PO, Enter before every write (decisions, 27 Oct 2026)
Secrets pre-flight:  uv run po-agent preflight --site test|live [--client b1|summit|summit_variation]   secret names and ok / not set / malformed / store unavailable, never values; no login, no network; exit 2 if any is not ok (decisions, 20 Nov 2026, secrets pre-flight)
Link probe:          uv run po-agent demo --site test --probe-link   opens Choose Project, searches, snapshots, selects nothing (decisions, 28 Oct 2026)
Laptop extras:       --headed (watch the browser), --slow-mo 500, --detailed-log (JSON lines in logs/)
Mac Mini (poagent):  scripts/macmini-run.sh run|spike|decide-only test|live [summit|summit_variation]   site required; fetch, enabled from config/<site>.toml (and the named client's own file) on main, production tag, sync, run, log, alert
Live (Joey only):    on the Mac Mini, through the wrapper or launchd (`run live`); never from the laptop, never by Claude (Must never #3)
Mac Mini run now:    launchctl kickstart gui/$(id -u)/au.com.prompteng.po-agent   (Summit's job: au.com.prompteng.po-agent.summit; Agent 3's: au.com.prompteng.po-agent.summit_variation)
Mac Mini status:     cd ~/po-agent && uv run --no-sync scripts/macmini_status.py [--since HH:MM]   read-only, per client: job loaded, last run, today's slots vs runs.log (a job not loaded: not scheduled; --since: slots before HH:MM left out, after a job was loaded again), ALERT kinds, NOTE outcome + reason counts, a reason repeated in every run (needs a person); overall OK exit 0 / ATTENTION exit 1; never a Note ID (docs/ops-runbook.md section 2a)
```

`scripts/check.py` runs, in order, stopping on the first failure: `ruff format --check --no-cache .` → `ruff check --no-cache .` (no cache, so a stale local result can't pass what CI fails; decisions, 24 Nov 2026) → `mypy` (files and flags in pyproject `[tool.mypy]`; decisions, 20 Nov 2026) → `python scripts/guard_check.py` → repo data check (nothing tracked in a folder named `private/`, `logs/`, `state/`, `.state/`, `traces/`, `secrets/`, `.env/` or `.playwright-cli/`, at any depth; no `.env` or `.env.*` file and no `config/live*.toml` other than the committed `config/live.toml`, at any depth; no `.pdf` outside `tests/seam1/fixtures/pdfs/`; no image (`*.png`, `*.jpg`, `*.jpeg`, `*.webp`, `*.gif`); no trace or capture file (`*trace*.zip`, `*.har`, `*.webm`); folder names and extensions in any case) → conflict markers (no tracked text file with a line starting `<<<<<<<` or `>>>>>>>`, or `=======` between them) → `pytest tests -m "not live_claude and not testsite and not real_data" -n auto --maxprocesses 12 --dist load` (pytest-xdist, at most 12 workers; decisions, 19 Nov 2026). If that run fails and every failed test failed on a Playwright `TimeoutError`, just those tests run once more, serially, and the step passes only if they all pass ("rerun after timeout"); any other failure is never rerun (decisions, 25 Nov 2026, Checkpoint S-A friction decisions). The full check runs one at a time on a machine: before its first step it takes an OS file lock (`po-agent-check.lock` in the user's temp dir), waits up to 30 minutes printing the holder's PID, worktree and start time, then fails "at check lock"; the OS frees the lock when its holder dies, and a lock file that can't be opened runs the check unlocked. `--quick` and `--repo-data-only` take no lock (decisions, 27 Nov 2026, friction rows). `--quick <test paths>` runs the same first five steps, then pytest on only those paths with the same marker filter (in parallel past 50 selected tests); it is an inner-loop check, not the gate. `-n` is never in pyproject `addopts`, so a plain `uv run pytest` stays serial, and `tests/xdist_guard.py` (registered by `tests/conftest.py`) fails every `testsite` test in setup, before any fixture, inside any xdist worker, and stops a `-n`/`--tx` run that selects one at collection (incl. `--collect-only`).

**Screen mapping with Playwright CLI** (`@playwright/cli`, M0 and whenever a screen changes; laptop, test site only). Joey opens a headed browser and does every click and every typed value himself, including the login. Claude Code only **observes**: `playwright-cli snapshot` (the accessibility tree, with the role and name of every element, which is what the guard's lookups use), `screenshot`, `find` and `generate-locator`. Claude never runs a command that acts on the page (click, fill, type, press, hover, check, select, upload, drag, drop, eval, run-code, dialog, goto, reload), saves state or cookies, or lists network requests; `.claude/settings.json` denies them and, from M1, the `guard_bash.py` hook allows only the observe commands. `.playwright/cli.config.json` keeps the browser profile in memory, blocks the live origin and writes output to `private/captures/test/`; `.playwright-cli/` (snapshot files) is git-ignored. Fallback if Node.js can't be installed: the classic recorder that ships with Playwright for Python (`playwright codegen`), plus screenshots.

**Exit codes:** 0 run finished (bookings and skips are normal; so is a `HOLD_LOST` alert) · 1 run stopped (unexpected screen, Note Pool more pages, failed write, partial write, guard refusal, run lock held over an hour) · 2 config, secrets or login problem · 3 accuracy breach.

## Project Structure

```text
SPEC.md                         active spec (this file)
CLAUDE.md                       rules for every Claude Code session
tasks/plan.md, tasks/todo.md    written by /agent-skills:plan
pyproject.toml, uv.lock         [project.scripts] po-agent = "po_agent.cli:main"
src/po_agent/
  cli.py                        argument parsing; maps errors to exit codes
  core/                         reusable for the next MySys automations
    config.py                   load + validate config/<site>.toml (test, live); each refuses any host but its own (TEST_HOST, LIVE_HOST); and config/clients/<client>.toml (summit only, task 9.3)
    secrets.py                  PO_AGENT_* env var, else keyring; one MySys pair per site and client (Summit: live only); `inspect` = status only, for the pre-flight
    output.py                   the ONLY module that prints (stdout contract below)
    runlog.py                   detailed JSON-lines log to logs/ (only with --detailed-log), its one traceback writer; feeds the trace
    trace.py                    the safe trace (7.3): allowlisted fields only, one file per day, 90 days
    run.py                      Note loop over the client's jobs, RUN_SUMMARY; asks the run's client (client.py), imports no client package
    client.py                   the client interface (task 9.4; ADR-003 decision 2): Note Pool filters, jobs from list eligibility (one Note or two, task 10.3), NOTE line PO, body rule, project rule, decide, Documents Type, return target, write path (task 10.3); core/ imports no client package except demo.py (tests/test_mysys_client_free.py)
    demo.py                     supervised demo: one trial PO, Enter before every write (decisions, 27 Oct 2026)
    controls.py                 kill switch, Perth window, run cap, before_write, assignee check, stale-Note stop
    errors.py                   typed errors, their exit codes and ALERT kinds
    models.py                   shared models (pydantic): Note Pool row, Note window, project lookup, SkipReason, Skip, Proceed (ADR-003 decision 2); NotePoolFilters and ProjectRule, the client values `mysys/` takes (decision 3)
  mysys/                        reusable and client-free: no client import or constant (ADR-003 decision 3; tests/test_mysys_client_free.py)
    guard.py                    action guard: vet() resolves and allows or refuses; act() is the ONLY code that clicks, types, ticks or uploads
    driver.py                   login, navigation, reads; writes only through guard.py
    booking.py                  the demo's screens, Note to Solved, proven on the test site 28 Oct 2026; the base for the booker (4.1-4.5)
    booker.py                   W1-W5 with read-back, shared by every client: the project rule from the caller, the Creator and the Documents file name from the Proceed (moved from b1/, task 9.2)
    tasks.py                    the project's Tasks table: Compaction Test rows, live tasks, the new task (moved from b1/reader_rules.py, task 9.2)
    wait.py                     every MySys wait and timeout: poll until true, read until settled, the one retry of an opening click (refuses any other action)
  b1/                           rules for this automation
    models.py                   B1's models (pydantic): Reading, B1Proceed (the /048 PO and file name)
    reader_rules.py             the code readers (pdfplumber and pypdf + patterns)
    readers.py                  both readers' texts as one value; the two-readers rule (agreement, address check on both)
    address.py                  normaliser + address check against the project's address
    decision.py                 decision engine = seam 1; no browser code (calls the project lookup it is given); B1's values for `mysys/`: Note Pool filters (the pool, Locked), the body rule (ends with the file name), B1ProjectRule
    client.py                   B1 as the run loop's client (core/client.py): step 0 on the Note Pool rows, its values from config/<site>.toml
  summit/                       Summit Home's rules (Client 2); no browser code, as b1/
    client.py                   Summit as the run loop's client: its Note Pool filters and list eligibility (task 9.11), the peek's values and decision (9.12), the return target (9.13), the W2 Documents Type (9.14)
    eligibility.py              Summit's list eligibility on the Note Pool rows: sender, `---`, the assignee rule, the title shape
    reader_rules.py             Summit's PDF patterns on both code readers' text (company line, PO, COMPACTION TEST item row)
    company.py                  a company name or alias -> its creator-table row (trimmed, case-insensitive, whole name)
    decision.py                 Summit's decision engine = seam 1; no browser code (calls the project lookup it is given)
    models.py                   SummitProceed (the full PO, original assignee, Project Creator, the Documents names)
  summit_variation/             Agent 3's rules (Summit variations); no browser code, as summit/
    reader_rules.py             Note A's PDF patterns on both code readers' text: Summit's company line and PO, the items block's case a / case b (task 10.4)
    decision.py                 Agent 3's decision engine = seam 1; no browser code (calls the project lookup it is given; task 10.7)
    models.py                   VariationProceed and VariationTarget: both Notes, the case, the full PO, the target tasks as peeked and their stage owners; not the shared Proceed (task 10.7)
config/test.toml                test-site profile; no secrets
config/live.toml                live profile; no secrets; ask-first for Claude (protect_paths)
config/clients/summit.toml      Summit's client values and creator table (Client 2 -> The separate run); no secrets
scripts/check.py                the one check command
scripts/guard_check.py          fails if browser action calls appear outside mysys/guard.py
scripts/macmini-run.sh          Mac Mini wrapper `<mode> <test|live>`: fetch, enabled from config/<site>.toml on origin/main, check out the production tag, uv sync, run, append to runs.log, alert issue without Note IDs
scripts/au.com.prompteng.po-agent.plist   launchd job (Mon–Fri 07:07–17:07), `run live` after go-live
scripts/macmini_status.py       read-only status on the Mac Mini: one client table (CLIENTS), schedules from the job plists, runs from runs.log, `launchctl print`; prints no PO data
tests/seam1/                    decision seam; fixtures/ = generated fake PDFs + case files (never a real or trial PDF)
tests/seam2/                    run seam on the test site (marker testsite)
tests/fakes/, tests/conftest.py offline fakes of MySys (the driver seam's FakeMySys, Playwright helpers) and their shared fixtures
private/                        GIT-IGNORED, laptop only: real data
  pdfs/                         real B1 PO PDFs, including the 3 trial POs
  fixtures/cases.toml           expected results for real POs and the 3 trial POs, entered by Joey from MySys
  captures/                     Playwright CLI snapshots and screenshots (test), live screenshots
docs/                           intent, decisions, workflow, Mac Mini setup, screen map, v1 spec pack
.claude/settings.json, hooks/   permissions (incl. the Playwright CLI deny list; routine git and gh allowed, data-deleting git and gh api writes denied, other risky git and gh ask, decisions 19 Nov 2026) and hooks (added in M1; protect_paths writes outside the repo only to ~/.claude/plans/, the project memory folder, <temp>/claude/ and the desktop app's side-session notes folder (decisions, 24 Nov 2026); inside a Claude Code worktree at .claude/worktrees/<name>/ the repo rules apply from that worktree's root, decisions 30 Oct 2026)
.claude/agents/                 sub-agents: pr-reviewer (high-risk second-model review; a dormant PR gets the medium review instead, docs/workflow.md step 6), doc-reader (the advisor's read-only reader; tests/test_agents.py)
.playwright/cli.config.json     Playwright CLI config for screen mapping (in-memory profile, live origin blocked)
.github/workflows/check.yml     CI: uv sync --locked, check, gitleaks; no secrets
```

`config/test.toml` (shape; values confirmed in M1–M2):

```toml
site = "test"
base_url = "https://test-prompt.mysys.com.au/index.php?option=com_cweb&view=management&tmpl=component"
pool_name = "Agent Pool"
agent_user_name = "Agent 1 (B1 Homes)"   # display name, renamed on the test site too (decisions, 1 Dec 2026); login unchanged
title_rule = "test-body-filename"
enabled = true                    # kill switch: false on main → next run exits before login
duplicate_ignores_cancelled = true   # test only: Joey resets the test site by cancelling tasks; never true on live
max_notes_per_run = 10           # MVP values; v1 defaults are 25 Notes / 12 minutes
max_run_minutes = 12
run_window = { days = "Mon-Fri", start = "07:00", end = "18:00", tz = "Australia/Perth" }
stale_read = "note_pool"          # the stale-Note read: the Note Pool at All Users (live: "my_notes")
project_document_type = "Client Documents"   # W2: the Type of the new task's row in the project's Documents tab
trace_dir = "~/Library/Logs/po-agent/trace"   # the safe trace (7.3): written only where ~/Library/Logs/po-agent exists (the Mac Mini)
```

`config/live.toml` differs in (decisions, 10 Nov 2026, live profile): `site = "live"`, `base_url` on `LIVE_HOST`, `pool_name = "PO Allocation Pool"`, `title_rule = "live-b1-title"`, `enabled = false` (flipped by its own PR just before the live spike, then the `production` tag moved to that merge commit, since the agent reads `enabled` from the tagged commit too), `duplicate_ignores_cancelled = false` (required on live), `max_notes_per_run = 10` (hourly runs, G.8; the watched G.7 runs took 1; decisions, 12 Nov 2026, G.8), `stale_read = "my_notes"` (decisions, 10 Nov 2026, My Notes), `project_document_type = "Client Documents"` (as on test; decisions, 12 Nov 2026, upload to Documents). `agent_user_name = "Agent 1 (B1 Homes)"`: Joey renamed the display name on live (login unchanged; decisions, 30 Nov 2026, live Agent 1 renamed), and the test site's account carries the same name since 1 Dec 2026, so both files have it (decisions, 1 Dec 2026, test-site Agent 1 renamed).

## Code Style

Python 3.12, ruff format and ruff check (pyproject `[tool.ruff.lint]`: a catch-all `except` keeps `# noqa: BLE001 - <reason>`, an unused `noqa` fails, `po_agent` is always first-party; decisions, 24 Nov 2026), type hints throughout, checked by mypy with the pydantic plugin on `src` and `scripts` (strict flags for every module listed in the pyproject override; add each new module there; no `# type: ignore` without an error code and a reason), pydantic models at every boundary, small pure functions in `b1/`. Every MySys write is a **named guarded action** on one element inside its window (see [MySys screen rules](#mysys-screen-rules) → Windows and locators), found by accessible role and name, or by its visible label where the screen map marks the field weak, then read back:

```python
# src/po_agent/mysys/booker.py
def set_po_number(guard: ActionGuard, task_form: Locator, po_number: str) -> None:
    field = field_by_label(task_form, "PO Number", role="textbox")   # weak: no accessible name (screen map row 09)
    guard.act("set_po_number", task_form, field, po_number)   # vet() first: refuses if not allowlisted, denylisted, or not exactly one match
    if field.input_value() != po_number:
        raise WriteNotStarted("PO Number did not read back as expected")
```

- Names: `snake_case` functions, `PascalCase` models and errors, skip reasons exactly as in `docs/specs/spec.md` §3.
- Typed errors (`UnexpectedScreen` and its `MorePages`, `WriteNotStarted`, `PartialWrite`, `AccuracyBreach`, `GuardRefusal`, `LoginFailed`, `ConfigError`) in `core/errors.py`; each class declares its exit code and its ALERT kind, and `cli.py` reports them. Their messages come from fixed templates plus identifiers only, never page text or a Playwright message (which can quote an address).

**Run output (stdout) contract.** The Mac Mini's run log and alert issues are built from this, so it is short and holds no PDF text, addresses, Note bodies or Claude readings:

```text
INFO  <progress message, no PO data>
NOTE  {"note_id": "...", "outcome": "booked|skipped|untouched|partial", "reason": "ADDRESS_MISMATCH",
       "field": "street", "po_number": "2609034B/048", "pln": "pln_66938", "task_id": "...",
       "tokens_in": 0, "tokens_out": 0, "cost_aud": 0.0}
ALERT <PARTIAL_WRITE|ACCURACY_BREACH|GUARD_REFUSAL|UNEXPECTED_SCREEN|MORE_PAGES|HOLD_LOST|LOGIN_FAILED|CONFIG|RUN_LOCK_STUCK> {"note_id": "...", "step": "W3", "detail": "<no PO data>"}
SECRET {"name": "mysys_test_password", "status": "ok|not set|malformed|store unavailable"}   (preflight only)
RUN_SUMMARY {"run_id": "...", "site": "test|live", "client": "b1|summit|summit_variation", "mode": "run|decide-only|spike|demo|preflight", "seen": 0, "eligible": 0,
       "booked": 0, "skipped": 0, "partial": 0, "duration_s": 0, "tokens_in": 0, "tokens_out": 0,
       "cost_aud": 0.0, "exit_code": 0}
```

- `outcome` values beyond a skip reason: a decide-only Note that would have been booked is `"outcome": "skipped", "reason": "DECIDE_ONLY"` (Summit's, never taken: `"outcome": "untouched"`, Client 2 -> The peek; every Summit skip is `untouched` too); a Note a person took mid-run is `"outcome": "untouched", "reason": "NOTE_TAKEN"`. These are run-output values only, not skip reasons in the decision engine.
- **Run mode (4.5; decisions, 5 Nov 2026, run mode):** a booked Note is `"outcome": "booked"` with `po_number`, `pln` and `task_id`. A Note stopped from the Submit click on (`PARTIAL_WRITE`, `ACCURACY_BREACH` or `GUARD_REFUSAL` with step W2-W5; a Ctrl+C there is `PARTIAL_WRITE`) has no NOTE line: its ALERT names it, RUN_SUMMARY's `partial` counts it, it stays with the agent and the run stops. `"outcome": "partial"` is not printed in the MVP. A Note a person took before the W1 check is `untouched` / `NOTE_TAKEN`; its browser context is closed and the next Note runs in a fresh browser.
- Run-control `INFO` lines (3.5), each ending the run with exit 0 unless noted: `kill switch on: run not started` (any mode, before secrets or a browser), `outside the run window: run not started` (`run` and `run --decide-only` only), `kill switch on: run stopped` (switched off before W1 or W2: the Note is returned first), and `run cap reached: <n> notes left for the next run` (the run goes on to its summary; Agent 3's reads `jobs left`, task 10.9).
- **Secrets pre-flight (decisions, 20 Nov 2026, secrets pre-flight):** `po-agent preflight --site test|live` prints one `SECRET` line per MySys secret of that site (name and status word only: `ok`, `not set`, `malformed` = leading or trailing whitespace or a control character such as a pasted newline, or `store unavailable` = the Keychain can't be read), then `INFO  preflight: secrets ok` and exit 0, or `ALERT CONFIG` with the fixed detail `secrets not ready` and exit 2. It reads no config and opens no browser or network connection, so it never logs in; no value, length or other property of a value is printed. The wrapper and launchd don't run it. On the live site only Joey runs it, on the Mac Mini (it reads the live secrets; Must never #3 is unchanged).
- **Silent skips and more pages (7.2; decisions, 5 Nov 2026):** the run stops on its first `UNEXPECTED_SCREEN` (exit 1), so a MySys screen change can't skip every Note quietly; there is no separate all-skipped alert, and business skips (`NOT_B1`, `DUPLICATE_TASK`, ...) never alert. A Note Pool with a second page, which is never read, prints `ALERT MORE_PAGES` (fixed detail, no `note_id`) and exits 1 before any Note is taken: in `run` and `run --decide-only` from the stale-Note read (D6), which lists every Pending Note and so has a second page whenever the eligible read does; in `spike` from the eligible read, after its counts line. A typed error raised later has its own exit code (none can follow, since the run stops).
- **Hold re-check (decisions, 11 Nov 2026, hold re-check):** `ALERT HOLD_LOST {"note_id": "<the booked Note>", "step": "hold_check", "detail": "booked task not on hold"}` (or `"booked task not found"`), one per task, then `INFO  hold re-check: <n> checked, <m> not on hold` and, past 10, `INFO  hold re-check cap reached: <n> tasks not checked`. No pln or task number in the line. The run goes on: exit 0 unless something else stops it. Nothing is printed when the trace lists no booking.
- **Alert issues (audit N4; decisions, 10 Nov 2026, live profile):** the repo is public, so the wrapper's alert issue body carries the ALERT lines without `note_id`: the JSON key and the detail's `note_id=<id>` are cut, and a line that still names one keeps only `ALERT <KIND>`. `runs.log` on the Mac Mini keeps every line whole; the Note is found there (`docs/ops-runbook.md`).
- `run_id` = UTC start time plus 4 random hex characters (e.g. `20261016T013507Z-3fa2`), made before the config is loaded, so even an exit-2 `RUN_SUMMARY` has one. `RUN_SUMMARY` is always the last line, even after a crash.
- **Nothing goes to stderr.** An unexpected exception becomes `ALERT UNEXPECTED_SCREEN` with a fixed detail; its traceback goes to `logs/` only with `--detailed-log` (`core/runlog.write_traceback`, for any error that ends the run), else nowhere, because Playwright's error text can quote page content.

Never print or log a secret, the environment, cookies or browser storage state. PDF and Note text are untrusted data.

## MySys screen rules

What the driver and booker do on each screen, built from `docs/screen-map.md` v1.17 (row numbers below). Every screen the MVP uses is mapped.

**Windows and locators**
- Every locator is scoped to its floating window, found by its heading: `Note <note id> - …` (a pln appears in it after linking), the project heading starting `<pln> `, `Create New Task`, `Hold Task: <task no>`. Minimised windows stay in the page, so an unscoped locator can match a hidden copy.
- Inside a window, an element is found by accessible role and **exact** name (a substring "Hold" would also match "Un-Hold"), or, for a field the screen map marks **weak** (open item 8), by its visible label in that window (`field_by_label` in `mysys/driver.py`), (the innermost element in that window holding the exact label text and the control: every Create New Task field sits in its own label block, rows 08-09), or by the row-26 anchor in the screen map: the Note Pool filters by their fixed `name` attribute (`filter_allocation_pool_id`, `filter_lock_status`, `filter_status`, `filter_user_id`, ...), the Note window's lists as "the select in this window that contains the option `--Select User--`" / "`--Select Pool--`", the Note Pool panel as the one holding **New Note** and **Search/filter**, the Projects panel as the one holding the label **Search**, **Reset Filter** and the option **All Projects**. Never generated ids (`#project_list_<digits>`, `p_<digits>`, `…_s_po_1_6`) or position-only locators (`nth`, `:nth-child`). Zero or more than one match → guard refusal. `guard.act()` acts on the element `guard.vet()` resolved, never a second lookup, so a hidden copy is never the one acted on.
- The agent never clicks a window's Close, Maximize or Minimize, or a taskbar entry. **Between Notes the driver reloads `base_url`** (a navigation, not a click) so no window is left open; if the reload shows the login page, it logs in again. A half-filled form is still abandoned by closing the browser context.
- **Moving between windows** (rows 25, 27, 28): an open Note window stays on top when the Projects tab opens and covers the results, so the agent never goes from the Note window to the Projects panel directly. After the Note-window steps (assign, step 2a, attachment count, download) it **reloads `base_url`** (every window closes, nothing in MySys changes), clicks **Project** (after a reload the tab bar is hidden until then) → **Projects**, searches and opens the project. To get back to the Note it reloads again and reopens it from the Note Pool ("Finding a Note again"). A reopened Note window is a fresh one: Send Email Notification is ticked again and the user list pre-selects the agent. Opening a project that is already open gives the same single window (row 28), but the agent always reloads first anyway.
- A banner "Your internet connection appears to be disconnected ..." may show the whole time (screen map, How MySys behaves); the agent ignores it and relies on its read-backs.
- No key presses: after Assign, focus lands on **Unlink** (row 04). The one exception: **Enter** in the Projects panel's "Search..." and in Choose Project's "Search/filter", through the guard's `press` kind (Joey, decisions 28 Oct 2026).

**Guard additions** (on top of `docs/specs/spec.md` §5)
- **Denylist:** any element whose accessible name or own text contains `close` (case-insensitive), and from Agent 3 also `complete` (the Active Stage's Complete; the pool "Completed Layout" too: decisions, 1 Dec 2026, Agent 3 guard; except the Active Stage owner reading exactly "Completed Layout" for `open_stage_owner`: decisions, 3 Dec 2026, Agent 3 V.4, approved by Joey's merge of PR 261, 4 Dec 2026). This blocks the "close" cell of the Documents and PO Documents tables (removes the PDF), the Task Client "close" (clears the client), and every window Close. The denylist is checked against the acted-on element itself, not the text of the window around it.
- **Denylist on a `<select>`** (D5): the select's own name plus the label of the option being chosen, never every option's text. So the Note Pool's Discard status option is refused, and a user elsewhere in the list whose name contains a denylisted word doesn't block Assign.
- **Allowlist:** log in (username, password, "Log in") and the module navigation (Project top tab, Note Pool, Projects sub-tab, and on live My Notes: `open_my_notes` only on the element whose text is exactly "My Notes"; decisions, 10 Nov 2026, My Notes); select user / pool in the Note window's lists (including the `--Select User--` placeholder); search the Note Pool by Note ID, and on live B1's `/048` (decisions, 7 Dec 2026), and press its **Refresh** button (row 27); open the new task's detail screen by its details row and go back with the project window's select set to "-- Select Task --", and the project window's **Documents** and **Tasks** buttons (all read-only, row 19; `open_new_task_detail` only on a table cell, `back_to_project` only to the option "-- Select Task --", `open_project_documents` / `open_project_tasks` only on the button with that exact name); in Choose Project, its Search/filter and the result's `pln_…` cell (row 20; `link_select_project` only on a table cell, Joey, 4 Nov 2026). Demo only (decisions, 27-28 Oct 2026): `move_pointer_off_menu` (the guard's only pointer move: no click, onto a list's status line below the header, after a Project menu choice), and `submit_project_search` / `submit_link_search` (Enter in the two project search boxes, the guard's only key press).
- **The one Unlink** (Summit's `---` return; Joey, decisions 27 Nov 2026): `unlink_assignee`, a click only on the visible, enabled button whose `data-bind` is exactly `click: unlinkUser, disable: !can_assign_note()` and whose text is exactly "Unlink", inside the block of the Note window's one "Assignee:" label (the "Current Assignee Section", screen-map row 30), the window's only element with that binding. The denylist spares the word "unlink" for this action only; every other denylisted word still refuses it, any other action on that button is still `DENYLISTED`, and the project's Unlink, a pool's (`unlinkPool`) and any other Unlink stay refused.
- **Refusal tests on the real site** (D3) call `guard.vet()` only, which has no action code, so nothing can be pressed; `guard.act()` refusing is tested offline on local HTML.

**Note Pool (row 01)**
- Filters: Assigned Pool = `pool_name`, Locked/Unlocked = **Locked** (the captures show the trial Notes listed under Locked). Every other filter stays at its default; Status stays **Pending** and is never set. Each filter is read back, and Search/filter must read empty (a Note ID left there would hide every Note). **B1 on live** then searches `/048` (`b1/decision.py` `pool_search`; fill -> Refresh, as below) and reads back again before any row is read: Search/filter reads exactly `/048`, every other textbox is empty and every filter still reads as set; else `UNEXPECTED_SCREEN`. The search only narrows the list (the same orders' `/023` and `/025` Notes leave it, so they no longer fill page 1): step 0 and the paging check run unchanged on the narrowed list; a Note the search hides is only not booked, and a Note it keeps that isn't B1's `/048` (the search may also match a Note's body; not mapped) is left untouched by step 0. The test site searches nothing (its rule reads the body's `<n>_048.pdf`, which `/048` would hide). Summit and Agent 3 search nothing (decisions, 7 Dec 2026, B1 pool search).
- **How the list reloads** (row 27): changing a filter select reloads the list by itself. Search/filter does **not** search on `fill` alone: the search runs when focus leaves the box. So a search is: `fill` → click the panel's **Refresh** → wait up to 15 s for the footer "Page 1 of 1(N Items)" (or "No record could be found.") → read. If the number of table rows differs from N (Refresh plus the focus change can add the same rows twice), click Refresh once more and read again; still different → `UNEXPECTED_SCREEN`. After any filter change the driver waits for the footer the same way before reading.
- **What persists** (row 27): a page reload keeps every filter and the Search/filter text; a fresh login resets them all to their defaults with Search/filter empty. Every run logs in fresh, so the list read at run start sees the defaults; within a run, the driver always sets and reads back the filters it needs instead of trusting what a reload kept.
- Eligible (step 0, list only): the Subject/Note cell matches the title rule, the Project cell reads `---` **and** the Assignee cell reads `pool_name` (so a person's Note is never taken, even if the pool filter didn't apply). A cell naming two different internal numbers is not eligible on either site: on test, two different `<internal no>_048[_n].pdf`; on live, a number in the body as `<internal no>_048[_n].pdf` or `<internal no>/048` that isn't the title's (decisions, 24 Nov 2026). Everything else is left untouched (outcome `untouched`).
- The list is read **once per run**; the run works through that fixed list, so a Note it skips and returns isn't taken again in the same run.
- **Stale-Note stop** (D6): in `run` and `run --decide-only`, after login and before the list is read. Test (`stale_read = "note_pool"`): the Note Pool is read with Assigned User = All Users (its Assigned User list has no agent; decisions, 3 Nov 2026), Assigned Pool = All Pools, Locked/Unlocked = All, Status Pending; any row whose Assignee is `agent_user_name` is stale. Live (`stale_read = "my_notes"`; live's Assigned User list has no agent either and lists 28 pages at All Users; decisions, 10 Nov 2026, My Notes): reload `base_url`, Project -> My Notes (the Notes assigned to the logged-in agent), Status read back Pending, every textbox empty, Filter No Company Note unticked where shown; **any** row is stale, whatever its Assignee cell; "No record could be found." with no rows, still so 3 s later, is none; rows not matching the footer are `UNEXPECTED_SCREEN`; then a reload before the Note Pool. The My Notes panel holds New Note, Search/filter and the list but no Assigned User or Assigned Pool filter, so it is never the Note Pool panel. A stale Note was left by an earlier run's partial write or failed return: `ALERT UNEXPECTED_SCREEN` (fixed detail, with its `note_id`), no Note taken, exit 1. Only page 1 is read, so a second page stops the run too, as `ALERT MORE_PAGES`, exit 1 (after page 1's rows, so a stale Note there is named; 7.2). Status stays Pending: a Note left with the agent in another status is reported by its own `PARTIAL_WRITE` alert instead.
- **Finding a Note again** (after a reload or closing a browser context, to return a Note to the pool, for the assignee check, for W5's read-back): Assigned Pool = All Pools and Search/filter = the Note ID, searched as above (fill → Refresh), and the row whose ID cell **equals** the Note ID (the search is treated as a substring filter: 123 also matches 1234). Under Assigned Pool = Agent Pool, a Note assigned to the agent is hidden (row 04).
- Order: newest first by Note ID (descending, as a number), up to `max_notes_per_run`, from page 1 only (deferred table). Runs keep no state, so oldest first let an old Note that always skips take every run's cap; newest first it is retried each run after the newer ones (Joey: "A"; decisions, 10 Nov 2026, newest first). The Note ID is the row's ID cell, never the download link's `user_note_id` (row 05).
- **Opening each Note** (decisions, 2 Nov 2026, 3.3): every Note the run works on is opened by "Finding a Note again", which also gives the reload between Notes. Before Assign to agent its "Assignee:" must read `pool_name`; otherwise a person has it: `"outcome": "untouched", "reason": "NOTE_TAKEN"`, never taken. A Note skipped before the project search has no download or search it doesn't need. Before it goes back, every Note is found again and its "Assignee:" must read `agent_user_name`; otherwise a person took it mid-run: `NOTE_TAKEN`, left with them.
- **A stop while the agent holds a Note** (decide-only, 3.3): the browser closes, one Assign to pool in a fresh browser context, then exit 1 (or the error's own code, e.g. 2 for a failed login); on Ctrl+C there is no return attempt. The stopped Note has no `NOTE` line: its `ALERT` carries the `note_id`, and says "Note not returned to the pool" when that return failed.
- **Two Notes for one PO** (row 01: older Notes have the plain title, newer ones the live-style title): the first one processed (the newest, since the order is newest first) is booked; any other copy then skips `DUPLICATE_TASK` and goes back to the pool for the admin. The demo runbook keeps exactly one Pending Note per trial PO in the Agent Pool.

**Note window (rows 02–04, 13–15)**
- **Send Email Notification** is ticked every time a Note window opens (row 02). Before **every write on the Note window** (Assign to agent, Assign to pool, Link to Project, Solved) the agent unticks it and reads it back unticked, **after** `before_write` (whose assignee check can reopen the window, ticking the box again) and right before the committing click. The detailed log records each read-back. This is the code's behaviour, kept on the safe side; since 2 Dec 2026 it is no longer a Must-never rule (decisions, 2 Dec 2026, Send Email Must-never removed).
- **Assign to agent** (step 2): user list = `agent_user_name` (it's pre-selected even when the Note is in the pool), pool list reads `--Select Pool--`, Assign. Read back: "Assignee:" reads the agent, and a new log line "User Assigned: … to <agent>".
- **Assign to pool** (every skip and decide-only): user list = `--Select User--`, pool list = `pool_name`, **one** Assign (row 15b: this works from a freshly opened window where the user list pre-selects the agent). Read back: "Assignee:" reads `pool_name`, a new log line "… From <agent> to <pool>" or, as the test site also writes it, "… Unassigned from <agent> to" with an empty target (decisions, 26 Nov 2026, pool return log line), Status Pending. Never Unassign or Unlink.
- After an Assign both lists reset and Assign is disabled (row 04). That's expected, not an unexpected screen.
- **Already linked** (step 2a): after Assign to agent, the window must show **Link to Project**. A project button or **Change Project** → `NOTE_ALREADY_LINKED`, back to the pool.
- **Email body** (task Note, S3): the Note's body text as the Note window shows it (row 02), e.g. "Please find attached Purchase Order / Quotation file 2600001B_048_1.pdf". The title is not part of it. It comes from exactly one source whose text ends with the file name: a `<pre>` (test site) or the document body of an `iframe` in the window (live email Notes; its two lines keep their line break), else `UNEXPECTED_SCREEN`; an iframe still empty is waited for up to 15 s (decisions, 10 Nov 2026, Note body iframe).

**Attachment and download (rows 02, 05)**
- Count the "Download document" links in the Note window **before** clicking (decisions, 25 Oct 2026; rows 21–22 were not mapped): exactly one, whose URL's `file_name` parameter (URL-decoded) ends `.pdf` in any case, is the only case that goes on. None → `NO_PDF`; more than one → `MULTIPLE_PDFS`; one whose `file_name` is missing or doesn't end `.pdf`, or an attachment area the driver doesn't recognise → `NO_PDF`. Each is a skip: the Note goes back to the pool. The link's accessible name is only "Download document"; the file name is in its URL (row 02). Counting is a read, so two links give a skip, not a guard refusal.
- Download: the "Download document" click inside `expect_download`; keep the first file, delete a second download unread; never use the preview window.
- **The PDF on disk** (D2): the browser writes every download to disk, so the browser is launched with `downloads_path` set to a run-scoped temp folder (`po-agent-dl-<run_id>`; Summit's `po-agent-dl-summit-<run_id>`). The file is read into memory and deleted at once; the folder is removed in a `finally` block, and the run's own client's leftover folders are removed at every run start, never the other client's, whose run may be going on (decisions, 25 Nov 2026, per-client run controls). W1 uploads from the bytes in memory, never from a path.

**Assignee check (§8), before W1 and before W4** (D7)
- A fresh read, not the open Note window's text: an open Note window **does not refresh** its Assignee, its log or the Note Pool row behind it after someone else reassigns the Note (row 23, 3 Nov 2026), so only a reload shows the change: reload `base_url`, then "Finding a Note again" (above); the row whose ID cell equals the Note ID must have Assignee `agent_user_name`. Zero such rows or more than one → `UNEXPECTED_SCREEN` before W1; before W4 any failure of the check is `PARTIAL_WRITE` (decisions, 3 Nov 2026, 3.6 review). Then the booker reopens the window it needs, as in "Moving between windows" (before W1 nothing is filled yet; before W4 it needs the Note window anyway).
- Only before W1 and W4, because each check leaves the window the booker is in: W1 → W2 → W3 stay in the project window, so a filled Create New Task form never makes the trip. `before_write` still re-reads `enabled` before every step.
- Someone else at the W1 check → close the browser context and stop work on that Note without any write or reassign (`"outcome": "untouched", "reason": "NOTE_TAKEN"`). Someone else at the W4 check → `PARTIAL_WRITE`.

**Project search (rows 06, 16)**
- Projects sub-tab, the Projects panel's Search field (anchored on the Projects panel, row 26; the page header has a hidden second "Search..."). `fill` alone doesn't run this search (seen live, 27 Oct 2026). The search runs by pressing **Enter** in the box (`submit_project_search`, the guard's `press` kind; decisions, 28 Oct 2026, PRs #26/#27), as proven in the demo (`mysys/booking.py`). Before searching, the Projects filters must read at their defaults, else `UNEXPECTED_SCREEN`. A reload keeps the search text and its result, so the list is read settled first; if it shows "No record found.", an empty search (which lists every project) runs first and its settled rows become the old list (decisions, 12 Nov 2026, kept Projects search). Wait up to 60 s for a settled list (two equal reads in a row) that isn't the stale "No record found." or the old list; the same row listed twice counts once; otherwise `UNEXPECTED_SCREEN`. Choose Project's "Search/filter" (W4) runs the same way (`submit_link_search`).
- **Match rule:** a row matches when Company is **B1 Homes** and Client Ref No. (trimmed, case-insensitive) equals `<internal no>` on both sites (test: row 06; live: Joey's look, 10 Nov 2026, one row with the bare number; the 16 Oct `/048` assumption was wrong). Rows with any other value (another suffix, another number) are ignored. Exactly one match → its pln; none → `PROJECT_NOT_FOUND`; more than one, or a second results page → `PROJECT_AMBIGUOUS`.
- Open the match by its `pln_…` link. The project window's **Client Internal No.** must satisfy the same rule, else `UNEXPECTED_SCREEN`.

**Project address (rows 06–07), for §4**
- Source: the project window's **Address:** (the same string as the search row). Shape: `Lot <lot> [(#<house no>)] <street> <suburb> [<postcode>] [<state>]`, e.g. `Lot 123 (#45) Sample Lane Sampleville 6000 WA`.
- Parse after the §4 normalisation: drop every state word (wherever it sits: live MySys may put one after the street too, `… Sample Way WA Sampleville 6000 WA`; decisions, 11 Nov 2026, address house-number line) and a trailing postcode, take the `(#…)` group out as the house number, take the token after `Lot` as the lot (letters allowed, e.g. `12A`; compared as case-folded strings). The rest is the street-and-suburb text *R*. No leading `Lot` → `ADDRESS_UNVERIFIABLE`.
- The lot is one word of letters and digits (`Lot 12-A` or `Lot 12/13` doesn't parse).
- Verify against the PDF's **Job Address** block (decisions, 30 Oct and 2 Nov 2026; no reader extracts the address): the label line must start `Lot <lot>`, the lot one word of letters and digits, equal to the project's. If more follows on that line, the rest must be exactly *R* plus an optional tail; if nothing follows, the line under it must end with *R* plus an optional tail, so the agent never has to guess where the street ends. The tail is nothing, a state, a 4-digit postcode, or both in either order. Compared on normalised text; exactly one `Job Address:` label, on one line.
- **House-number line** (decisions, 11 Nov 2026, address house-number line): when the label line is a lone lot and the line under it ends with a house number in brackets (`(13)`, optional `#`, digits and one optional letter; on pypdf's text that line must be exactly the bracket), the address is read from the line after it by the same rule (ends with *R* plus a tail; exactly *R* plus a tail on pypdf's text), and the house number must equal the project's `(#…)`. A project without one, or with another, is `ADDRESS_MISMATCH`.
- `ADDRESS_UNVERIFIABLE` when something can't be parsed: the project address, no single label, a label line not starting `Lot <lot>`, or a lone lot with nothing under it. `ADDRESS_MISMATCH` when both parse and the lot or *R* is not where the rule needs it.
- The check runs on pdfplumber's and pypdf's text; if the two results differ, `READERS_DISAGREE`. pypdf reads the Supplier column apart, so on its text the line under a lone lot must be **exactly** *R* plus the tail.
- Also `ADDRESS_UNVERIFIABLE` (2.5 review, 2 Nov 2026): *R* of fewer than two words; a second label in any spelling (`Job  Address`, `JobAddress`, `Job Address -`); a non-ASCII letter in the project address or the block.
- Must pass (fake values): PDF "Job Address: Lot 123 / Sample Lane Sampleville WA" vs project "Lot 123 (#45) Sample Lane Sampleville 6000 WA".

**Duplicate check (row 07), step 10**
- Read every task header "(tsk_…) | <name>" and its details row on the project's Tasks tab (task 9.8: each task's number, name, status and Task Creator; the name is the header's first line, with Undo Cancellation, Cancel, Un-Hold and Hold stripped where they run on without a break, so buttons on lines of their own, of any label, never hide a Compaction Test task, while any other label run on to the name ("Compaction TestVariation") keeps it from being one; a Compaction Test header without its details row is not readable, another task's keeps an empty status and Task Creator; decisions, 25 Nov 2026), from a **settled** table: the rows render after the window shows, so the table is read until two reads in a row are equal and its Compaction Test numbers equal the `[Compaction Test]` options of the window's "-- Select Task --" select (row 10), else after 15 s `UNEXPECTED_SCREEN` (decisions, 3 Nov 2026, M4 gate). The rows and the options render together and an empty project shows nothing else (row 10, probe 4 Nov 2026), so "no tasks" counts only when every read for the full 15 s is empty (decisions, 4 Nov 2026); a project with other tasks but no Compaction Test task counts only after the full 15 s too, and its last two reads must be equal, else `UNEXPECTED_SCREEN` (task 9.8). On test, one whose Status cell reads **Cancelled** (it has **Undo Cancellation**) is ignored; any other → `DUPLICATE_TASK`. Record the set of Compaction Test task numbers for W2.

**W1 Create New Task (rows 08–09)**
- First `before_write` (its assignee check reloads, so every window closes), then the project is reopened by its pln and checked again: heading, Client Internal No. and the settled Compaction Test task numbers equal to step 10's (a new one → `WRITE_NOT_STARTED`). Only then Create New Task.
- **Creator**: the one Creator field, in the Client section (label "Creator"; it defaults to the project's creator) → **Perth Scheduling**. Tick **- Compaction Test** (exact name; unique). **PO Number** (label-anchored) = the PO number; it is empty when the sub-form opens (row 24), and the agent reads it back. Upload the PDF to **Documents** (the admin's block: it puts the PDF in the task's own Client Documents), never **PO Documents** (decisions, 12 Nov 2026, upload to Documents). The upload is saved only by Submit (row 09): an abandoned form leaves no document behind. **Note** (label-anchored textarea) = the email body.
- Everything else stays at its default. Read back before Submit: Creator Perth Scheduling; **- Compaction Test** is the only ticked checkbox in the window (bundles, other services and Multiple Units unticked); Task Client "Same as Project"; Task Name empty; PO Number; Documents shows exactly one row, the PDF's file name; the PO Documents area holds no file row (it shows empty by having no table at all, row 09); Note = email body; Sale Office "Prompt Engineering Pty Ltd"; PO Contact and Delivery Office "Choose...". Any mismatch → close the browser context, `WRITE_NOT_STARTED`.

**W2 after Submit (row 10)**
- Before Submit, `before_write(note_id, "W2")` re-reads `enabled` (no assignee check); a stop there closes the browser context, which abandons the filled form.
- **The Submit click is the partial-write line:** from the click on, every error (Ctrl+C included) is `PARTIAL_WRITE` and the Note is never returned to the pool, except `ACCURACY_BREACH` and `GUARD_REFUSAL`, which keep their own ALERT and also leave the Note with the agent. Each carries step W2. Committing clicks (Submit, the Hold confirm, the Choose Project cell, Solved, each Assign) are made once, never retried (decisions, 3 Nov 2026, M4 gate). The one retry (`mysys/wait.py`) takes only the opening actions `open_note`, `refresh_note_pool`, `open_project` and `open_project_tab`, and raises before the guard is asked for any other (decisions, 21 Nov 2026, one wait module).
- Wait up to 15 s for the Create New Task window to close. The new task is the **one** Compaction Test task number not in the set recorded at step 10 (after a reset, older Cancelled tasks are still there). Its details row: Lodged By `agent_user_name`, Task Creator Perth Scheduling, Status New Project or Inspection Analysis (row 07: it can move on by itself). No new task, more than one, or the form still open after 15 s → `PARTIAL_WRITE`.
- PO number, document and Note aren't in the project table (row 19):
  - **Task detail:** click the Task Creator cell of the new task's **details row**, the row right after the header row whose cell is exactly `(tsk_<n>) | Compaction Test` (never its header row, which holds Cancel and Hold). The task opens **in the same window**: its heading becomes `TSK_<n> PLN_<n> …` (upper case), and it must name the **new** task number, else `PARTIAL_WRITE`. In the section headed `tsk_<n> [Compaction Test]`, read **PO Number:** = the PO number, **Lodged By:** = `agent_user_name` and the **Notes** text = the email body; in the Client section, **Task Creator:** = Perth Scheduling. Nothing on this screen is clicked (Save, Complete and the uploads are danger).
  - **Back and the document:** choose **"-- Select Task --"** in the window's select (the heading returns to `<pln> …`), click the project's **Documents** button, and read the section headed `tsk_<n>` (the new task only; older tasks have their own copies): exactly one row, Type = the profile's `project_document_type` (**Client Documents** on both sites: the Documents block's Type, as the admin's tasks show; decisions, 12 Nov 2026, upload to Documents), File starting with the PDF's file name. The rows are read until settled (two equal reads within 15 s, from a section holding only that one task or project heading), since the tab can show the section before its row (decisions, 3 Dec 2026, issue 256). **Fallback (issue 268; decisions, 6 Dec 2026, Joey approved 4 Dec 2026):** before leaving the task detail, W2 reads, with no click, the task's own block on it: heading `<project_document_type> (<n>)` over a table. It counts only when two reads in a row show that one heading reading `(1)` and exactly one named link, starting with the PDF's file name (or a `document_names` form). When the tab never settles at one row and every read that counted showed no row, with "No Document Found" in the task's section and under every section heading on the tab (MySys's server error on that project's Documents tab), a block that counted passes W2. Anything else is as before: one row is read as above; none, two or more, an empty table without "No Document Found", or any other section with a row -> `ACCURACY_BREACH`; never "at least one". Then the project's **Tasks** button for W3. The same upload is what the task's own Documents tab lists under Client Documents; the agent doesn't open that tab (it would need a new guard action).
  - A wrong value → `ACCURACY_BREACH`; a screen not as mapped → `PARTIAL_WRITE`.

**W3 Hold (rows 11–12)**
- **Hold** in the new task's header row only. In the window with heading `Hold Task: <new task no>`, type **ON HOLD UNTIL CALL UP** in Note. Before confirming, read every check: the heading names the new task; every Related Tasks checkbox and Select-all unticked; Reset turn around time unticked; "Send me a reminder email every … days" **ticked with 0** and "… at this date" unticked; Note text exact. Anything else → close the browser context, `PARTIAL_WRITE`. Confirm with that window's own **Hold** (two Hold buttons are on the page): the button "Hold" in the innermost element holding the heading `Hold Task: <new task no>` and a "Hold" button (row 11).
- Read back: the new task's row shows **Un-Hold** and a Status starting "On-hold" containing "ON HOLD UNTIL CALL UP".
- **Built (decisions, 4 Nov 2026, W3):** the checks are read as "exactly one ticked box in the dialog, hidden ones included, and it is the reminder", plus 0 days and the note; the "There are N related jobs" text inside the dialog with N row checkboxes plus Select-all in its table (none paged, loading or outside the read). Every W3 error closes the browser context and carries step W3: `PARTIAL_WRITE`, except `ACCURACY_BREACH` and `GUARD_REFUSAL`, which keep their type; a Status without the note after Hold is `PARTIAL_WRITE`.

**W4 Link to Project (rows 13, 20)**: Link to Project opens the window **Choose Project** (anchored on its heading and its "After..." box). Fill its **Search/filter** with the pln, press **Enter** (`submit_link_search`), wait up to 60 s for the results, then click the **cell** whose name is exactly the pln (`getByRole('cell', name=<pln>, exact)` inside Choose Project); zero or more than one such cell → `PARTIAL_WRITE`. Never the row: its accessible name includes the Site Address, so a "… Close" street would trip the denylist. Choose Project then closes by itself. Read back: the Note's project button reads the pln (another pln is a wrong project: `ACCURACY_BREACH`); Status still starts "Pending" (it reads "Pending by <last user to set it>").

**W5 Solved (row 14)**: Status buttons → **Solved**. Read back as `docs/specs/spec.md` §6 W5, plus Solved disabled; "gone from the Pending list" is the Note ID search (Status filter read back Pending) showing no row whose ID cell equals the Note ID.

- **Built (decisions, 4 Nov 2026, W4 and W5):** before W4 the assignee check runs (any failure `PARTIAL_WRITE`), then the Note is found again (a second reload and Note ID search, row 25) and opened; Send Email is unticked and read back before Link to Project and read back again just before the cell. W5's `before_write` has no assignee check; Send Email is read back before Solved; the log line is the newest, one more than before Solved, "Status changed:" from Pending to Solved; the Pending search must be one page. Every W4/W5 error closes the browser context and carries its step: `PARTIAL_WRITE`, except `ACCURACY_BREACH` and `GUARD_REFUSAL`, which keep their type. The demo's Link to Project uses the same cell-only select (its link, button and text fallbacks are gone).

**Reruns** (Objective, seam 2, S5): "changes nothing" means no task created or changed, no Note linked or Solved, and every Note's final assignee as before. With no state between runs, a skipped Note still in the pool is assigned to the agent and back on every run, which only adds two "User Assigned" log lines. That's expected.

## Testing Strategy

- **pytest at the two seams** in `docs/specs/spec.md` → Testing Decisions; behaviour, not private functions (normaliser unit tests allowed as a development aid).
- **Seam 1 (offline):** every case in the spec's seam-1 table, including the live-title rows, on the **3 fake fixture POs** (fake text in `tests/seam1/fixtures/cases.toml`; no PDF generator, decided by Joey at 2.1, 29 Oct 2026; the corrupt and image-only PDFs are bytes built inside the test) and their mutations. Each fake PO has both readers' text: pdfplumber's, where the Job Address block shares its lines with the Supplier column, and pypdf's, which reads the columns apart (decisions, 2 Nov 2026). The real PDFs are read only in the laptop's real-PO seam (`-m real_data`). **Zero false PROCEED.** Extra cases from the screen map:
  - a project with a **Cancelled** Compaction Test task → PROCEED with the test config, `DUPLICATE_TASK` with `duplicate_ignores_cancelled = false`
  - a project with a non-Cancelled Compaction Test task for a **different** PO number → `DUPLICATE_TASK` (MVP strict rule)
  - search rows with other suffixes plus one `/048` row → PROCEED on that pln; two matching rows → `PROJECT_AMBIGUOUS`; a matching row with Company not B1 Homes → `PROJECT_NOT_FOUND`
  - project address with a `(#n)` house number, postcode and state, and a lot with a letter (`12A`) → PROCEED; the same with a different lot letter → `ADDRESS_MISMATCH`
  - a Note already linked → `NOTE_ALREADY_LINKED`; a Note with no attachment / two attachments → `NO_PDF` / `MULTIPLE_PDFS`
  - a test Note with a live-style title whose PO ≠ the file name's → `PO_MISMATCH`
- **Seam 1, real POs (`-m real_data`, laptop only, both code readers):** the **3 most recent** real B1 `/048` Notes and the **3 trial POs** with their test-site lookups for the MVP (Joey, 16 Oct 2026); **10–20** (mostly `/048`, plus a few other suffixes and any odd ones) before go-live. For each, `private/fixtures/cases.toml` holds the Note title and body, the PDF file name, the MySys lookup Joey copied by hand and the expected result (PROCEED with values, or SKIP with reason). The lookup is **what MySys shows**, so the parsing is tested too: every Projects search row (pln, Client Ref No., Company), the project's Address string as shown, and the existing Compaction Test tasks with their status. Hand-split lot/street/suburb fields are kept only as the expected values. The test reports agreement per field and coverage (PROCEED ÷ clean POs), and fails on any false PROCEED. Skipped automatically when `private/` is absent (CI, Mac Mini).
- **Seam 2 (`-m testsite`, from the laptop; reset the test site first), no longer a required step since 3 Dec 2026** (Joey: no more B1 seam-2 runs on the test site; decisions, 3 Dec 2026; the tests stay in the repo): the 3 trial POs booked; a fresh copy of a booked trial Note → skipped `DUPLICATE_TASK` and returned to the Agent Pool (the skip case, using only trial POs); any non-`/048` Note in the pool untouched; immediate rerun changes nothing (as defined in [MySys screen rules](#mysys-screen-rules) → Reruns); Send Email Notification read back unticked before every Note-window write, after the latest assignee check (from the detailed log); a denylisted action (Discard, a Hold-dialog checkbox) refused by `guard.vet()` without touching the page (D3). The W-step tests book only as far as their step (`stop_after`, test-only) and run one at a time with a reset between them; "seam 2 green" means the fixed sequence of runs in `tests/seam2/README.md`. Moved out of seam 2 (D1): `enabled = false` and the Perth window are tested offline with a fake driver and an injectable clock, then shown on the Mac Mini in S6; a person taking the Note mid-run is a by-hand check (`--headed --slow-mo 500`). Address and other mutations are covered offline in seam 1.
- **One seam-2 run at a time on the laptop:** a run that selects a `testsite` test takes an OS file lock in the user's temp dir (`tests/testsite_lock.py`, registered by `tests/conftest.py`) before any fixture and holds it until pytest exits; a second run from any worktree or session stops at collection naming the holder's PID and worktree. A crashed holder frees the lock with its process; its leftover info is detected as stale (`lock.stale`) and overwritten. `--collect-only` takes no lock. Parallel runs are stopped separately by `tests/xdist_guard.py` (decisions, 20 Nov 2026, one seam-2 run at a time).
- **No real data in test output.** Test-site and real-PO tests assert on booleans, counts, enum values and the trial identifiers only. A conftest hook cuts every `testsite` and `real_data` failure report to the test name and exception type, so Playwright call logs and pydantic errors can't print an address. Selecting `-m testsite` or `-m real_data` explicitly makes a missing secret or precondition an error, not a skip.
- **Test first** on every task: failing test, shown failing for the right reason, then code. Stop for Joey before the code only on 1.2, 1.4, 2.2–2.5, M3 (3.1–3.6), M4 (4.1–4.5) and 5.2 (decisions, 24 Oct 2026).
- CI (`.github/workflows/check.yml`) runs the check command and gitleaks once per PR commit and once per push to `main` (a newer commit cancels the older run), with no secrets (decisions, 19 Nov 2026).

## Boundaries

**Always**
- Show `uv run scripts/check.py` output before calling a task done.
- Finish every check before opening Create New Task; read back every write.
- Return a skipped Note through **Assign**, never Unassign.
- **One agent at a time:** one laptop test-site run at a time (seam-2 tests, `run`, `spike`): the cross-worktree lock keeps seam-2 pytest runs apart, and no laptop `run` or `spike` starts while another test-site run is going (the lock doesn't cover them); no manual Mac Mini test-site run while a laptop run is going. The Mac Mini's live job keeps running: it uses another site, account and secrets (Joey, 20 Nov 2026; decisions, 20 Nov 2026, one Send Email control).
- Keep real client data (PDFs, live screenshots, captures, addresses) in `private/` only. Test-site screenshots and captures count as real data, because the trial POs are real. Anything committed (fixtures, `docs/screen-map.md`) is fake or redacted and holds no credentials; the only exception is the 3 trial POs' internal numbers, PO numbers and test-site plns (assumption 2).

**Ask Joey first**
- New dependency; a change to the readers or the address rules (then rerun seam 1, and the real-PO seam on the laptop).
- A change to any test, fixture or expected result (its own commit).
- Changes to `.github/workflows/`, `config/test.toml`, `docs/macmini-setup.md`, `scripts/macmini-run.sh` or the launchd plist.
- Anything that would tie `src/` to the Mac Mini or macOS.

**Never**
- Run anything against the live site (`prompt.mysys.com.au`), or name its host anywhere but `LIVE_HOST`, `config/live.toml` and the deny rules (CLAUDE.md Must never #3; Live site below): only Joey runs the agent on live, on the Mac Mini.
- Call click, fill, check, set_input_files, evaluate or dispatch_event outside `mysys/guard.py`. Never target Discard, Unlink, Cancel, Undo Cancellation, Un-Hold, Change Project, Unassign, Remove, Delete, anything named "close" (the attached PDF's remove cell, Task Client's clear, window Close), Complete, the Note's Pending button or any Hold-dialog checkbox. Abandon a dialog by closing the browser context. One exception: `unlink_assignee`, the Assignee block's `unlinkUser` Unlink, only to return a taken Summit Note whose original assignee was `---` (Guard additions; decisions, 27 Nov 2026). Not a target: the Active Stage owner reading exactly "Unassigned" or "Completed Layout", which `open_stage_owner` may press (Agent 3 -> Guard additions; decisions, 3 Dec 2026, and 3 Dec 2026, Agent 3 V.4).
- Add an AI or paid-API reader, or let any reading choose what to click (decisions, 2 Nov 2026).
- Run a Playwright CLI command that acts on the page, saves state or cookies, or lists network requests; or point Playwright CLI at anything but the test site.
- Send, reply to, forward or delete email; touch Outlook.
- Put a secret anywhere but keyring (the laptop's Credential Manager, `poagent`'s Keychain on the Mac Mini) or a `PO_AGENT_*` environment variable.
- Commit anything from `private/`, or copy real client data into a committed file, a PR, an issue, run output or the Mac Mini (exceptions: the trial POs' identifiers, assumption 2, and the Mac Mini reading the trial POs from the test site, with each PDF on disk only from its download until it's read, Trial conditions).
- Push to `main` or force-push. Merge only with `gh pr merge <n> --merge --match-head-commit <sha>` (the commit `/verify-pr` checked), after `/verify-pr` passes and CI is green; a PR that touches the guard (`guard.py`, `scripts/guard_check.py`), the hooks or settings (`.claude/hooks/`, `.claude/settings*.json`) or CI (`.github/workflows/`) stays Joey's; every other PR, including `scripts/check.py`, the verify-pr skill and docs that loosen a rule with their decisions entry, is merged after `/verify-pr` (decisions, 6 Nov 2026, faster shipping; 20 Nov 2026, merge rule in SPEC).

**Live site** (the full text of CLAUDE.md Must never #3, which keeps the core rule and points here; moved verbatim on 19 Nov 2026: decisions, 19 Nov 2026, SPEC history and Must never #3 details move out)
- Never touch the live site (`prompt.mysys.com.au`) in code, config, tests or commands. Only exceptions: the `LIVE_HOST` constant in `src/po_agent/core/config.py`, `config/live.toml`, and the deny rules in `.claude/hooks/guard_bash.py` and `.playwright/cli.config.json` and their tests (decisions, 10 Nov 2026, hooks for the live profile).
- Never run the agent or the wrapper on live (`--site live`, `macmini-run.sh <mode> live`), log in to live from any test, command or seam, or read or set a live secret (`mysys_live_*`): only Joey does, on the Mac Mini.
- One exception (decisions, 10 Nov 2026, live lookups for the real-PO seam): in the built-in browser pane, after Joey logs in to live himself with the agent account, Claude may read the Projects search, a project's page and its Tasks list, typing only an internal number into the Projects search and clicking only the search, a result row and tabs. Nothing else on live: no Note Pool or Note window, no button that saves or writes, nothing in #2 (CLAUDE.md Must never #2). Claude never types a live password, and every value read goes only into `private/`. Joey also opens the live page in the pane himself: `guard_browser.py` blocks Claude from navigating to any MySys address (decisions, 24 Nov 2026, browser tools hook). Each project window covers the Projects search and its close (X) is in #2, so Claude never closes one: Joey keeps the pane beside the chat, Claude asks him to close the window and polls the pane until it is gone before the next read (friction log, 26 Nov 2026; decisions, 27 Nov 2026, friction rows; the exception is unchanged). **Replaced on 2 Dec 2026** by the read-only look below: the pane is signed in to live only with the read-only account, never an Agent account (decisions, 2 Dec 2026, live read-only look).
- Once, for Agent 3's screen map (decisions, 30 Nov 2026, V.0 live read-only screens): in the same pane and session shape, with Joey doing every click and closing every window himself, Claude also read a project's Tasks table with Variation sub-rows, a Variation's detail, the Assign Stage Owner dialog (opened, not submitted) and the New Variation form (opened, not filled). Read only (`find`, `read_page`, screenshots), values only in `private/`; no Note Pool or Note window. Any further live screen needs its own decisions entry.
- **Read-only look** (decisions, 2 Dec 2026, live read-only look; how-to: `docs/live-readonly-look.md`): on the laptop, in the built-in pane only, signed in by Joey with the read-only account (`AgentReadOnly`; meant to be unable to write, but since 2 Dec 2026 used without Joey's can't-write check, which found write controls still shown, so Claude's rules here are the only control: decisions, 2 Dec 2026, read-only look without the can't-write check), Claude may open live's start page (exactly config/live.toml's `base_url`; `guard_browser.py`, once Joey applies `tasks/live-readonly-look.patch`), read, screenshot, type a search term into a list's search box, and click a search, a result row, a tab, paging or a Note to open its window, for any read-only use (Joey: "所有唯讀用途"), such as fixtures, the screen map or a live skip's cause. Before any click, typing or key it checks the signed-in user is that account, else stops; on the login page it types nothing and asks Joey. Never: a button that saves or writes, another field, a filter or select, anything in #2, a MySys window's close (X), a password, or live in Playwright, the agent, a test, Claude in Chrome or on the Mac Mini. What it keeps goes only in `private/captures/live/<task>/` (what it reads also sits in the laptop's session transcript); chat, session messages and notes, commits and PRs name only paths and fake values.

## Trial conditions

*Replaces the Trial waiver (v1.5) for the cloud routine. On the Mac Mini, ADR-002 gates H2 and H5 pass, so nothing is waived (CEO decision 3, 15 Oct 2026), except H2 on the test site from 6 Nov 2026 (below).* The trial runs on these conditions:

- The Mac Mini's agent user `poagent` is a **standard** (non-admin) account used only by the agent; Joey and a backup admin have the admin accounts. FileVault is on.
- The MySys credentials are the **test-site** agent account's. They and the Mac Mini's GitHub token (this repo only: contents read, issues write), live only in `poagent`'s Keychain.
- No Claude Code or other AI tool is installed for `poagent`; nothing on the Mac Mini runs a Claude session or calls the Anthropic API. **Waived for the test site only (Joey, 6 Nov 2026):** Joey uses Claude in `poagent` for another project, under the conditions in `docs/decisions.md` (6 Nov 2026); it never touches `~/po-agent`, the agent's Keychain items or the test site, and it is removed from `poagent` before go-live (H2 must pass again).
- Run output follows the stdout contract (no PO content beyond PO number and pln).
- No real client data is copied to the Mac Mini during the MVP. The one exception is the **3 trial POs, which are real** (Joey, 16 Oct 2026): runs read their PDFs and Notes from the test site, keep them in memory, as on live. The browser writes every download to disk, so a trial PDF is on the Mac Mini's disk only from its download until it's read into memory, a moment later; leftovers are removed at the next run start of the same client (D2, 16 Oct 2026; since 9.5 each client sweeps only its own: a Summit leftover waits for the next Summit run, decisions, 25 Nov 2026, per-client run controls). Nothing else from them is written to the Mac Mini's disk apart from the run output (PO number and pln); `run` never writes a page snapshot (`booking.save_snapshot` is the demo's, never the booker's; decisions, 3 Nov 2026, M4 gate). **The CEO must confirm decision 2, on these terms, before the first Mac Mini run that downloads a trial PO** (M3). Other real data stays on the laptop (see below).
- At the end of the trial, Joey unloads the job, revokes the key, has the test password changed and deletes the test items from the Keychain. Live credentials go onto the Mac Mini only after the go-live sign-off (Joey's since 9 Nov 2026) and once H2 passes again.

## Real client data

Joey decided on 14 Oct 2026 that the agent may read real client data (CEO to confirm; it settles CEO decision 2 once confirmed). The agent's own MySys account exists on live.

| Allowed | Where it lives | Not allowed |
|---|---|---|
| The code readers read real PO PDFs on the Mac Mini (no outside service, decisions 2 Nov 2026) | In memory during a run; the PDF is on disk only from its download until it's read (D2) | Sending PDF or Note text to any outside service |
| Claude Code on the laptop reads real PDFs, live screenshots and captures to understand the pages and write the screen map | `private/` (git-ignored) | Committing them; putting them in GitHub, an issue, a PR or on the Mac Mini |
| Joey views live screens with the agent's account by hand: the PO Allocation Pool, real Notes, real PDFs | Screenshots and saved PDFs in `private/` | Any change on live during capture (no Assign, no edits, no bookings) |
| Claude reads live project lookups for the real-PO seam (Projects search, project page, Tasks list) in the built-in browser pane, after Joey logs in himself with the agent account (decisions, 10 Nov 2026, live lookups) | `private/fixtures/cases.toml` | Typing a password; the Note Pool or a Note window; any button that saves or writes; any value outside `private/` |
| Claude looks at live by itself, read only, in the built-in pane: opens the start page, searches, opens result rows and Note windows, reads and screenshots, Joey signed in with the read-only account `AgentReadOnly` (decisions, 2 Dec 2026, live read-only look) | `private/captures/live/<task>/`; paths and fake values elsewhere | Typing a password; any button that saves or writes; another field, filter or select; a MySys window's close; any other account; any value outside `private/` |
| Claude reads, once, Agent 3's live screens for V.0 (Tasks table with Variations, a Variation's detail, the Assign Stage Owner dialog and the New Variation form, opened and closed by Joey, nothing submitted) in the built-in pane, Joey logged in as Agent 3 and clicking (decisions, 30 Nov 2026, V.0 live read-only screens) | `private/captures/live/v0/`; shapes and fake values in `docs/screen-map.md` | Any click, typed value or selection by Claude; the Note Pool or a Note window; any value outside `private/` |
| Real POs as seam-1 test cases, including the 3 trial POs | `private/pdfs/`, `private/fixtures/cases.toml` | Real POs in CI or on the Mac Mini |
| The 3 trial POs (real) as the test site's trial Notes, booked by the agent | MySys test site; in memory during runs (laptop and Mac Mini); their internal numbers, PO numbers and test plns in docs and run output | Their PDFs, addresses or client names in a committed file, an issue, a PR or run output; their PDFs on the Mac Mini's disk beyond the moment of download (D2) |

- **Live bookings happen only in the live order** ([Production](#production)), run by Joey on the Mac Mini with the live profile; Claude never logs into live (decisions, 10 Nov 2026, live profile); it only reads, in the pane, where Joey signed in with the read-only account (decisions, 2 Dec 2026, live read-only look).
- **Turn off model training first:** Joey is on a **Pro** plan, so before Claude Code reads any real data, the model-training setting in claude.ai privacy settings must be off. (The agent itself calls no AI API: its readers are code, decisions 2 Nov 2026.)
- `.gitignore` excludes `private/`; a commit hook and CI check also block any staged path under `private/` and any PDF outside `tests/seam1/fixtures/pdfs/`.

## Expected slices (input for `/agent-skills:plan`)

**Milestone A first (decisions, 25 Oct 2026):** a decide-only demo to the CEO on the Mac Mini: 1.4, 1.6, 1.7, M0b.1, 1.8, 1.9, 1.10; M2 (2.1–2.6); M3's 3.1, 3.2, 3.3, 3.5, then 3.4. 3.6 (assignee check, stale-Note stop) follows the demo and is merged before any booking code. Then M0b.2, M4, M5, M6.

| Slice | Delivers | Needs |
|---|---|---|
| **M0** (by hand, Claude observing) | Test site, with Playwright CLI (Joey clicks, Claude snapshots): the full SOP for 2609017B, and the read-only screens (Note, PDF, project search, project page) for 2609034B and 2610002B; then reset. Checks C1, C3, Send Email Notification screens, MFA/password expiry, how a cancelled task shows. Live, view-only by hand: pool and Note screenshots, the 3 most recent real PO PDFs and their project data into `private/`. Claude writes `docs/screen-map.md` (redacted) | — |
| **M0b** (by hand, Claude observing; test site) | **M0b.1 done (25 Oct 2026):** moving between the Note and project windows, an anchor for every unlabelled control on the login page, Note Pool, Projects panel and Note window, the Note Pool after a filter change, search, reload or login, reopening an open project (rows 25–28); `fill` alone doesn't run the Note Pool search; one Assign returns a Note (15b). Rows 21–22 (0 or 2 attachments) dropped: the attachment rule stands without them. **M0b.2 done (3 Nov 2026):** the task detail screen opens from the new task's details row in the project window and shows PO number and Note; the PDF is filed on the project's Documents tab under the task's section; Link to Project's Choose Project search and its `pln_…` result cell; PO Number not prefilled; the upload saved only by Submit; label anchors for every weak Create New Task field and the Hold confirm (rows 19, 20, 24); an open Note window doesn't refresh its Assignee (row 23). Written into `docs/screen-map.md` v1.3 and [MySys screen rules](#mysys-screen-rules) | M0 |
| **M1** Walking skeleton + Mac Mini spike | uv project, config, secrets, output, guard + `guard_check.py`, check command, hooks (incl. the `private/` block and the Playwright CLI allowlist), CI; `po-agent spike`; `scripts/macmini-run.sh` and the launchd plist; Mac Mini set up (`docs/macmini-setup.md`, starting with a test-site login by hand from it); spike passes **on the Mac Mini as `poagent`**, then the job is unloaded until the first bookings (D1) | M0 (MFA answer); M0b.1 before the spike |
| **M2** Decision seam | Both title rules, both code readers (pdfplumber and pypdf, decisions 2 Nov 2026), the address check against MySys (with the project-address parse), project match rule, agreement, skip reasons; the 3 **fake** fixture POs and their mutations in CI; **real-PO run** (`-m real_data`, incl. the 3 trial POs) | M1 |
| **M3** Decide-only + run controls | `run --decide-only`: assign → download → decide → back to pool; NOTE lines; on the laptop, then on the Mac Mini (`scripts/macmini-run.sh decide-only`). Before any booking code (D1): `enabled` kill switch, Perth window, run cap, `before_write`, assignee check, stale-Note stop. Plain `run` refuses until M4 | M2, C3, M0b.1; **CEO decision 2 confirmed** before the Mac Mini run |
| **M4** First booking | Booker W1–W5 with read-back; 2609017B booked from a manual run on the Mac Mini (`launchctl kickstart`); then 2609034B and 2610002B the same way; then the test site reset | M3, C1, M0b (task detail, Link to Project) |
| **M5** MVP safety | `ALERT`s and exit codes end to end, stop on first failure, guard-refusal and other seam-2 cases (the run controls moved to M3, D1) | M4 |
| **M6** MVP demo | Test site reset; `/ship` go/no-go; launchd job loaded on the Mac Mini; the 3 trial POs, then a fresh copy of 2609034B as the skip case; reset and repeat (3 demos in a row, S8); cost per PO; one-page demo note for the CEO | M5 |

## Success Criteria

- **S1 Mac Mini spike:** after a test-site login by hand from the Mac Mini succeeds, `scripts/macmini-run.sh spike` run as `poagent` logs into the test site with the Keychain credentials and lists the eligible Notes, read-only, and `runs.log` shows `RUN_SUMMARY` with `exit_code: 0`.
- **S2 CI:** `uv run scripts/check.py` is green on `main`, including `guard_check.py`.
- **S3 Decision seam:** the 3 fake fixture POs (CI) and the 3 trial POs (laptop, `-m real_data`, test-site lookups) PROCEED with the right pln, PO number and email body (the Note body, [MySys screen rules](#mysys-screen-rules)); **0 false PROCEED** across the MVP fixture set. On the real-PO set (laptop): **0 false PROCEED**, with per-field agreement and coverage reported. With only 3 real POs, coverage is reported but not judged against 80%: any skip of a clean real PO is reviewed before M3. The 80% line applied to the 10–20 POs to be collected before go-live; only 3-5 real POs exist, so it is dropped and live `run --decide-only` is the wider check (decisions, 9 Nov 2026, go-live plan).
- **S4 Trial run (scheduled launchd run on the Mac Mini, no human help):** with the test site reset and exactly one Pending Note for each trial PO (2609017B, 2609034B, 2610002B) in the Agent Pool:
  - pln_66935, pln_66938 and pln_66940 each have exactly one non-Cancelled Compaction Test task: correct PO number, PDF attached (Documents), Creator "Perth Scheduling", Note = email body, On Hold with "ON HOLD UNTIL CALL UP"; Send Email Notification read back unticked before every Note-window write; each Note linked to its pln and Solved
  - any non-`/048` Note already in the pool was not assigned or opened.
- **S5 Rerun and skip:** Joey places a fresh copy of the 2609034B Note in the Agent Pool. The next Mac Mini run (scheduled or `launchctl kickstart`) skips it as `DUPLICATE_TASK`, returns it to the Agent Pool with no new task (its NOTE line shows the reason), and changes nothing else (Reruns, in [MySys screen rules](#mysys-screen-rules)).
- **S6 Controls:** `enabled = false` on `main` → the next Mac Mini run (whose wrapper reads `enabled` from `origin/main` before it runs the `production` tag) exits before login; outside 07:00–18:00 Perth on weekdays → no MySys contact (and the launchd job only fires 07:07–17:07 Monday–Friday); `launchctl bootout` → no further runs; a denylisted action → refused before any page interaction.
- **S7 Evidence:** NOTE lines carry tokens and AUD cost per PO; `RUN_SUMMARY` totals them; the trial run has no `ALERT` lines and no guard refusals.
- **S8 Repeatable demo:** after a reset by Joey (`docs/demo-runbook.md`: cancel the 3 tasks with his own account, place fresh copies of the 3 Notes), S4 and S5 pass again, **at least 3 times in a row**, with no code or config change between demos. Each demo can be shown from the laptop (`--headed --slow-mo 500`) or the Mac Mini (`launchctl kickstart`, then `runs.log`).

## Production

From 29 Oct 2026 (decisions, 29 Oct 2026). The MVP demo on 28 Oct 2026 proved the booking steps on the test site under supervision: `po-agent demo` booked 2609017B from the laptop and from the Mac Mini, with Joey's Enter before every write (PRs #19-#30). Production is the agent doing the same **by itself**, hourly, on the office Mac Mini: first on the test site, then on live MySys once every go-live gate below has passed.

Since 10 Nov 2026 the code has the live profile (G.3; decisions, 10 Nov 2026, live profile), and CLAUDE.md Must never #3 lets the live host appear only in `LIVE_HOST`, `config/live.toml` and the deny rules (Joey's hand edit, PR 90). Claude still never runs anything against live; it only reads project lookups for the real-PO seam in a browser session Joey logged in (decisions, 10 Nov 2026, live lookups). **Since 9 Nov 2026 the CEO has given Joey full authority for every go-live decision**, so Joey's dated decision is the CEO's sign-off wherever this spec asks for it (decisions, 9 Nov 2026, go-live plan).

**In, in this order** (task numbers are `tasks/plan.md`'s; its Phase P has the detail)

| Step | Tasks | Done when |
|---|---|---|
| 1. Docs catch-up and this section | - | This section merged |
| 2. Decide | 2.1-2.6: read the PO with two code readers (pdfplumber and pypdf), check it against MySys (decisions, 2 Nov 2026) | `false PROCEED: 0` in seam 1 and the real-PO run (S3) |
| 3. Run controls and decide-only | 3.1-3.3, 3.5, 3.6 (take and return a Note, kill switch, Perth window, run cap, assignee check, stale-Note stop), then 3.4 | Decide-only runs green on the laptop and the Mac Mini |
| 4. Real booker | 4.1-4.5: the demo's proven steps (`src/po_agent/mysys/booking.py`) become the booker, which takes only a `Proceed` from the decision engine, has no Enter prompt and reads back after every write. Before 4.1: M0b.2 and a doubt-driven review of the booker design | Seam 2 booking cases green; plain `run` books (it refuses until 4.5) |
| 5. Unattended on the test site | 1.9 (wrapper and plist), 1.10 (Mac Mini as `poagent`, S1), 4.6, 5.1 (alerts), 5.2 (safety cases), 7.1 (heartbeat), 7.2 (silent-skip alert). **The hourly week is skipped** and 7.6 dropped (decisions, 9 Nov 2026, go-live plan) | Tasks built; the week replaced by the watched live order |
| 6. Go live | 7.3 (safe trace), 7.4 (release pinning), 7.5 (ops runbook), then the live-profile task (G.3: committed `config/live.toml`, live secrets only in `poagent`'s Keychain, alert issues without `note_id`; decisions, 10 Nov 2026); Must never #3 changed by Joey; then the live order below. Code frozen until full hourly runs (8.1-8.4 after) | One booking per run, watched, correct; then full hourly runs |

**Out**
- **No schedule change:** Monday-Friday, hourly 07:07-17:07 Australia/Perth, as in [Tech Stack](#tech-stack).
- **No Grok Bot.**
- **No fake-PDF generator unless a 2.1 case needs one** (decided at 2.1). Rule checks are tested on fake text; real PDFs only on the laptop (`-m real_data`); most "should skip" cases come from the MySys side.
- `po-agent demo` stays for supervised demos; it isn't the production path and isn't extended.

**Go-live gates** (every one before any contact with live MySys, including a read-only spike, except where a gate says later; reshaped by decisions, 9 Nov 2026, go-live plan)
1. **MySys permission:** MySys confirms in writing that automating the agent account is allowed (and says whether there's an API). If the answer is no, production stops. **Met, 29 Oct 2026:** automation on the website is allowed; no API, because Alltraders would charge for one (decisions, 29 Oct 2026).
2. **Live answers, from Joey's own look at live** (one `/048` Note and the Create New Task form opened with the agent's account, nothing saved): PO Documents or Documents (open question 11); Resolve or Solved on live; whether live's Client Ref No. column is the one ending `/048` (open question 10); whether the agent account's password expires (open question 3); the live pool's name and the agent's user name; the `/048` title format; and how many Pending Notes the stale-Note read lists (more than one page stops every run with `MORE_PAGES`). Any difference from the test site is a code change. **Answered (10 Nov 2026):** PO Documents and Solved, as on test (live's project Notes list shows "Resolved"; the Note log says Solved); Client Ref No. is the bare internal number (no `/048`); no password expiry; pool "PO Allocation Pool", agent user name as on test; title `[B1 Homes] Order <internal no>/048`; 153 Pending Notes at All Users, so live's stale-Note read filters by the agent; the eligible read (PO Allocation Pool + Locked) is under one page; W2 expects Type Client Documents (wrong for a PO Documents upload: live shows Purchase Order, as on test; decisions, 11 Nov 2026, live document Type). **Corrected (12 Nov 2026):** the admin uploads to Documents, not PO Documents; the agent does too, and W2 expects Client Documents (decisions, 12 Nov 2026, upload to Documents). Each difference is in the live profile (decisions, 10 Nov 2026).
3. **Go-live sign-off** and the **backlog cut-off date**. **Met, 9 Nov 2026:** Joey signs off under the CEO's delegated authority; no cut-off: every `/048` Note in the agent's pool is processed like a new one.
4. **Accounts:** the Mac Mini's GitHub token and the `po-agent-alert` label for alerts (in place); a named backup admin for the Mac Mini **before unattended hourly live runs**, not before the watched ones.
5. ~~A week of hourly test-site runs~~ **Replaced, 9 Nov 2026:** the real-PO seam on the 3-5 real POs that exist (`false PROCEED: 0`, coverage reported, not judged); live `run --decide-only`, its NOTE lines read by Joey against the Notes; and the first live booking watched, with 5.2's trace check on it (every `assign_note`, `link_to_project`, `link_select_project` and `mark_solved` has an ok `email_notification_unticked` after the Note's latest ok `assignee_check` and its previous Note-window write; only that Note's `note_id` in the trace). A miss stops the live order.
6. **Production operations** (4 Nov 2026; `tasks/plan.md` 7.1-7.5, all built): a heartbeat: every run pings a Healthchecks.io check (cron `7 7-17 * * 1-5` Perth, 40-minute grace), which emails Joey within about an hour of a missed run (decisions, 19 Nov 2026), and, as a backup, a GitHub check that emails him when no run has finished for 2 hours inside the schedule, checked about once each weekday afternoon (decisions, 18 Nov 2026); an alert when every eligible Note in a run skips as `UNEXPECTED_SCREEN`; a trace on the Mac Mini of allowlisted fields only, kept 90 days; the Mac Mini running a `production` tag that only Joey moves, so a merge no longer deploys; `docs/ops-runbook.md`. 7.6's triage loop is dropped (9 Nov 2026).

**Safe trace** (7.3, built 5 Nov 2026). The Mac Mini never passes `--detailed-log`, so the trace is what Joey reads after an alert:
- **Where:** `<trace_dir>/<YYYY-MM-DD>.jsonl`, `trace_dir` from config (`~/Library/Logs/po-agent/trace` in `config/test.toml`). Written only when the folder's parent exists: the Mac Mini wrapper makes `~/Library/Logs/po-agent`; the laptop and CI have none, so they write nothing. The date is the run window's (Perth), so one working day is one file.
- **Kept 90 days:** at run start, right after config is loaded, files named `<date>.jsonl` older than 90 days are deleted; nothing else in the folder is touched.
- **What:** one JSON object per event, exactly `run_id`, `ts` (UTC), `note_id`, `step` (0-11, `2a`, `W1`-`W5`, `return`, `decide`), `name` (a check: `assignee_check`, `email_notification_unticked`, `read_back.<field>`, `decision`, `error`, `run_end`; or a guard action's mapped name), `outcome` (`pass`, `fail`, a skip reason, `DECIDE_ONLY` or an error's type name) and `duration_ms` (since the run's previous event). Every field has a closed type (`src/po_agent/core/trace.py`); a value outside it is written as null. No message, no traceback, no page text, PDF text, address or Note body.
- **Events:** the run log's events (guard actions, assignee checks, read-backs, the skip decision, the error), with or without `--detailed-log`, and a last `run_end` event: `pass`, or the type of the error the run reported. Guard actions in the booker are written at the end of each W step with that step (5.2), or at the next run-log event, with that event's step (the error's step for a stopped one). The booker's assignee checks (W1, W4) and its Send Email read-backs (before Link to Project, the Choose Project select and Solved) are run-log events too. Every Send Email read-back (take, return, W4, W5) comes from one control and records `ok` true or false: a box still ticked records `ok=false` before the stop (decisions, 20 Nov 2026, one Send Email control). A run-log write that fails never stops a booking.
- **Never stdout:** the run output is unchanged. A trace that can't be written is dropped; the run goes on.
- **Booked event** (decisions, 11 Nov 2026, hold re-check): after W5, one `booked` event (step `W5`, outcome `pass`) that also holds `pln` (`pln_<digits>`), `task_id` (`tsk_<digits>`), `internal_no` (capital letters and digits), `site` (`test` or `live`) and `client` (`b1` or `summit`; task 9.5), each a closed type, dropped when outside it (a client outside it writes no event); the same values as the NOTE "booked" line. An event without `client` was written before 9.5 and is B1's. Every other event has none of these keys. Each hold re-check is a `hold_check` event (step `0`, the booking's `note_id`, pass or fail); its guard actions have no `note_id`.

**Hold re-check** (decisions, 11 Nov 2026, hold re-check; MySys released a live hold silently on 11 Nov). In `run` and `run --decide-only`, right after login, before the stale-Note read and before any Note is taken:
- **Which:** the run's own site's and client's `booked` events (test and live, B1 and Summit share the Mac Mini's trace folder) in the trace files of today and the previous working day (Perth; Monday reads Friday's), newest first, each task once, at most 10. No trace or none listed: nothing is read or printed.
- **Read only,** with step 8's reads (reload, Projects search by the internal number, the match rule, the project by its pln link), then the task's header row and Status in the settled task table (rows 07, 12). **Un-Hold** in that row and a Status starting "On-hold" (any note) is held; **Cancelled** is a person's choice, not an alert; anything else, the task not on the project, or a match that isn't the booked pln: `ALERT HOLD_LOST` (Code style → Run output). No click on Hold, Un-Hold or anything that writes; no new guard action.
- **Then:** a reload, and the run goes on as usual. A read that fails is `UNEXPECTED_SCREEN`, exit 1, before any Note.

**Live order** (each step its own dated `docs/decisions.md` entry): read-only `spike` on live, then `run --decide-only` on live, then `run` booking **one PO per run, watched** (gate 5's trace check on the first), then full hourly runs (gate 4's backup admin and the heartbeat on first).

## Client 2: Summit Home (`summit`), phase 1

**Status:** spec slice, 23 Nov 2026 (decisions, 23 Nov 2026, Summit entries). Nothing built yet; the plan comes next. Everything above stays B1's rule unless this section says otherwise; where they disagree for a Summit run, this section wins.

### Objective

Book Summit Home's compaction POs on **live** MySys the way Joey does by hand (his 24 steps, `private/summit/process-2026-11-23/process.md`), with the same shared guard and booker as B1 (ADR-003, Accepted 23 Nov 2026, option C), as a **separate hourly run** with its own MySys login, "Agent 2 (Summit Homes)". Same promise as B1: every check passes before the first write, every write is read back, and anything uncertain leaves the Note where it was.

There is **no test-site phase** for Summit (Joey, 23 Nov 2026: "forget about the test website, just do it in the production website"). CLAUDE.md Must never #3 is unchanged: Claude never logs in to, runs on or maps live. Claude builds and proves Summit offline; Joey runs every live step on the Mac Mini ([Testing and go-live](#summit-testing-and-go-live)).

**Done when:** offline tests and seam 1 (fake Summit POs) green in CI; the real-PO seam on Joey's real Summit POs `false PROCEED: 0`; then Joey's live spike, decide-only and watched one-PO runs pass in that order; then hourly runs.

### What is shared with B1, and what is Summit's

| Layer | Summit uses | Change needed (built in the plan's refactor, B1 behaviour unchanged) |
|---|---|---|
| `mysys/guard.py` | The same guard, denylist and allowlist | **Two new actions** `set_source_filter` (the Note Pool's Source select, `filter_source`, row 01/26) and `open_source_filter` (a CLICK on a visible select named `filter_source` only, in the scope the driver passes, the Note Pool panel, which loads its options; the guard's only click on a select; `spike` moves the pointer off the menu first, as `run` does; decisions, 27 Nov 2026, Source options load on open), and `unlink_assignee` (the Assignee block's `unlinkUser` Unlink only, for a `---` return; Guard additions; decisions, 27 Nov 2026, Summit `---` return by the Assignee Unlink): guard PRs, Joey's to merge (CLAUDE.md Must never #9). Nothing else in the guard changes: `set_locked_filter` already takes "Unlocked", `select_note_user` any user, `set_creator` any option that exists |
| `mysys/driver.py`, `booking.py`, `wait.py` | Login, Note Pool, Note window, download, Projects search, W1-W5, every read-back, the Send Email control | No `b1` import and no client constant in `mysys/` (ADR-003 decision 3): the filters to set, the Source column read, the body rule, the Creator, the expected Documents file name and the return target come from the client profile or the `Proceed`. The Tasks read returns every task's name, status and Task Creator (`MySysLookup.project_tasks`, task 9.8); B1's duplicate check reads its Compaction Test ones |
| `core/` | Run loop, run controls, output, trace, run lock, secrets, config | A client choice (`--client b1|summit|summit_variation`, default `b1`) next to the site; per-client secrets, lock, kill switch and caps (below) |
| `src/po_agent/summit/` (new, beside `b1/`) | Title rule, PDF rules (two readers), company table, creator rule, decision engine | All new; no browser code, as `b1/` |

### Which Notes (list level, no click)

In `run`, `run --decide-only` and `spike`, logged in as Agent 2:
- **Note Pool filters:** Source = `source_filter` (the receiving mailbox; new guard action). Live's Source select lists only "All Sources" until it is opened, so when the option isn't there the agent opens the select (`open_source_filter`) and waits up to 15 s for exactly one option with that exact text; if it never comes, the guard refuses `set_source_filter` (`GUARD_REFUSAL` `OPTION_NOT_FOUND`), nothing selected (decisions, 27 Nov 2026, Source options load on open), Locked/Unlocked = **Unlocked**, Assigned Pool and Assigned User at their defaults (Summit has no pool), Status Pending (never set), Search/filter empty. Each read back, as B1's: a filter that doesn't read back as set is `UNEXPECTED_SCREEN`, exit 1, before the list is read.
- **Eligible row:** the **Source** column equals the client's `sender` exactly (the bare address; the list shows no display name), the Project cell reads `---`, the Assignee passes the **assignee rule** below, and the Subject/Note title has the Summit shape: `<company> - <any text> - PO: <PO> - <any word>`, where `<company>` is the text before the first ` - ` and `<PO>` is three groups of digits joined by `/` (fake example `123456/020/01`), exactly once. READY or ISSUED in the title doesn't matter: the PDF decides (Joey, 23 Nov 2026). As built (task 9.11; decisions, 25 Nov 2026, Summit Note Pool list): the shape is matched on the whole Subject/Note cell (live shows a Summit email Note's title alone there), each part non-empty and `<any word>` without a space, so a cell with more after the word is untouched; "exactly once" is one `PO:` label and the PO's value once in the cell. Summit's read takes the Source column too: a list without one is `UNEXPECTED_SCREEN` (B1's reads don't take it).
- Anything else is untouched, with no NOTE line (as B1's step 0). Order newest first by Note ID; page 1 only, and a second page is `ALERT MORE_PAGES` as for B1 (the spike shows whether the filtered list fits one page; open question S3).
- **Assignee rule** (Joey, 24 Nov 2026; replaces 23 Nov's "any assignee"): Summit Notes arrive in the Note Pool unassigned (`---`). The **first run of the day** (a run that starts before `any_assignee_before`, 08:00 Perth, so the 07:30 run) takes a Note whatever its assignee, except an agent account (`Agent 1 (B1 Homes)`, `Agent 2 (Summit Homes)`; Agent 1 was "Agent 1 (MySys Only)" before 30 Nov 2026), to catch Notes an admin picked up overnight. **Every later run** takes only Assignee `---`. The run decides from its own start time (no state between runs). B1's "the Assignee must be the pool" stays B1's. As built (task 9.11): the agent accounts are the client file's `agent_user_name` and the site file's (Agent 1), compared trimmed and case-insensitive; 08:00 is in the site's run-window time zone (Perth); a blank Assignee cell is never eligible.

### The peek: every check before the take

ADR-003 decision 4, widened (Joey, 23 Nov 2026: "全部檢查完才 Assign"): for each eligible row, up to the peek cap, the agent decides **everything read-only first** and assigns the Note to Agent 2 **only on PROCEED**:
1. Find the Note again (Assigned Pool = All Pools, Search/filter = the Note ID, the row whose ID equals it), open it, and read: "Assignee:" (kept as the **original assignee**), the window shows **Link to Project** (else `NOTE_ALREADY_LINKED`), the attachment count (B1's rule: exactly one `.pdf` link, else `NO_PDF` / `MULTIPLE_PDFS`), the email body.
2. Download the PDF (B1's download rule: run-scoped folder, read into memory, deleted at once). Read it with both code readers; the PDF checks below.
3. Reload, Projects search, open the project, read the settled Tasks table: the project checks below.
4. Decide. No write, no Assign, no Send Email click happens in steps 1-4: only the read-only actions B1 already uses to find, open and download (`open_note`, `refresh_note_pool`, the Note ID search, `download_attachment`, the project search and opening clicks).

A Note that fails any check is **untouched**: no Assign, no status change, nothing written. It prints a NOTE line `"outcome": "untouched", "reason": "<skip reason>"` so Joey can read the run against the Notes; business skips never alert. Because nothing is stored between runs, the same Notes are peeked again every run.

`run --decide-only` for Summit therefore **never assigns or writes anything**: it peeks, decides and prints `"outcome": "untouched", "reason": "DECIDE_ONLY"` (with the pln) for a Note that would be booked.

As built (task 9.12; decisions, 25 Nov 2026, Summit peek and decide-only): the original assignee is kept exactly as "Assignee:" reads it (a user, a pool or `---`); the decision reads the title from the Note Pool cell; the peek cap is `max_peeks_per_run` (Notes opened, newest first) and the run cap counts bookings only; an `UNEXPECTED_SCREEN` (the body rule, the Client Internal No.) stops the run with its ALERT, as B1's (7.2). Since 9.14 `run --client summit` books. `RUN_SUMMARY` counts `untouched` Notes in neither `skipped` nor `booked`, so a Summit decide-only summary reads `skipped 0`: Joey counts the NOTE lines at S.3. The email body is read once its text is the same on three reads in a row (about a second), so a body still arriving is never read cut short (9.12 second-model review).

**Why opening is allowed:** open question 8 showed on the test site that opening a Note and downloading its PDF adds no log line and changes no assignee or status. It was never checked on live: the first live decide-only run checks it (go-live step S.3).

### Decision checks and skip reasons

In this order (cheap first, so a non-compaction PDF costs no project search):

| Check | Rule | Skip reason |
|---|---|---|
| Already linked | Note window shows Link to Project | `NOTE_ALREADY_LINKED` |
| Attachment | exactly one `.pdf` (B1's rule) | `NO_PDF`, `MULTIPLE_PDFS` |
| PDF readable | pdfplumber and pypdf both give text | `PDF_UNREADABLE` |
| Compaction | the PDF's Description holds `COMPACTION TEST`, on both readers' text | `NOT_COMPACTION` |
| Readers agree | the company line, the `Purchase Order No:` value and the compaction finding are equal on both readers' text | `READERS_DISAGREE` |
| PO number | the PDF's `Purchase Order No:` value equals the title's `PO:` value exactly (Joey, 23 Nov 2026). The attachment's file name is **not** compared | `PO_MISMATCH` |
| Company known | the title company and the PDF's top-left company each name a row of the creator table, directly or by an alias. A project whose Company names no row is not a match (Project row below: `PROJECT_NOT_FOUND`; Joey, 25 Nov 2026: a Summit project under a company outside the table won't happen) | `COMPANY_UNKNOWN` (new) |
| Project | Projects search by the Client Ref No. = the PO before its first `/`; a row whose Status cell reads exactly `Cancelled` (trimmed) is dropped first (Joey, 4 Dec 2026: a Cancelled duplicate project with the same Client Ref No. no longer makes the match ambiguous; Agent 3 still counts it); a row matches when Client Ref No. (trimmed, case-insensitive) equals it **and** its Company is one of the table's companies. Exactly one → its pln; none → `PROJECT_NOT_FOUND`; more, or a second page → `PROJECT_AMBIGUOUS`. The project window's **Client Internal No.** must equal it too, else `UNEXPECTED_SCREEN` (as B1) | as listed |
| Company agrees | title and PDF map to the **same** table row (Joey, 23 Nov 2026), and the project Company maps to that row too, with two widenings (Joey, 4 Dec 2026): a **Summit New Homes** project also agrees when the title and the PDF each read one of its `also_agrees` names (New Gen and EasyStart, New Generation and EasyStart); a **Summit Projects** project agrees with any title and PDF row (`agrees_with_any_row`). Title and PDF on two different rows still mismatch on either (safe side, Joey to confirm; decisions, 4 Dec 2026). Agent 3 keeps the three names on one row | `COMPANY_MISMATCH` (new) |
| Duplicate | any Compaction Test task on the project not Cancelled → skip, whatever its PO (Joey, 23 Nov 2026). A Cancelled one doesn't block a Summit booking (Joey, 25 Nov 2026; unlike B1 live, which counts it); its number is still recorded for W2 | `DUPLICATE_TASK` |
| Creator | the project row's creator; for a "Project Creator" row, the project window's Project Creator (below) | `CREATOR_UNKNOWN` (new) |

**No address check for Summit** (Joey, 23 Nov 2026; decisions, 23 Nov 2026, Client Internal No. check): `b1/address.py` and the Job Address agreement are not used. The identity link is instead: two readers agree on the PO, the PDF's PO equals the title's, exactly one project with that Client Ref No. and a Summit Company, its Client Internal No. equal again, and the company agreeing (one row, or one of the two widenings of 4 Dec 2026).

**PDF patterns** (task 9.7, `summit/reader_rules.py`; pinned on Joey's 11 real Summit PDFs in `private/summit/pdfs/`, looked at as masked shapes; decisions, 25 Nov 2026, Summit PDF patterns), read the same way on both readers' text:
- **Company line:** the first non-empty line, trimmed (the table lookup is the decision engine's).
- **PO:** the `Purchase Order No:` value, three groups of digits joined by `/`; a later page may repeat the same value. No value, a malformed one, or two different ones is `PO_MISMATCH` (open question 3: Joey will resolve different ones by the site address, suburb + street name, one project only; after phase 1, decisions, 25 Nov 2026).
- **Compaction:** `COMPACTION TEST` in capitals as the **item row's description only** (Joey, 25 Nov 2026), between the first line starting `DESCRIPTION` and the first totals line (`Total:` or `GST:`). An item row is a line that is exactly `COMPACTION TEST`, starts with it followed by the quantity (pdfplumber), or ends with a price and the unit glued onto it (pypdf, `99.00EACOMPACTION TEST`). The phrase inside any other line (a note such as "NO COMPACTION TEST REQUIRED", "RECOMPACTION TEST", "COMPACTION TESTING") never counts; an odd layout reads as not found. Neither reader finds it -> `NOT_COMPACTION`; one only -> `READERS_DISAGREE`.
- A reader that reads no text is `PDF_UNREADABLE`.

### Creator table

Company names, creators and aliases may be committed; they are in `config/clients/summit.toml` (shape below). Keyed by the project Company's row (the Company agrees check above):

| Company (row) | Aliases | Creator |
|---|---|---|
| Summit Easystart | New Gen and EasyStart; New Generation and EasyStart (older Note titles; Joey, 26 Nov 2026) | NH Sub Floor |
| Summit Homes Group | - | Compactions |
| Summit New Homes (also agrees with New Gen and EasyStart and New Generation and EasyStart on the title and PDF; Joey, 4 Dec 2026) | - | NH Sub Floor |
| Summit SouthWest | Summit South West (MySys's spelling; Joey, 25 Nov 2026) | Compactions |
| Summit Granny Flats | - | Alison Wells (Joey, 26 Nov 2026) |
| Summit Projects (MySys's spelling; Joey, 26 Nov 2026; its project agrees with any title and PDF row, Joey, 4 Dec 2026) | Summit Developments (Joey, 24 Nov 2026); Summit Project (the row's old name) | Project Creator |
| Summit Renovations (was Summit Home Improvement) | - | Project Creator |
| Summit Homes Display | - | Project Creator |

Summit North West is an old name that won't appear again (Joey, 25 Nov 2026): no row, so a project under it is not a match (`PROJECT_NOT_FOUND`).

The Project Creator rule replaces the previous-task rule (Joey, 4 Dec 2026, after a Summit Renovations PO was skipped `CREATOR_UNKNOWN` every run): the creator of a Summit Projects, Summit Renovations or Summit Homes Display project is its Project Creator, as staff picked in 3 real Summit Projects bookings seen in S.0, not the Task Creator of its latest task (23 and 26 Nov 2026).

Names are compared trimmed and case-insensitive, whole name only. A name not in the table (including a company the paper list strikes out) is `COMPANY_UNKNOWN`: a missing alias costs coverage, never a wrong write.

**Project Creator** (Joey, 4 Dec 2026): the project window's Client block, the text after the bold label `Project Creator:` (screen-map row 07, a link), trimmed. Read only for Summit (Agent 2), at every project read: the peek, W1's reopen and the hold re-check (whatever the row; Agent 2's read also drops Cancelled rows there, so a recent booking whose project was later Cancelled re-checks as not found, a HOLD_LOST alert, nothing written). Empty or `---` → `CREATOR_UNKNOWN`. The Tasks table no longer decides the creator.

The creator travels in the `Proceed` (ADR-003 decision 3), with the full PO, the pln, the email body, the Note's original assignee and, for a Project Creator row, the Project Creator (W1's recheck) and replaces B1's `Perth Scheduling` in every Creator write and read-back (W1 form, W2 new-task row and task detail).

### The take and the booking

On PROCEED in `run`:
- **Take:** the kill switch re-read (`Controls.before_take`), find the Note again; its "Assignee:" must still read the original assignee, else `"outcome": "untouched", "reason": "NOTE_TAKEN"`. Untick Send Email and read it back (the shared control, kept as is; no longer a Must-never rule since 2 Dec 2026: decisions, 2 Dec 2026, Send Email Must-never removed), user list = `Agent 2 (Summit Homes)`, pool list `--Select Pool--`, **Assign**, read back as B1 (Assignee reads the agent, a new "User Assigned" log line). The window must still show Link to Project.
- **W1-W5 as B1** ([MySys screen rules](#mysys-screen-rules)), with these values: Creator = the decided creator (if the option is not in the Creator select: close the browser context, `WRITE_NOT_STARTED`, reason `CREATOR_UNKNOWN`, Note returned); PO Number = the full PO; Documents = the PDF; Note = the email body; Hold note `ON HOLD UNTIL CALL UP`; Link to the pln; Solved. W1's recheck of the project also requires, for a Project Creator row, the same Project Creator (trimmed) as decided, else `WRITE_NOT_STARTED`. Read-backs as B1, with Lodged By and "Solved by" = Agent 2, and Task Creator = the decided creator.
- **Email body:** the Note window's email body is one `iframe` (an HTML table, a line of text and a Disclaimer; Joey copies all of it). Rule: exactly one `iframe` in the Note window whose body text is not empty, still empty after 15 s or more than one → `UNEXPECTED_SCREEN`. Its text, line breaks kept, is the task Note; read back whitespace-collapsed as B1. B1 keeps its "ends with the file name" rule. As built (task 9.12): read once the window holds an iframe and every iframe has its text, or after 15 s; a `<pre>` is never Summit's body; table cells read tab-separated.
- **Documents file name:** the Documents row's name is compared to the PDF's file name after MySys's own renaming: MySys files a `-` in the name as `_` (open question S4, answered in S.0, 26 Nov 2026, on staff uploads of Summit POs). Any other mismatch stops before Submit as `WRITE_NOT_STARTED`, which is safe.

As built (task 9.14; decisions, 26 Nov 2026, Summit booking): the shared booker runs with Summit's `Proceed`, Agent 2 and the client file's `project_document_type`. **Creator:** the Creator select's option texts are read before anything is selected; the creator must equal exactly one of them after stripping surrounding whitespace on both sides, case-sensitive, and that option is chosen as the page shows it; none or more than one is `WRITE_NOT_STARTED`, reason `CREATOR_UNKNOWN`, nothing selected (an option that repeats its label or shows a mangled apostrophe simply doesn't match; no repair). The check is shared with B1, whose `Perth Scheduling` is an option on both sites. **W1's recheck:** after the reopen, the Project Creator is read again; a Project Creator row proceeds only if it reads the same as at the peek, trimmed, else `WRITE_NOT_STARTED` before Create New Task opens (decisions, 4 Dec 2026; it replaced the previous-task recheck). **Documents name:** the upload keeps the PDF's own name; the W1 Documents block must show exactly that name or exactly the name with every `-` as `_`, and W2's Documents tab File must start with one of the two (after Submit a mismatch is `ACCURACY_BREACH`, as B1). Which form MySys shows for the agent's own upload is seen at the first watched run (S.4). **Body:** carried as the iframe read it (several lots included), the W1 Note read back exactly, the task detail's Notes whitespace-collapsed (B1's read-backs). A Note taken and stopped at W1 goes back under 9.13's rules (a `---` one by the Assignee Unlink since 27 Nov 2026); one not returned stays with Agent 2, and its ALERT "run stopped; Note not returned" carries the stop's reason (`reason=CREATOR_UNKNOWN`). `run --client summit` books up to `max_notes_per_run` Notes per run: 15 for the hourly runs (decisions, 27 Nov 2026, Summit cap 15), 1 for the first live runs.

### Return to the original assignee

A Note is returned only when it was taken and then stopped **before Submit** (kill switch before W1/W2, `WRITE_NOT_STARTED`, a W1 recheck change). With the peek, every business skip happens before the take, so a return is rare. One **Assign**, never Unassign (Joey, 23 Nov 2026); for `---` the Assignee block's user Unlink, no other Unlink (Joey, 27 Nov 2026):
- Original assignee a **user** (an option of the Note window's user list): user list = that user, pool list `--Select Pool--`.
- Original assignee a **pool** (an option of the pool list): B1's return (user list `--Select User--`, pool list = that pool).
- Original assignee **`---`**: the Assignee block's user Unlink, `unlink_assignee` (Joey, 27 Nov 2026; replaces 26 Nov's "好，先留給 Agent 2"), never an Assign: Assign with `--Select User--` and `--Select Pool--` changes nothing in MySys (open question S6, S.0). Only while "Assignee:" reads Agent 2; Send Email unticked and read back first; then read back "Assignee:" `---`, exactly one new log line "User Assigned: ... Unassigned from <Agent 2> to" with an empty target, and no `unlinkUser` button left (the user list and Status stay stale: not read). Any failure: `ALERT UNEXPECTED_SCREEN` (fixed detail "run stopped; Note not returned"), exit 1. Before the press (refused, Send Email still ticked, "Assignee:" not Agent 2) and when "Assignee:" doesn't read `---` after it, the Note stays with Agent 2 and the stale-Note stop holds later Summit runs until a person moves it; when only the log line or the button read-back fails, "Assignee:" already reads `---` and the Note is back, so the operator checks "Assignee:" first (`docs/ops-runbook.md` 3.4a). Email: Joey's test press with Send Email ticked sent nothing he saw (Agent 2's MySys email is a dummy address; 27 Nov 2026).
- The name in both lists or neither: the Note stays with Agent 2, `ALERT UNEXPECTED_SCREEN` (fixed detail "run stopped; Note not returned"), exit 1; the stale-Note stop holds later Summit runs until Joey moves it by hand.
- Read back: "Assignee:" reads the target and a new "User Assigned" (or pool) log line (for `---`, as above). Every return unticks Send Email first, through the shared control.

As built (task 9.13; decisions, 26 Nov 2026, Summit take and return): the take is B1's (`driver.take_note`), after the kill switch is re-read (off: nothing taken, exit 0) and the Note is found again with "Assignee:" equal to what the peek read; Link to Project is read right after it (not shown: `UNEXPECTED_SCREEN`, a stop before Submit). The return target is "Assignee:" as the peek read it, whitespace around it stripped, matched exactly and case-sensitive against the Note window's user and pool option texts, placeholders left out, never a near match; a pool goes back by B1's return (Status read back Pending). A Note not returned stops with `ALERT UNEXPECTED_SCREEN` "run stopped; Note not returned" and its `note_id`. `---` is checked before any list is read and goes back by the Unlink, as the `---` line above says (decisions, 27 Nov 2026, Summit `---` return by the Assignee Unlink). The return reuses B1's stop path: a fresh browser context, none on Ctrl+C.

From Submit on, B1's partial-write rule holds unchanged: the Note stays with Agent 2, the run stops.

### The separate run

| What | B1 | Summit |
|---|---|---|
| MySys login | Agent 1 (display name **Agent 1 (B1 Homes)**: on live since 30 Nov 2026, on the test site since 1 Dec 2026) | **Agent 2 (Summit Homes)**, its own account |
| Secrets | `mysys_live_username`, `mysys_live_password` | `mysys_live_summit_username`, `mysys_live_summit_password` (env `PO_AGENT_MYSYS_LIVE_SUMMIT_USERNAME` / `_PASSWORD`). Live secrets: only Joey sets or reads them, on the Mac Mini (Must never #3; the `mysys_live_*` prefix keeps them under it) |
| Sites | test and live | **live only**: `--site test --client summit` is `ALERT CONFIG`, exit 2 |
| Config | `config/<site>.toml` | `config/<site>.toml` (host, run window, trace, `stale_read`) plus `config/clients/summit.toml` (client values). The live host stays only in `config/live.toml` (Must never #3 unchanged) |
| Kill switch | `enabled` in the site file | site `enabled` **and** the client file's `enabled`; the wrapper reads both from `origin/main` |
| Run lock | `state/run-<site>.lock` | `state/run-<site>-<client>.lock` (the two clients' runs don't block each other: different accounts) |
| Stale-Note stop | Agent 1's My Notes | **Agent 2's My Notes** (`stale_read = "my_notes"`): any Pending row is stale. So from go-live step S.1 on, no person assigns Notes to Agent 2 by hand |
| Hold re-check | its own site's `booked` events | its own site's **and client's** `booked` events (the event gains `client`; an event without one is B1's) |
| Caps | `max_notes_per_run = 10` | `max_notes_per_run` (bookings; 15 for the hourly runs, 1 for the first live runs; the 12 minutes and the peeks bind first) and `max_peeks_per_run` (Notes opened; open question S3) in the client file; `max_run_minutes` as the site's |
| Mac Mini | `au.com.prompteng.po-agent`, wrapper `run live`, at :07 | its own launchd job `au.com.prompteng.po-agent.summit` (`scripts/au.com.prompteng.po-agent.summit.plist`) and wrapper argument (`macmini-run.sh <mode> live summit`) at **:30**, 07:30-17:30 Monday-Friday Perth (Joey, 24 Nov 2026); its own Healthchecks check `po-agent summit` (cron `30 7-17 * * 1-5`, keychain `healthchecks_ping_url_summit`); alert issues `po-agent alert summit <run_id>`; no GitHub heartbeat (it stays B1's); its own Playwright browsers (`~/Library/Caches/ms-playwright-summit`), so neither run kills the other's (task 9.15). All Joey's (`scripts/macmini-run.sh`, the plists and `docs/macmini-setup.md` are ask-first); his steps: `docs/macmini-setup.md` section 13 |
| Run output | as today | `RUN_SUMMARY` gains `"client": "b1|summit"` (B1's too); NOTE lines unchanged in shape, `po_number` is the full Summit PO |

Commands (once built; on live only Joey runs them, on the Mac Mini):

```text
Pre-flight:   uv run po-agent preflight --site live --client summit
Spike:        scripts/macmini-run.sh spike live summit         login as Agent 2, filters, eligible count, page-1 check
Decide only:  scripts/macmini-run.sh decide-only live summit   peek and decide, no Assign, no write
Run:          scripts/macmini-run.sh run live summit
```

`config/clients/summit.toml` (shape; values from Joey, 23 Nov 2026):

```toml
client = "summit"
sites = ["live"]                    # no test-site profile
enabled = true                      # kill switch, with the site's; flipped on by its own PR before the spike (S.2; decisions, 26 Nov 2026)
agent_user_name = "Agent 2 (Summit Homes)"
source_filter = "support@prompteng.com.au"         # Note Pool Source filter (receiving mailbox)
sender = "noreply@summithomesgroup.com.au"         # Source column must equal this
locked_filter = "Unlocked"
any_assignee_before = "08:00"     # Perth; a run starting earlier takes any non-agent assignee, later runs only `---`
max_notes_per_run = 15              # bookings per run, hourly (decisions, 27 Nov 2026, Summit cap 15)
max_peeks_per_run = 10              # Notes opened per run; set from the spike and decide-only (S3)
project_document_type = "Client Documents"         # W2 Type (S4, confirmed in S.0)

[[company]]
name = "Summit Easystart"
aliases = ["New Gen and EasyStart", "New Generation and EasyStart"]
creator = "NH Sub Floor"

[[company]]
name = "Summit Projects"
aliases = ["Summit Developments", "Summit Project"]
creator_rule = "project_creator"
agrees_with_any_row = true        # (Joey, 4 Dec 2026)
# ... one [[company]] per table row; exactly one of creator / creator_rule;
# Summit New Homes: also_agrees = ["New Gen and EasyStart", "New Generation and EasyStart"]
```

### Summit real data

- May be committed: the company names, aliases and creators above, the agent and staff user names in the config, the Source and sender addresses, fake PO numbers.
- Never committed (Must never #6): Summit PDFs, homeowner names, site addresses, Note titles (they carry the address), Note bodies, real PO numbers or plns. They stay in `private/summit/` (laptop) and MySys. There are no Summit trial POs, so CLAUDE.md's trial-PO exception does not cover any Summit identifier.
- Run output on the Mac Mini carries the PO number and pln, as B1's (stdout contract); alert issues drop `note_id` as today.

### Summit testing and go-live

**Offline (Claude, CI):**
- Fakes: `tests/fakes/` gains Summit-shaped Notes (fake sender domain, fake companies' rows, a fake long iframe body with a table and disclaimer). Tests prove: no Assign or other write before PROCEED (the guard history holds only read-only actions for an untouched Note); decide-only writes nothing; the take refuses a changed assignee; each return target (user, pool, `---` to the fallback, unknown name stays with an ALERT); the Creator from the table and the Project Creator reaches the W1 form and every read-back; W1's recheck of the Project Creator; B1's runs and seam-2 expectations unchanged.
- Seam 1 for Summit (`tests/seam1/summit/`): fake fixture POs as B1's (fake text for both readers in a cases file, corrupt and image-only bytes built in the test; a fake-PDF generator only if a reader case needs real bytes, decided in the readers task) and their mutations, one case per row of the decision table, each alias, each company pair that disagrees, a Project Creator project with an empty or `---` Project Creator, each widening of 4 Dec 2026 and its near misses, a Cancelled duplicate search row, a Note title whose PO differs from the PDF's. **Zero false PROCEED.**
- A change under `mysys/` or the booker is proven by the offline tests and `check.py`/CI, then the first live hourly run after Joey moves the `production` tag, checked against its run output; B1's seam 2 on the test site is no longer run (Joey, decisions, 3 Dec 2026). Summit itself has no seam 2.

**Real-PO seam (Claude, laptop only, `-m real_data`):** Joey saves Summit POs in `private/summit/pdfs/` (original file names; READY and ISSUED titles, at least one non-compaction PDF, one per creator kind where he can), with `private/summit/fixtures/cases.toml`: the Note title and body, the original assignee, the MySys lookup he copies by hand (search rows with their Status, Client Internal No., the Project Creator for a Project Creator row, the Tasks table with each task's name, status and Task Creator) and the expected result. `false PROCEED: 0`, agreement per field and coverage reported. The 10 Nov live-lookup exception is not widened: Joey copies Summit lookups himself, or logs in himself with the agent account as that exception says. A worktree session can't write the main checkout's `private/` (the worktree isolation hook; it is not loosened for this): it drafts `cases.toml` in its own worktree's git-ignored `private/summit/fixtures/`, copies `private/summit/pdfs/` there from the main checkout (reading it is allowed), runs the seam with `SEAM1_PRIVATE_DIR=<worktree>\private`, and gives Joey one paste-ready PowerShell line to copy the folder over by hand on the laptop, `Copy-Item -Recurse -Force <worktree>\private\summit\fixtures <main checkout>\private\summit`, then reruns the seam without `SEAM1_PRIVATE_DIR` once he has; `/start-task` gives a session that writes private fixtures the same steps (friction log, 26 Nov 2026; decisions, 27 Nov 2026, friction rows).

**Screens not seen yet** (gap-map section 7): Joey screenshots them **by hand on live during his own Summit work** into `private/summit/`, or the first live run below checks them safely:

| Screen | By hand (Joey, on live) | Otherwise caught by |
|---|---|---|
| Creator select options on Summit projects (NH Sub Floor, Compactions, Alison Wells, a Project Creator name) | open Create New Task on a few Summit projects, screenshot the open list, abandon | W1 before Submit (`WRITE_NOT_STARTED`) in a watched run |
| Documents file name with a `-`; Type of the row; Sale Office default | a past Summit task's Documents row and form | W1 read-back before Submit |
| Locked/Unlocked after an Assign to Agent 2; Agent 2's My Notes lists it | after he assigns one by hand (before S.1) | the first watched run's stale read |
| Note Pool count at Source + Unlocked + Pending | the footer | the spike (`MORE_PAGES`) |
| Opening a Note and downloading its PDF changes nothing | the Note's log after decide-only | S.3 |

S.0 (25-26 Nov 2026) saw the first four rows by hand: `docs/screen-map.md` 1.7, Live: Summit S.0.

**Live steps (Joey, Mac Mini, in the G.5-G.7 order; each with its own dated `docs/decisions.md` entry first):**

| Step | What | Passes when |
|---|---|---|
| S.0 | By-hand screenshots above; 3-5+ real Summit POs and `cases.toml` in `private/summit/` | Screens written into `docs/screen-map.md` (redacted); real-PO seam `false PROCEED: 0` |
| S.1 | Agent 2's secrets in `poagent`'s Keychain; `po-agent preflight --site live --client summit`; Agent 2's My Notes holds no Pending Note and the team stops assigning to Agent 2 by hand | pre-flight exit 0 |
| S.2 | Kill-switch PR flips the client's `enabled` (from its merge `run live summit` books: until S.4 Joey runs only `spike` and `decide-only`, and loads no Summit job before S.5; decisions, 26 Nov 2026, S.2); Joey moves the `production` tag; `spike live summit` (G.5) | exit 0, eligible count read, no `MORE_PAGES`; at least 1 eligible when Joey knows a Summit Note is waiting (unlinked, Assignee `---`), else a list-level rule is missing it (decisions, 25 Nov 2026, Summit Note Pool list) |
| S.3 | `decide-only live summit` (G.6) | Joey reads every NOTE line against the Notes; one peeked Note's log shows no new line and the same assignee |
| S.4 | `run live summit`, `max_notes_per_run = 1`, watched (G.7); 5.2's trace check on the first booking. Waived on 27 Nov 2026 when no compaction-test Note came in: S.4 ran watched and booked nothing, and the first booking came on a scheduled run at S.5 (decisions, 27 Nov 2026, Summit go-live waiver) | exit 0; each booked task correct in MySys (Creator, PO, Documents, Note, On Hold, linked, Solved) |
| S.5 | The Summit launchd job and Healthchecks check loaded (G.8) at `max_notes_per_run = 1`; Joey checks the first booking in MySys (Creator, PO, Documents name `-` or `_`, On Hold); only then the cap raised by its own PR (decisions, 27 Nov 2026, Summit go-live waiver) | first hourly run watched, exit 0, Healthchecks check up; the first booking correct in MySys |

A miss at any step stops the order until it is understood, as for B1.

### Out of scope (phase 1)

- Any Summit run on the test site; Summit Notes or Creator users seeded there.
- Paging past page 1; a state file of peeked Notes.
- The duplicate check by PO number (Summit uses B1's strict rule).
- A third client; generalising past what B1 and Summit share (ADR-003 rule of three).
- `po-agent demo` for Summit.

### Open questions (Summit)

- **S1** Closed (24 Nov 2026): Joey saved 11 real Summit POs at the top of `private/summit/`; the readers task moves them into `private/summit/pdfs/`.
- **S2** Closed (Joey, 24 Nov 2026): Summit Project covers Summit Developments; MySys spells the company Summit Projects, the same row (Joey, 25 Nov 2026), and the row is now named Summit Projects (Joey, 26 Nov 2026).
- **S3** Volume: how many Notes Source + Unlocked + Pending lists (page 1 = 50), and so `max_peeks_per_run` and `max_run_minutes`; set from the spike and decide-only timings. S.0 (25 Nov 2026, mid-afternoon, not shown to be a busy time): 10 items, one page.
- **S4** Closed (S.0, 26 Nov 2026): MySys files a `-` in an uploaded name as `_` (seen on staff uploads, not yet on the agent's); the Type is Client Documents; Sale Office defaults to "Prompt Engineering Pty Ltd" on Summit projects.
- **S5** Closed (S.0, 26 Nov 2026, on the test site): a Note assigned to Agent 2 is listed under Locked, not under Unlocked, and Agent 2's My Notes lists it.
- **S6** Closed (S.0, 26 Nov 2026): Assign with `--Select User--` and `--Select Pool--` changes nothing, even after a reload. By hand, the Assignee block's Unlink (`click: unlinkUser` while the Note is on a user) leaves "Assignee:" reading `---` (test site). Joey (26 Nov 2026): for phase 1 a `---` Note stayed with Agent 2 with the ALERT; since 27 Nov 2026 the agent returns it by that Unlink, `unlink_assignee` (Return to the original assignee; Joey saw no email from his test press).

## Agent 3: Summit variations (`summit_variation`), phase 1

**Status:** spec slice, 30 Nov 2026, from Joey's interview of 30 Nov 2026 (decisions, 30 Nov 2026, Agent 3: Summit variations). Built offline through 10.11 (peek, take and return, the writes V1-V5, the Mac Mini wrapper and plist); kill switch `enabled = true` since V.2's PR (decisions, 3 Dec 2026, V.2: Agent 3 kill switch on), live only through Joey's V.2-V.5; Joey approved Phase V in `tasks/plan.md` on 30 Nov 2026 ("Approve plan"). Joey's words, verbatim, and his screenshots and sample POs are in `private/summit_variation/` (laptop only). Everything in Client 2 above stays Summit compaction's rule; this section says only what Agent 3 does differently, and where they disagree for an Agent 3 run, this section wins.

### Objective

When Summit asks for an amended report, book its **Variation(s)** on live MySys the way the admin does by hand (Joey's 10 steps, `private/summit_variation/process-2026-11-30/process.md`): on the project's existing **Residential Analysis** task, and for a site report also on its **Site Classification & Footing Details** task, press **Variation**, fill the New Variation form, Submit, give the new Variation's active stage to its engineer, then **Link and Solve** the PO Note and **Assign** the request Note to Benson Hui. Same shared guard, same promise as B1 and Summit: every check passes before the first write, every write is read back, anything uncertain leaves both Notes where they were.

It is a separate hourly run with its own MySys login, **"Agent 3 (Summit Variations)"** (Joey created it, 30 Nov 2026), **live only** (Joey: "just run it on production website, no need to test on test website"). CLAUDE.md Must never #3 is unchanged: Claude never logs in to, runs on or maps live; Claude builds and proves it offline; Joey runs every live step on the Mac Mini.

**Done when:** offline tests and seam 1 (fake Note A POs) green in CI; the real-PO seam on Joey's 4 sample POs `false PROCEED: 0`; then Joey's live spike, decide-only and watched one-job runs pass in that order; then hourly runs.

### Two Notes per job (list level, no click)

Each job comes as **two Notes**, usually within 30 minutes of each other (Joey), in either order:

| | Note A (the PO) | Note B (the request) |
|---|---|---|
| Sender (Source column) | Summit compaction's `sender`, `noreply@summithomesgroup.com.au`, exactly | any address ending `@summithomes.com.au` (a Summit staff member; Joey: "okay!") |
| Subject/Note title | Summit compaction's title shape, `<company> - <any text> - PO: <PO> - <any word>`, PO three groups of digits joined by `/` (fake `123456/020/03`) | starts with `AMENDED REPORT`, and holds exactly one run of exactly 6 digits: the **client ref** (fake `AMENDED REPORT - 123456 - <address>` or `AMENDED REPORT BRICK CHANGE - <address> - 123456`); other numbers in the address have other lengths |
| Attachment used | its one `.pdf` (the PO) | none: Note B's attachments are ignored, whatever they are (Joey: "ignore the pdf from second email") |
| Text used | none | the email body (Variation Note) |
| End state | Linked to the project and **Solved** (Joey: "always click Solved after finish the last step"; "okay" to Link first) | Assigned to **Benson Hui**; not linked, not solved (Joey: "yes") |

- **Note Pool filters:** Summit compaction's (Source = `support@prompteng.com.au`, Unlocked, Status Pending, each read back); page 1 only, a second page is `ALERT MORE_PAGES`.
- **Both rows:** Project cell `---`; Assignee `---` (Joey: "from now on, the admin will leave it and not assign it to anyone"; no first-run-of-the-day exception: a Note a person has picked up is untouched).
- **Pairing:** a job is a Note A and a Note B whose client ref equals Note A's PO before its first `/` (Joey: "ok"), received at most **2 hours** apart, either order, 2:00 included (Joey, 1 Dec 2026: "the 2 notes should be sent within 2 hours then it can be paired but normally it's within 1 hr"); further apart, both untouched with no NOTE line, as unpaired. Several Note As with the same PO, or several Note Bs with the same client ref: the **latest sent** (the Note's received date and time: the Note Pool list's **Date** column, which is the email's received time (Joey, decisions, 1 Dec 2026, Agent 3 Note Pool list); no Note window is opened for it) is the job's, the older ones are left untouched (Joey: "book the second one only, leave the first one"; "book the latest note, skip first one"; "note sent date and time should be latest"). Two with the same latest date and time: all untouched. A Note A or Note B with no partner is untouched, with no NOTE line: the next hour looks again. Pairing reads the list only, so an unpaired Note costs no click.
- Order: latest sent Note A first.

As built (task 10.5; decisions, 1 Dec 2026, Agent 3 Note Pool list): pure, in `summit_variation/eligibility.py`, on page 1's rows. Note B's Source is a bare address: one part before the domain with no space, `@` or angle bracket, then `request_sender_domain` exactly (`request_sender`, the one rule A3-4's spike may correct). The client ref is the one maximal run of exactly 6 digits (`123456 ... 123456` is two runs: untouched). Repeats are grouped by the client ref, so two Note As whose POs share their part before `/` are one group and the latest PO pairs (Joey, 1 Dec 2026: "book the latest PO, and this situation never happen"). The 2-hour window is checked between the two latest copies: an older copy inside it is never used instead. The latest copy of each group is chosen first and must itself read Project `---` and Assignee `---`: a latest copy a person has picked up or linked leaves the job untouched, never an older copy booked instead. A copy whose Date doesn't read as `<day> <Mon> <year> <hh>:<mm>` (24-hour, two-digit hours, as both sites show) leaves its group untouched, as a tie does. The Date has minutes only, so two copies in one minute are a tie. Jobs sharing Note A's minute: the higher Note ID first. The Note Pool read with Source also reads the Date column when the list has one (never required: Summit's read is unchanged; a row with no Date is never Agent 3's). `summit_variation/client.py` `jobs()` gives each pair as one `Job` (Note A, Note B), so the eligible count counts pairs.

**Agent 2 is unchanged except one line:** its agent accounts (never taken, even by the 07:30 run) gain `Agent 3 (Summit Variations)`. Agent 2 still opens every Note A (it has Summit's title shape) and leaves it `NOT_COMPACTION`, untouched.

### The peek: every check before the take

As Summit's peek, read-only, for each job up to `max_peeks_per_run`:
1. Note B: find it again, open it, read "Assignee:" (must still be `---`), Link to Project shown, the body (Summit's one-iframe rule, all its text, the Disclaimer included: Joey, "include disclaimer"; line breaks kept).
2. Note A: the same reads; exactly one `.pdf`; download it (B1's download rule); both readers.
3. The Projects search and the project, as Summit: Client Ref No. = the client ref, a Summit company, Client Internal No. equal again; then the settled Tasks table.
4. Decide. No Assign, no write, no Send Email click in steps 1-4.

- Before any Note is opened, a Note in two jobs is `ALERT CONFIG`.
- Note B not listed, or either Note's "Assignee:" not `---`: the job is untouched, one NOTE line for Note A `"reason": "NOTE_TAKEN"` (Joey, 2 Dec 2026), nothing written. Note A not found again is `ALERT UNEXPECTED_SCREEN`, as Summit's peek.
- Note B's body is read only when it is unlinked, an unreadable body as empty (`NO_REQUEST_BODY`); Note A's attachments and PDF only when neither Note is linked.
- The Tasks table is read once settled on Agent 3's target tasks, against the select's `(tsk_<n>) [<task>]` options of those names; the project's tasks and the target tasks come from the same rows.
- `max_peeks_per_run` and `max_notes_per_run` count jobs; Agent 3's cap line names jobs.

`run --decide-only` never assigns or writes: it prints `"outcome": "untouched", "reason": "DECIDE_ONLY"` (with the pln) for a job that would be booked. In `run`, a PROCEED goes to the take (The take and the writes).

### PDF patterns (Note A)

Read the same way on both readers' text (Joey's 4 samples, `private/summit_variation/pdfs/`, both readers agree on all 4):
- **Company line** and **PO** (`Purchase Order No:`): Summit compaction's rules.
- **Items:** the lines between the first line starting `DESCRIPTION` and the first totals line (`Total:` or `GST:`). An **item** is a priced row plus the description lines under it. Joey: "Structural drawings re-certification is same item, site report is another item."
  - **Case b:** exactly one item, `STRUCTURAL DRAWINGS`, with a description line starting `RE-CERTIFICATION` (seen: `RE-CERTIFICATION SINGLE STOREY`, `* HOME OR UNIT`, `* VARIATION ONLY`). One Variation: Residential Analysis.
  - **Case a:** that item and exactly one more, `SITE REPORT`. Two Variations: Site Classification & Footing Details, then Residential Analysis (Joey's order).
  - Anything else (no re-certification item, any other priced item such as `COMPACTION TEST`, an item twice) is `NOT_RECERTIFICATION` (Joey: "it will always be re-certification, case a or b only"; anything else is never booked). Words matched in capitals, whole line start only, as Summit's compaction rule (Joey: "yes").
  - The pypdf layout glues price and unit to the name (`50.00EASITE REPORT`), as Summit compaction's; one reader finding a different case is `READERS_DISAGREE`.

As built (task 10.4; decisions, 1 Dec 2026, Agent 3 readers): `summit_variation/reader_rules.py`. A priced row is any line in the block holding an amount (digits, a point, two digits); its name is read only in pdfplumber's `<name> <quantity> <unit> <price> <total>` or pypdf's `<quantity> <price> <total><unit><name>`, and must be exactly `STRUCTURAL DRAWINGS` or `SITE REPORT`, else it is another item (an odd layout never hides one). Any line after the block's end in either reader's item-row layout is another item too, so a totals word in a description line never hides one (defense in depth; Joey: an extra item "will never happen"). The re-certification line is a description line under the `STRUCTURAL DRAWINGS` row starting `RE-CERTIFICATION` then a space or the line's end. Case a takes the two items in either order. Neither reader finding case a or b is `NOT_RECERTIFICATION`; one reader finding a case the other doesn't, or a different one, is `READERS_DISAGREE` (as Summit's `NOT_COMPACTION`). Both readers agree on Joey's 4 samples: 3 case b, 1 case a.

### Decision checks and skip reasons

In this order. Any failure leaves **both** Notes untouched and prints one NOTE line for Note A, `"outcome": "untouched", "reason": "<skip reason>"`; business skips never alert.

| Check | Rule | Skip reason |
|---|---|---|
| Already linked | both Note windows show Link to Project | `NOTE_ALREADY_LINKED` |
| Request body | Note B's body (the Variations' Note) empty, whitespace only or unreadable (Joey, 2 Dec 2026) | `NO_REQUEST_BODY` (new) |
| Attachment | Note A: exactly one `.pdf` | `NO_PDF`, `MULTIPLE_PDFS` |
| PDF readable | both readers give text | `PDF_UNREADABLE` |
| Case | case a or case b above, on both readers | `NOT_RECERTIFICATION` (new) when neither reader finds one; one reader only: `READERS_DISAGREE` |
| Readers agree | company line, PO and case equal on both | `READERS_DISAGREE` |
| PO number | PDF PO = Note A title's PO; its part before `/` = Note B's client ref | `PO_MISMATCH` |
| Company | Summit's company table: PDF company and title company known, project Company the same row (Agent 2's widenings of 4 Dec 2026 don't apply: safe side, Joey to confirm) | `COMPANY_UNKNOWN`, `COMPANY_MISMATCH` |
| Project | Summit's project rule (Client Ref No., Summit company, Client Internal No.); a Cancelled search row still counts (Agent 2 drops it since 4 Dec 2026; safe side, Joey to confirm) | `PROJECT_NOT_FOUND`, `PROJECT_AMBIGUOUS`; Client Internal No. differs: `UNEXPECTED_SCREEN` |
| Target tasks | each task the case needs (`Residential Analysis`; case a also `Site Classification & Footing Details`) is exactly one top-level task of that exact name, not Cancelled | `TASK_NOT_FOUND` (new) |
| Variation button | each target task's header shows a **Variation** button (Joey: a missing one "will not happen") | `NO_VARIATION_BUTTON` (new) |
| Stage owner | case a: the Site Classification task's Owner is `Punit Kerai` or `Lalji Valani` (Joey: "it will only be those 2 people. 100%"); its Variation's stage goes to that Owner | `OWNER_UNKNOWN` (new) |

No duplicate check against MySys (Joey, asked for an extra guard on the same PO and the same Note text: "book the latest note, skip first one"): no PO-number duplicate check, because one PO can carry several Variation requests (Joey: "the po number can be the same even it's different variation request"). What stops a job being booked twice: both Notes leave the list once done (Note A Solved, Note B on Benson Hui); a run that stops after a Submit leaves both Notes with Agent 3, and the stale-Note stop holds every later Agent 3 run until a person moves them.

As built (task 10.7; decisions, 1 Dec 2026, Agent 3 decision engine): `summit_variation/decision.py`, pure, cheap first: both Notes' link; Note A's one `.pdf` (Summit's attachment rule: a second attachment of any kind is `MULTIPLE_PDFS`); 10.4's `check_pdf`; Note A's title PO (Summit's title parts) and Note B's client ref (the job's list read, 10.5, which Note B's title must hold too: it starts `AMENDED REPORT` with exactly one run of exactly 6 digits, else `PO_MISMATCH`; that title is the same list read, Note B's Subject/Note cell, not read again from its window, so this proves the decision got the paired Note B, not that the window agrees with the list: PR 252 review, Nit 1) against the PDF's PO, the client ref equal to the PO's whole first group; the title's and the PDF's company in Summit's table (`config/clients/summit.toml`, never copied); then the one project lookup: Summit's project match and Client Internal No., then the three companies on one row (`COMPANY_MISMATCH` comes after the project match, which gives the project's company, as Summit's), then every target task, then every target's Variation button, then case a's stage owner. The target tasks are read from the lookup's Agent 3 Tasks read (`MySysLookup.variation_tasks`, 10.6's `tasks_with_variations`, which the peek fills, 10.9; empty for B1 and Summit). Task names and owners match exactly, case-sensitive, as the guard and the stage-owner option do. A Cancelled task of a target name is ignored and the one live task of that name is used (Joey, 1 Dec 2026: "用正常的那個", use the normal one; decisions, 1 Dec 2026, Agent 3: a Cancelled target task is ignored); two live tasks of the name, or any task of the name whose status wasn't read, is `TASK_NOT_FOUND`. Its PROCEED, `VariationProceed` (`summit_variation/models.py`, built only by `decision.py`), carries Note A's and Note B's IDs, the case, the pln, the client ref, the full PO, Note B's body (each Variation's Note), Note A's PDF and the target tasks in write order, each the task exactly as peeked (number, name, status, Task Creator, Owner, Variation button, Variation sub-rows) with its stage owner (Site Classification & Footing Details: its Owner; Residential Analysis: `residential_stage_owner`); every value is checked again there. It is not the shared `Proceed`, so it can never reach the W1-W5 booker. Wired into the run by 10.9 (The peek); `NO_REQUEST_BODY` comes right after the link check (decisions, 2 Dec 2026, Agent 3 peek).

### The take and the writes

On PROCEED in `run`:
- **Take** (Joey: "if it's better managed to assign to agent itself at first, then assign to itself"): the kill switch re-read; Note B, then Note A: found again, "Assignee:" still `---`, Send Email unticked and read back, Assign to Agent 3, read back (Summit's take). Link to Project still shown on both. Note B or Note A gone or changed there: any Note taken goes back to `---` and the job is `NOTE_TAKEN`.
- **Before each of V1-V5** the kill switch is re-read (`Controls.before_variation`; no Note Pool assignee check).
- **V1, per target task** (case a: Site Classification & Footing Details first, then Residential Analysis): reopen the project, re-read the Tasks table: the target task whole as the peek read it (number, name, status, Task Creator, Owner, Variation button, its sub-rows), still the only task of its name not Cancelled; each sub-row the task already has (its details read) found once and its detail cell allowed by the guard, as V2 will open the new one (a sub-row text the guard can't read stops before, not after, the Submit); else `WRITE_NOT_STARTED` before any form opens. Press the task's **Variation**; on the **New Variation** form (a form without PO Number, the test site's, stops before any field is set):
  - **Task Name:** left empty (Joey: "ok").
  - **Creator:** left at its default, which must read the target task's Task Creator (Joey: "same as original task creator (default)"); `---`, empty or "Same as Task Creator" never do; else close the context, `WRITE_NOT_STARTED`, reason `CREATOR_UNKNOWN`.
  - **PO Number:** the full PO.
  - **PO Contact:** untouched (Joey: "no need"). **PO Documents:** nothing (Joey: "no need"). **No Charge:** unticked, left as is (Joey: "ok"). Task Client: untouched.
  - **Client Documents:** upload Note A's PDF (Joey's steps 6-7).
  - **Note:** Note B's body.
  - Every field read back before **Submit** (also PO Contact "Choose...", no box ticked and the PDF once in the whole form); any mismatch is `WRITE_NOT_STARTED` before the first Submit.
- **V2, read back the Variation:** after Submit, the form closed (else `PARTIAL_WRITE`), the project reopened from a fresh page as in V1 (live V.4: the window held from before the Submit did not show the new sub-row; decisions, 3 Dec 2026, Agent 3 V.4), then once two reads of the Tasks table agree, the table holds exactly one new Variation sub-row under that task (a task number not there at the peek), Lodged By Agent 3, Task Creator as read; its detail (opened from its details row's Task Creator cell) shows the PO Number, the Note (whitespace-collapsed) and the PDF in Client Documents (Summit's `-`/`_` file-name rule; the code counts it once among the detail window's links), all three as booked on two reads in a row within 15 s (the window can show before its values; decisions, 3 Dec 2026, Agent 3 V.4). Else `ACCURACY_BREACH`; but the details row not found once, or the detail window not as mapped or never readable, is `PARTIAL_WRITE` (decisions, 4 Dec 2026, SPEC tidy-ups).
- **V3, the stage owner:** open the new Variation; under Active Stage, its owner button as it reads (the guard's value; the middle one: the date button and **Complete** are never pressed); in "Assign Stage Owner for Stage", **Assign Stage to** = the option whose name before its last ` (` is exactly the owner (an option is "Name (Role)"; Site Classification: the task's Owner; Residential Analysis: `Benson Hui`), exactly one option, read back chosen; Pool (it must read `--- Select Pool ---`), Attach client file and Note left as they are (Joey: "ok"); Submit; read back the Active Stage owner. Only a new stage's default owner is replaced: the owner must read exactly "Unassigned" or "Completed Layout" (live V.4 read the pool "Completed Layout"), else `PARTIAL_WRITE` `OWNER_NOT_DEFAULT` with nothing opened, a person looks (Joey confirmed, 4 Dec 2026; decisions, 3 Dec 2026, Agent 3 V.4: V2 read-back and the stage owner). The guard spares exactly those two for `open_stage_owner` (Guard additions; decisions, 3 Dec 2026, Agent 3 guard: stage owner and sub-row arrow, and Agent 3 V.4).
- **V4, Note A:** found again, "Assignee:" still Agent 3; Send Email unticked; Link to the pln; **Solved** (B1's W4 and W5 read-backs, Solved by Agent 3).
- **V5, Note B:** found again, "Assignee:" still Agent 3; Send Email unticked; user list `Benson Hui` (exactly once in the list), pool list `--Select Pool--`; Assign; read back "Assignee:" Benson Hui and the new "User Assigned" log line. Nothing else (Joey: "just close it").
- No trace `booked` event (the hold re-check reads Compaction Test holds only).

**Stops.** Before the first Submit (kill switch, `WRITE_NOT_STARTED`, a recheck change): the error is step V1 (a KillSwitch, guard refusal or config error keeps its type) and both Notes go back to `---` by Summit's `unlink_assignee` return, in a fresh browser context. From the first Submit on, case a's second Variation included: B1's partial-write rule (`PARTIAL_WRITE` with its step; `ACCURACY_BREACH` and `GUARD_REFUSAL` keep theirs), the run stops with an ALERT, both Notes stay with Agent 3, and a person finishes the job by hand; no retry (Joey: "ok").

### The separate run

As Summit's separate run, with these values:

| What | Agent 3 |
|---|---|
| Client key | `summit_variation` (`--client summit_variation`); rules package `src/po_agent/summit_variation/`; reuses `summit/`'s readers' helpers and company table, never a copy |
| MySys login | `Agent 3 (Summit Variations)`; secrets `mysys_live_summit_variation_username` / `_password` (env `PO_AGENT_MYSYS_LIVE_SUMMIT_VARIATION_USERNAME` / `_PASSWORD`); only Joey sets them, on the Mac Mini |
| Sites | live only; `--site test --client summit_variation` is `ALERT CONFIG`, exit 2 |
| Config | `config/clients/summit_variation.toml`: `enabled` (true since its own PR, V.2), `agent_user_name`, the Note A `sender`, the Note B sender domain `@summithomes.com.au`, `source_filter`, `locked_filter`, `site_classification_owners = ["Punit Kerai", "Lalji Valani"]`, `residential_stage_owner = "Benson Hui"`, `request_note_assignee = "Benson Hui"`, `max_notes_per_run` (jobs; 1, Joey: "ok"), `max_peeks_per_run` |
| Run lock, kill switch, stale-Note stop | its own: `state/run-live-summit_variation.lock`; site and client `enabled`; Agent 3's My Notes (any Pending row is stale) |
| Mac Mini | its own launchd job at **:50**, 07:50-17:50 Monday-Friday Perth (Joey: "ok"); its own Healthchecks check (cron `50 7-17 * * 1-5`); alert issues `po-agent alert summit_variation <run_id>`; its own Playwright browsers folder. All Joey's, as Summit's (`docs/macmini-setup.md`) |
| Run output | `RUN_SUMMARY` `"client": "summit_variation"`; one NOTE line per job, for Note A, shape unchanged, `po_number` the full PO; booked: `task_id` the new Variations' numbers joined by `/` |

**The client file** (task 10.2; decisions, 1 Dec 2026, Agent 3 client profile): `config/clients/summit_variation.toml` holds the values above (`enabled = false` until V.2's PR turned it on; decisions, 3 Dec 2026, V.2: Agent 3 kill switch on), with the Note B domain as `request_sender_domain` (an `@` then a domain, so an address must end with it) and `max_peeks_per_run = 5` (jobs peeked, 10 Notes; a draft, set from V.2 and V.3 as Summit's S3). Each client file is validated by its own model, picked by its `client`; Agent 3's has no company table, no `any_assignee_before` and no `project_document_type`. Its secret pair, run lock, download folders (`po-agent-dl-summit_variation-<run_id>`, left alone by B1's and Summit's sweeps), kill switch, caps and account follow Summit's code paths. Its spike, decide-only and run start as Agent 3 (`VariationClient`, with Summit's company table read from Summit's file), never as B1 or Summit. Summit's agent accounts gain `Agent 3 (Summit Variations)` in `src/po_agent/summit/eligibility.py` (a test keeps it equal to Agent 3's file).

**Jobs and the write path** (task 10.3; decisions, 1 Dec 2026, the write path as a client choice): the client interface hands the run loop jobs and names its write path. A job is the Note its NOTE line names (Note A) and, for Agent 3, the other Note (Note B), never the same Note; the run loop keeps the client's order. B1 and Summit: one Note per job, newest first by Note ID, write path `task` (the shared W1-W5 booker), unchanged. Agent 3: write path `variation`. Decide-only and the run that books refuse a write path the client can't run (`variation` without a `TwoNoteClient`) before login, and a job of two Notes off the `variation` path right after the Note Pool read, before any Note is opened: `ALERT CONFIG` "Variation booker not built" or "two-Note job not built", exit 2 (Agent 3 runs both and books after the take). The spike counts a job of two Notes once.

### Guard additions (their own PR; Joey merges, CLAUDE.md Must never #9)

New actions, each pinned to one target once the screens are mapped (V.0): the task header's **Variation** button (never its Cancel, Unassign or Hold); the New Variation form's PO Number, Client Documents upload, Note and **Submit**; the Variation's Active Stage owner button; the Assign Stage Owner dialog's **Assign Stage to** select and **Submit**. The denylist gains `complete` (the Active Stage's Complete button). Nothing else in the guard changes: Link, Solved, Assign, `unlink_assignee` and Send Email are B1's and Summit's.

As built (task 10.1; decisions, 1 Dec 2026, Agent 3 guard): nine actions, each on one visible target inside one visible scope. `open_variation_form`: a button with name and own text exactly "Variation", in a table cell whose text, less its buttons, is exactly `(tsk_<n>) | Residential Analysis` or `(tsk_<n>) | Site Classification & Footing Details` (never another task, a `(tsk_<n> Variation)` sub-row or a named header). `set_variation_po_number`, `upload_variation_client_document`, `set_variation_note`: the only `input`, `input[type=file]` or `textarea` in the scope's one innermost block holding the exact label "PO Number", "Client Documents" (never "PO Documents"; live's opacity-0 Fine Uploader input counts as visible, no hidden-target exception) or "Note"; `submit_variation`: the button "Submit"; all four only in a scope with one visible heading exactly "New Variation". `open_variation_detail` (V2's read-only click): a table cell in the row right under a Variation sub-row's header `(tsk_<n> Variation)`, after an optional `↳ ` (live's text arrow, screen-map row 35; decisions, 3 Dec 2026) and the badge; never the Notes table's Resolve, a task's details or a header. `open_stage_owner`: its value is the owner read first; a `span` whose `data-bind` is exactly `attr: { title: task.owner_display_name }, style: { color: task.has_allocation_pool ? '#007bff' : '' }, click: $root.assignTask, clickBubble: false` (screen-map row 38) and whose text is exactly that owner, the only element so bound in the one innermost block holding the scope's one visible "Active Stage" heading; never the due date or Complete. An owner reading exactly "Unassigned" (a new stage, rows 19, 38) or "Completed Layout" (live V.4's new Variation, row 38) is spared the denylist word `unassign` or `complete`: only that whole phrase, only for this action and that value; "Unassign", "Complete" or any other denylisted word still refuses it (decisions, 3 Dec 2026, Agent 3 guard: stage owner and sub-row arrow, and Agent 3 V.4: V2 read-back and the stage owner). `select_stage_owner`: the select holding the option `--- Select User ---` (never the Pool select) in the block of the label "Assign Stage to", an exact option, never `--- Select User ---` itself (`VALUE_MISMATCH`); `submit_stage_owner`: the button "Submit"; both only in a scope with one visible heading starting "Assign Stage Owner for Stage: ". For those six actions a scope without its heading is `WRONG_SCOPE` (new); any other target, an Active Stage panel without its heading included, is `WRONG_ELEMENT`. The denylist word `complete` is a contains match like `close` (Joey: "一起擋（A）"): it also refuses the pool "Completed Layout" and any target whose own text holds it (except the Active Stage owner reading exactly that, for `open_stage_owner`, above), so a Summit Note returned to that pool stops with "Note not returned".

### Agent 3 real data

As Summit real data: committed may be the task names, the staff user names (`Benson Hui`, `Punit Kerai`, `Lalji Valani`), `Agent 3 (Summit Variations)`, the sender addresses and domain, fake PO numbers and fake client refs. Never committed: Joey's sample PDFs, Note titles, Note bodies, addresses, client names, real PO numbers, client refs or plns; they stay in `private/summit_variation/` and MySys.

### Agent 3 testing and go-live

- **Offline (Claude, CI):** fakes for both Notes, a pair, an unpaired Note, two Note As with one PO and two Note Bs with one client ref (the latest sent used), a case-a and a case-b project; tests prove nothing is written before PROCEED (guard history read-only for an untouched job), decide-only writes nothing, the take refuses a changed assignee, the return before the first Submit, the stop after it, each field and read-back of V1-V5, and B1's and Summit's runs unchanged.
- **Seam 1** (`tests/seam1/summit_variation/`): fake Note A cases, one per decision row and per case, mutations included. **Zero false PROCEED.**
- **Real-PO seam** (laptop): Joey's 4 samples (3 case b, 1 case a) with `cases.toml` (the Note B side from his screenshots, the project side copied by hand), `false PROCEED: 0`.
- **Screens to map first (V.0):** the Variation button, the New Variation form, the new Variation's sub-row and detail, the Active Stage owner button and the Assign Stage Owner dialog, Note B's row in the filtered Note Pool list (open question A3-4), Agent 3's My Notes. Mapped as Joey agreed ("ok"): Joey clicks on the test site while Claude only observes (`playwright-cli snapshot`, CLAUDE.md Must never #1), then Joey's live screenshots confirm live matches. Done 30 Nov 2026: the test site lacked Variations and the form's PO fields, so Joey also clicked through them on live while Claude read only (decisions, 30 Nov 2026, V.0 live read-only screens); `docs/screen-map.md` rows 35-39.
- **Live steps (Joey, Mac Mini, each with its dated decisions entry):** V.1 Agent 3's secrets and pre-flight; V.2 the kill-switch PR (`enabled = true`; from its merge, with the `production` tag moved to it, `run live summit_variation` books, so until V.4 Joey runs only `spike` and `decide-only`, and loads no Agent 3 job before V.5) and `spike live summit_variation` (at least one pair seen when Joey knows one is waiting); V.3 `decide-only`, Joey reads every NOTE line, one peeked Note's log unchanged; V.4 `run`, cap 1, watched, each write checked in MySys; V.5 the launchd job and Healthchecks check loaded, the first hourly run watched; the cap raised only by its own PR.

### Out of scope (phase 1)

- Any Agent 3 run on the test site.
- Notes a person has assigned; paging past page 1; a state file; the older copies of a repeated Note A (left in the pool for a person).
- Any task other than the two named; any item other than re-certification and site report.

### Open questions (Agent 3)

- **A3-1** Closed (Joey, 30 Nov 2026): no extra duplicate guard against MySys; repeated Notes use the latest sent ("book the latest note, skip first one").
- **A3-2** Closed (Joey, 30 Nov 2026, "ok"): the Assign Stage Owner dialog's Pool, Attach client file and Note are left as they are.
- **A3-3** Closed (Joey, 30 Nov 2026, "ok"): the new screens are mapped on the test site, Joey clicking and Claude only observing, then confirmed by Joey's live screenshots (V.0).
- **A3-4** Note B's Source column text in the filtered list (expected: the staff sender's bare address) and that Note B lists under Source `support@prompteng.com.au` + Unlocked; the spike shows it (V.2). Also for V.2: the domain and `AMENDED REPORT` match case-sensitively and the title cell must not join a body (a ref repeated there is two runs): each fails safe (untouched); a pair the spike misses for one of these reasons is a one-rule change in `summit_variation/eligibility.py`.
- **A3-5** Closed (Joey, 30 Nov 2026): "the second one" is the latest sent ("note sent date and time should be latest"), not the highest Note ID.

## Open Questions

1. ~~C1 and C3~~ **Answered on the test site (16 Oct 2026, `docs/decisions.md`):** no Hold-dialog related-task checkbox was pre-ticked (C1), and a Note goes back to the Agent Pool through Assign (C3). Neither blocks M3 or M4. The agent still reads every Hold-dialog checkbox before confirming.
2. **Does MySys accept a login from the Mac Mini?** It connects from the office internet address. A login by hand in Safari on the Mac Mini answers it first (`docs/macmini-setup.md` section 2), then S1. If blocked or challenged: stop, record it in `docs/decisions.md` and tell the CEO.
3. **MFA or password expiry** on the test agent account? Unattended runs need neither. **Partly answered (16 Oct 2026):** no MFA step seen at login; password expiry still to confirm with the MySys admin. **Answered (6 Nov 2026, Joey):** the password has no due date; the MySys admin may change it by hand if it is judged too weak. A changed password fails the next login (exit 2, alert issue); the fix is a new `mysys_test_password` in `poagent`'s Keychain (`docs/macmini-setup.md` section 7), then one spike at the Mac; 7.5's ops runbook must cover this.
4. ~~**CEO/IT OK** for a private GitHub repo; **CEO to confirm** decision 2.~~ **Answered (25 Oct 2026):** the repo is public so the CEO can read it (no real client data in it); decision 2 was delegated to Joey, who decided yes on the Trial conditions terms, and the CEO approved D2.
5. ~~Your Claude plan~~ **Answered:** Pro. The model-training setting must be off before real data is read. (Mac Mini runs don't use the plan and call no paid API, so there is no per-PO cost; decisions, 2 Nov 2026.)
6. **Reader model:** pin an exact Sonnet-class model ID in M2; try a Haiku-class model only after it passes seam 1.
7. ~~Playwright download hosts for the routine's allowlist~~ **No longer needed:** the Mac Mini has no network allowlist (CEO decision 3).
8. **Opening a live Note:** does viewing a Note or downloading its PDF change anything (lock it, mark it read, log an action against the agent)? **Answered on the test site (16 Oct 2026, check 3.5):** neither adds a log line or changes the assignee or status; lock state isn't visible. Stage 3B may open live Notes and download PDFs (no other button).
9. ~~Resetting the test site~~ **Answered:** Joey's own account can **cancel** a task on the test site. Reset = Joey cancels the trial POs' Compaction Test tasks and places fresh copies of the 3 Notes; the test profile's duplicate check ignores Cancelled tasks. The agent itself still never presses Cancel. Seen in M0 (16 Oct 2026, check 3.6): a cancelled task shows Status **Cancelled** with an **Undo Cancellation** button, and an **On Hold** task offers **Cancel** directly, so the reset doesn't need to release it first.
10. **Live Projects search** (Joey, 16 Oct 2026): 3–4 projects per internal number, and only one ends with `/048`. SPEC assumes the column is **Client Ref No.** (on test it holds the bare internal number). Confirm in Stage 3B with a view-only live search. **Answered (Joey's look, 10 Nov 2026):** one row per internal number, Client Ref No. the bare number, Company B1 Homes: the match rule is the same as on test.
11. **PO Documents or Documents?** The SOP says "Documents → upload"; the walkthrough used PO Documents, so SPEC uses PO Documents. Confirm with the PO admin before go-live (go-live gate 2; Joey, 3 Nov 2026: not an M4 blocker, the test site uses PO Documents). **Answered (Joey, 10 Nov 2026):** PO Documents, as on test; live files the upload as Type Client Documents (W2 reads that). **Corrected (Joey, 12 Nov 2026):** **Documents**, as the admin does: a PO Documents upload never reaches the task's Client Documents (decisions, 12 Nov 2026, upload to Documents).
12. **What makes a Note "Locked"?** The trial Notes show under the Locked filter, but lock state isn't visible on the Note. If a fresh Note ever doesn't show under Locked, the agent won't see it (safe, but it would cost coverage). **Answered for live (10 Nov 2026):** PO Allocation Pool + Locked lists the new B1 Notes (Assignee the pool, Project `---`).
