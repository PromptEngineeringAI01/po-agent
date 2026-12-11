# B1 Homes booking (Agent 1)

## Sub-features

- Pick: eligible Notes in the agent's pool (test: Agent Pool; live: PO Allocation Pool) + Locked, `[B1 Homes] Order <internal no>/048`, newest first.
- Decide: take the Note, two code readers (pdfplumber, pypdf) must agree on the PO PDF, the project is found by internal number (`/048`, company B1 Homes), its address matches the PDF's, no Compaction Test task for it yet.
- Book (W1-W5): Compaction Test task on the project with the PO PDF in Documents, On Hold, Note linked to the project and Solved; every write read back.
- Skip: return the Note to the pool by Assign (never Unassign), with its reason.
- Hold re-check: at run start, recent bookings' tasks are read again; a lost hold alerts `HOLD_LOST`.

## How to get to it (user POV)

An admin drops a B1 `/048` PO email into the pool. Within the hour (B1's run minute: CLAUDE.md -> Now; Mon-Fri 07:00-18:00 Perth) the agent's run takes it.

## Driving it offline

`uv run scripts/verify_drive.py b1`

- `book`: one clean Note -> booked (`tests/test_hold_recheck.py`).
- `decide-only`: four Notes with no PDF, run cap 2 -> two `skipped NO_PDF`, two left for the next run.
- `kill-switch-return`: the kill switch mid-Note -> that Note returned to the pool in a fresh browser context, run exits 0.

## End state (what proves it)

- Booked: `NOTE {"outcome": "booked", "po_number": "<no>/048", "pln": ..., "task_id": ...}`; `RUN_SUMMARY` `"booked": 1, "exit_code": 0`; a `booked` trace event with the same pln and task.
- Skipped: `NOTE {"outcome": "skipped", "reason": "<REASON>"}`, Note back in the pool, nothing written to the project.
- Kill switch: `INFO  kill switch on: run stopped`, no `ALERT`, Note back in the pool.

## Gotchas

- Skip reasons and reader mutations are covered in seam 1 (`uv run pytest tests/seam1 -s`, `false PROCEED: 0`), not here; a change to the readers or address rules needs that plus the real-PO seam on the laptop (CLAUDE.md Done means 2).
- The fake doesn't model MySys's screen timing or layout; booker screen changes are proven by `tests/test_booker_offline.py` (headless Chromium on local fake HTML) and then the first live run.
