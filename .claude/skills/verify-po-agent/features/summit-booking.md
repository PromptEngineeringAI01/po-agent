# Summit Home booking (Agent 2)

## Sub-features

- Pick: Notes at Source `support@prompteng.com.au` + Unlocked, from one of the Summit companies in `config/clients/summit.toml`.
- Peek before the take: open the Note only to read it; the PDF must say COMPACTION TEST, the project's Client Internal No. must match, the address is a lenient second check (another street name or suburb skips), no Compaction Test task for that PO yet.
- Take and book: Agent 2 takes the Note only when every check passed, then books like B1 with the Creator from the creator table.
- Skip: a Note that fails a check is never taken (`untouched`, with its reason). A Note taken and stopped before Submit goes back to its original assignee: a user or pool by Assign, `---` by the Assignee block's Unlink.

## How to get to it (user POV)

A Summit PO email lands in the shared inbox's Note list, assigned to someone or to nobody (`---`). Each hour the Summit run (its minute: CLAUDE.md -> Now) looks at it.

## Driving it offline

`uv run scripts/verify_drive.py summit`

- `book`: two bookable Notes, cap 1 -> the newest booked, one left for the next run.
- `decide-only`: each business skip -> `untouched` with its reason, no alert.
- `skip-duplicate`: the same PO twice in one run -> first booked, second `untouched DUPLICATE_TASK`.
- `stop-return-original`: creator not offered at W1 -> `ALERT UNEXPECTED_SCREEN` step W1, Note back with its original user or pool.
- `stop-return-dashes`: same stop for a `---` Note -> back to `---` by the Unlink.

## End state (what proves it)

- Booked: `NOTE {"outcome": "booked", "po_number": "<full PO>", "pln": ..., "task_id": ...}`, `RUN_SUMMARY` `"client": "summit"`; the Note stays with Agent 2 (Solved).
- Untouched: `NOTE {"outcome": "untouched", "reason": "<REASON>"}`; the Note's assignee never changed.
- Returned: an `ALERT` naming the step and reason, without "Note not returned"; the Note's assignee is what it was before the take.

## Gotchas

- Summit has no test-site runs: offline tests and the real-PO seam, then Joey's live steps.
- The `---` Unlink is the guard's one pinned Unlink (Must never #2); its first live use is checked in the trace (`docs/ops-runbook.md`).
