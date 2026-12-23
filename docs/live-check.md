# Live check - is each agent working?

**Version:** 1.0 · 15 Dec 2026 (cadence: decisions, 15 Dec 2026, live check) · **Owner:** Joey Wu · **For:** Joey (and the backup admin) · **Sources:** `docs/ops-runbook.md` (sections 2, 2a, 4), `docs/macmini-setup.md` section 8, `.claude/skills/verify-po-agent/after-production-tag.md`, `SPEC.md` -> Production

One fixed procedure to confirm the three live agents work. Same steps every time, on the Mac Mini as `poagent`, in Terminal (zsh). It only reads: `runs.log`, the trace, the job plists and, in MySys, your own read-only look at a booking. It never starts a run.

There are three agents: **B1 Homes** (Agent 1), **Summit Home** (Agent 2) and **Agent 3, Summit variations**. A new agent gets its own section here.

**What comes back to Claude** (only when you want help): the status command's output, `RUN_SUMMARY` counts and exit codes, outcome and reason words, `ALERT` kinds and steps, and "matches" or "doesn't match". Never a Note ID, PO number, pln, address or Note text in a chat, PR or issue (CLAUDE.md Must never #6).

## When to run it

| When | What | Cadence |
|---|---|---|
| After every `production` tag move | Step 0, then each agent's section after its **first** run after the move (the first :05, :20 and :40) | every move (Joey, 15 Dec 2026) |
| Routine | Step 0 once a day, after the last run of the day (Agent 3's 17:50: 18:00 or later; if it still says `running since`, look again at about 18:15); an agent's section only when Step 0 shows ATTENTION for it | daily, weekdays (Joey, 15 Dec 2026) |
| Routine, MySys | One booking per agent checked in MySys (each section's "In MySys") | weekly, Fridays (Joey, 15 Dec 2026) |

A run that had nothing to book proves only that the run starts and finishes. A change to how a booking is made is proven by the first run that books with it: keep checking each hour's run until one does.

## Step 0 - every time

On the Mac Mini as `poagent` (zsh). Replace `HH:MM` with the time the tag moved or the jobs were reloaded; for the daily check leave `--since HH:MM` out.

```zsh
cd ~/po-agent && uv run --no-sync scripts/macmini_status.py --since HH:MM; echo "exit $?"
```

```zsh
grep 'wrapper: running production' ~/Library/Logs/po-agent/runs.log | tail -1; git -C ~/po-agent rev-parse --short=12 'production^{commit}'
```

```zsh
tail -80 ~/Library/Logs/po-agent/runs.log
```

**Healthy:**

1. The status command's last line is `overall: OK` (exit 0), each client's `status: OK`, and `missed: none`. ATTENTION for one of the expected reasons in the agents' sections below is also fine; anything else: go to "If something is wrong".
2. The two short commit ids are the same (the last run used the tagged commit). After a tag move, they are the commit Joey moved the tag to.
3. Each run in the `tail` ends with a `RUN_SUMMARY` line holding `"exit_code": 0`.

**Telling the agents apart in `runs.log`:** every run starts with a header line and ends with `RUN_SUMMARY`. The header's last word names the agent; the summary's `"client"` says it again.

| Agent | Header line | `RUN_SUMMARY` | Status command row |
|---|---|---|---|
| B1 Homes (Agent 1) | `=== <time> macmini-run.sh run live ===` (no client word) | `"client": "b1"` | `b1` |
| Summit Home (Agent 2) | `=== <time> macmini-run.sh run live summit ===` | `"client": "summit"` | `summit` |
| Agent 3, Summit variations | `=== <time> macmini-run.sh run live summit_variation ===` | `"client": "summit_variation"` | `summit_variation` |

A header with `spike` instead of `run` is a read-only run by hand; `?` in it is a wrapper that failed before it knew the client (ops runbook, Wrapper setup failed).

**One agent's last run only** (its `RUN_SUMMARY`, with its `run_id`):

```zsh
grep 'RUN_SUMMARY.*"client": "b1"' ~/Library/Logs/po-agent/runs.log | tail -1
```

Use `"summit"` or `"summit_variation"` for the others.

**Each job's real schedule** (launchd runs the plist copies in `~/Library/LaunchAgents`, not the repo's):

```zsh
for j in po-agent po-agent.summit po-agent.summit_variation; do echo $j; launchctl print gui/$(id -u)/au.com.prompteng.$j | grep -m1 'state = '; plutil -p ~/Library/LaunchAgents/au.com.prompteng.$j.plist | grep -m1 Minute; done
```

Today: `"Minute" => 40` (B1), `20` (Summit), `5` (Agent 3), weekdays 07:xx to 17:xx Perth; the command prints only each copy's first minute, so Agent 3's extra 17:50 start doesn't show (`docs/macmini-setup.md` section 8, Agent 3's 17:50 run, has the line that shows it). Before Joey's reload of 10 Dec 2026 they were 7, 30 and 50; if the copies still say those, the reload hasn't happened (`docs/macmini-setup.md` section 8, Changing the run minutes), and the runs come at the old minutes. The status command's `slots today:` and `missed:` read the same copies.

