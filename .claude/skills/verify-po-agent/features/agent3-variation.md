# Summit variation booking (Agent 3)

## Sub-features

- Pair: a job is two Notes, Note A (the PO) and Note B (the amended report request, its title holding `AMENDED`); the run prints a `POOL` line with the Note ids it read.
- Peek both before the take; the case comes from Note A's PDF keywords:
  - **b** re-certification only: a Variation on Residential Analysis.
  - **a** re-certification + site report: Site Classification & Footing Details first, then Residential Analysis.
  - **c** site report only: one Variation on Site Classification & Footing Details.
- After each Variation, its stage owner: Residential Analysis -> Benson Hui; Site Classification -> the task's Owner, or left to a pool that owns it.
- Notes: Note A Linked and Solved. Note B assigned to Benson Hui, then Linked (a, b); for c Linked and Solved, left with Agent 3.
- Stop before the first Submit: both Notes returned. A stop after a Submit is a partial write: both kept, alert.

## How to get to it (user POV)

Summit sends a PO and an amended report request for one project. Each hour the Agent 3 run (its minute: CLAUDE.md -> Now) pairs them (cap 1 per run for now).

## Driving it offline

`uv run scripts/verify_drive.py agent3`

- `decide-only`: Note B peeked, then Note A; `untouched DECIDE_ONLY`, nothing written.
- `book-case-a`, `book-case-b`, `book-case-c`: one job each, booked as above.
- `stop-return-both`: each stop before the first Submit -> both Notes returned.

## End state (what proves it)

- `POOL {"note_ids": [...]}` after `INFO  note pool read`.
- Booked: one `NOTE` for Note A, `"outcome": "booked"`, `task_id` the Variation(s) (`tsk_a/tsk_b` for case a); `RUN_SUMMARY` `"client": "summit_variation"`, `"booked": 1, "partial": 0`.
- Stage owners and where Note B ended are the test's assertions (Benson Hui; Agent 3 for case c).

## Gotchas

- The case rules are keyword rules on Note A's PDF; their cases live in `tests/seam1/summit_variation`.
- No test-site runs for Agent 3; offline tests, then the first scheduled booking Joey checks.