**The trace of one run** (the agent's steps, ids only): take the `run_id` from that run's `RUN_SUMMARY`, then

```zsh
grep <run_id> ~/Library/Logs/po-agent/trace/$(date +%F).jsonl
```

(`$(date +%F)` is today; for another day use its `YYYY-MM-DD`, Perth date.) Each line is one step: `note_id`, `step`, `name` (a check or a button the guard allowed) and `outcome`. Healthy: every outcome `pass`, or a skip reason on a Note that was skipped; a `fail` or an error type (a class name such as `TimeoutError`) marks where a run stopped, and its `ALERT` line in `runs.log` says what to do.

## B1 Homes (Agent 1)

- **Runs:** :40, 07:40 to 17:40 Perth, weekdays (:07 before Joey's reload). Job `au.com.prompteng.po-agent`. Every eligible Note its 12 minutes allow: the newest 10 first, then the older ones from a place that moves on each hour (`INFO  run cap reached: <n> notes left for the next run` is healthy; those come first within the next hours).
- **Nothing to book (healthy), among its lines:** `INFO  logged in`, `INFO  hold re-check: <n> checked, 0 not on hold`, `INFO  note pool filters set`, `INFO  note pool read: <rows> rows, 0 eligible`, then `RUN_SUMMARY {... "client": "b1", ... "booked": 0, ... "exit_code": 0}`.
- **Booked (healthy):** one `NOTE {"note_id": ..., "outcome": "booked", "po_number": "<no>/048", "pln": ..., "task_id": ...}` per booking, `RUN_SUMMARY` `"booked": <n>, "partial": 0, "exit_code": 0`, and in the trace one `"name": "booked"` event with the same pln and task.
- **Skipped (healthy):** `NOTE {... "outcome": "skipped", "reason": "<REASON>"}`; the Note went back to the PO Allocation Pool and nothing was written to a project. **Expected:** `PROJECT_NOT_FOUND` until the office creates the project (searched before the take, so that Note is never assigned and has no new log line); the Note is tried again every run, so it can show in the status command as `repeated: PROJECT_NOT_FOUND` and `ATTENTION - needs a person: PROJECT_NOT_FOUND`. That is fine while the project doesn't exist yet; if it does, book it by hand (ops runbook 3.6). Other reasons (`NOT_B1`, `DUPLICATE_TASK`, `ADDRESS_MISMATCH`, ...) are business skips the admins book by hand as before.
- **In MySys (your own account, read only):** find the Note and project (ops runbook 3.3). The project's Tasks tab has one new Compaction Test task, Lodged By "Agent 1 (B1 Homes)", Status starting "On-hold"; its details: PO Number `<internal no>/048`, Task Creator Perth Scheduling, the Note's PDF under Client Documents. The Note is Linked to that project and Solved, still assigned to Agent 1.
- **ALERTs:** expected, none. `HOLD_LOST` (exit 0) only if a person un-held a task or MySys released it silently; the detail says whether the agent held it again (ops runbook, `HOLD_LOST`). Any other kind (`UNEXPECTED_SCREEN`, `MORE_PAGES`, `PARTIAL_WRITE`, `ACCURACY_BREACH`, `GUARD_REFUSAL`, `LOGIN_FAILED`, `CONFIG`, `RUN_LOCK_STUCK`) is trouble: its entry in ops runbook section 4.

## Summit Home (Agent 2)

- **Runs:** :20, 07:20 to 17:20 Perth, weekdays (:30 before Joey's reload). Job `au.com.prompteng.po-agent.summit`. Up to 15 bookings per run.
- **Nothing to book (healthy), among its lines:** as B1, with `"client": "summit"`: `INFO  logged in`, `INFO  hold re-check: ...`, `INFO  note pool filters set`, `INFO  note pool read: <rows> rows, <eligible> eligible`, `RUN_SUMMARY ... "booked": 0, ... "exit_code": 0`.
- **Booked (healthy):** `NOTE {... "outcome": "booked", "po_number": "<full PO>", "pln": ..., "task_id": ...}`, `RUN_SUMMARY` `"client": "summit"`, `"partial": 0, "exit_code": 0`, and a `"name": "booked"` trace event.
- **Untouched (healthy):** `NOTE {... "outcome": "untouched", "reason": "<REASON>"}`: Agent 2 read the Note and left it where it was (`NOTE_TAKEN`, `COMPANY_UNKNOWN`, `DUPLICATE_TASK`, `ADDRESS_MISMATCH`, ...); the admins book it as before. The same Note read every hour can show as `ATTENTION - needs a person: <REASON>`: fine once the admins have it in hand.
- **In MySys (your own account, read only):** 3.3 with Summit's names. A new Compaction Test task Lodged By "Agent 2 (Summit Homes)", On Hold, PO Number the full PO from the Note's title, Task Creator from the creator table (`config/clients/summit.toml`; Summit Projects, Summit Renovations and Summit Homes Display: the Task Creator of the project's previous task, `docs/ops-runbook.md` 3.5a), the PDF under Client Documents. The Note Linked and Solved, still with Agent 2.
- **ALERTs:** expected, none. `UNEXPECTED_SCREEN` with `reason=CREATOR_UNKNOWN` means the creator table or the project's Creator list changed or, for Summit Projects, Summit Renovations and Summit Homes Display with the run going on, the previous task's creator isn't in the list (someone who left, for example; ops runbook section 4): tell Joey. Any other kind: ops runbook section 4 (entries marked **Summit**).

## Agent 3, Summit variations

- **Runs:** :05, 07:05 to 17:05 Perth, weekdays, the first run of each hour (:50 before Joey's reload), and once more at 17:50 (decisions, 15 Dec 2026, Agent 3 at 17:50). Job `au.com.prompteng.po-agent.summit_variation`. Every eligible job per run; no new job after 12 minutes (the rest wait for the next run).
- **Nothing to book (healthy), among its lines:** `INFO  logged in`, `INFO  note pool filters set`, `INFO  note pool read: <rows> rows, 0 eligible`, `POOL {"note_ids": [...]}` (the ids of the rows it read; ids only), `RUN_SUMMARY {... "client": "summit_variation", ... "booked": 0, ... "exit_code": 0}`. No hold re-check line: Agent 3 doesn't have one.
- **Booked (healthy):** one `NOTE` per job, on its Note A's id, `"outcome": "booked"`, `task_id` the new Variation (two joined by `/` for a re-certification with a site report); `RUN_SUMMARY` `"booked": <jobs booked>, "partial": 0, "exit_code": 0`. No `"name": "booked"` trace event (Agent 3 has no hold re-check); in the trace its Variation steps carry an empty `step` (`null`), so read the `name`s and outcomes.
- **Untouched (healthy):** `NOTE {... "outcome": "untouched", "reason": "<REASON>"}` on Note A's id (`NOTE_TAKEN`, `NOT_RECERTIFICATION`, `TASK_NOT_FOUND`, `NO_REQUEST_BODY`, `OWNER_UNKNOWN`, ...): neither Note was taken; the admins book the Variation as before, after taking any older copy of that PO Note or request Note out of the pool. `INFO  older copies ignored from now on: <n>` before a booking is healthy: Summit sent a Note more than once and only the latest is booked; after it, one `INFO  older copy linked and solved: {"note_ids": [...]}` per older copy: check in MySys that each is Linked to the same project and Solved. None, or a `NOTE` with `OTHER_REQUEST` or `OTHER_PDF`: a person has one, an older one says something else, or there are more request Notes than PO Notes (ops runbook). `INFO  older copies ignored, in the pool: {"note_ids": [...]}` lists, every run, the ones still there. `JOB_SENT_TWICE`: the trace could not be written, so the job waits; `TWO_JOBS_LISTED`: two different jobs under one client ref, a person sorts them (ops runbook, "Summit lines that are not alerts").
- **In MySys (your own account, read only):** 3.3 with Agent 3's names. Under the project's **Residential Analysis** task (a site report: **Site Classification & Footing Details** first; a site report alone: only there) one `(tsk_<n> Variation)` sub-row Lodged By "Agent 3 (Summit Variations)"; its PO Number the full PO from Note A's title, Notes = Note B's body, Note A's PDF in its Client Documents. Its Active Stage owner: **Lalji Valani** when the original task's Stage Table row "Certify Analysis" has Completed By Lalji Valani, otherwise **Punit Kerai** (the MySys admin sets it; Agent 3 sets it only for Summit Homes Display). Note A Linked and Solved, still with Agent 3. Note B assigned to **Benson Hui** and Linked to the project (a site report alone: Note B Linked and Solved, still with Agent 3).
- **ALERTs:** `OWNER_MISMATCH` (step V3, exit 0, the job still finishes) is **expected** for the 8 Summit companies other than Summit Homes Display (since PR 329, 14 Dec 2026) whenever the admin's automatic owner wasn't there yet when Agent 3 read it. It makes the status command show `ATTENTION - alerts today`. Check that Variation's owner in MySys: right now = nothing to do; wrong = set it by hand (ops runbook, `OWNER_MISMATCH`). On **every** job, tell Joey. For Summit Homes Display it means the Stage Table wasn't read: set the owner by hand. `PARTIAL_WRITE` with `OWNER_NOT_DEFAULT` (Display only) and any other kind: ops runbook section 4 (entries marked **Agent 3**).

## If something is wrong

1. Find each `ALERT` kind or `wrapper:` line in `docs/ops-runbook.md` section 4 and do what its entry says (find the Note: section 2 and 3.3; give Notes back or finish a booking by hand: 3.4-3.5b).
2. Joey fixes the job (code, config, the Mac Mini) and decides when it restarts (`docs/ops-runbook.md` 3.2); no CEO approval is needed (decisions, 3 Dec 2026). The backup admin stops the agent (3.1, 3.1a, 3.1b) when an entry says so and leaves the cause to Joey.
3. Leave the alert issue open with a comment of what you did: run_id and steps only, never a live Note ID, pln, PO number or address.
