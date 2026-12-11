# Feature Map

The flows a PO Agent run has, from the user's view (Joey, the admins, the staff a Note goes to): what they see in MySys afterwards, and which offline scenario (`uv run scripts/verify_drive.py <agent>`) drives it. Rules in full: `SPEC.md`; screens: `docs/screen-map.md`; what's decided: `docs/decisions.md`.

| Flow | File | Agent | Scenarios |
|---|---|---|---|
| B1 Homes `/048` compaction PO booked, or skipped back to the pool | `b1-booking.md` | B1 (Agent 1) | `b1`: book, decide-only, kill-switch-return |
| Summit Home compaction PO booked; skipped Note untouched or returned to its original assignee | `summit-booking.md` | Summit (Agent 2) | `summit`: book, decide-only, skip-duplicate, stop-return-original, stop-return-dashes |
| Summit variation job (PO Note + AMENDED report Note), cases a, b, c | `agent3-variation.md` | Agent 3 | `agent3`: decide-only, book-case-a, book-case-b, book-case-c, stop-return-both |

Every flow shares these:

- **Every check before any write.** A Note is booked only when every check in scope passed; anything uncertain skips (Must never #7).
- **The run's output** is the contract lines only (`INFO`, `NOTE`, `ALERT`, `POOL`, `RUN_SUMMARY`); no PDF text, address or Note body ever prints.
- **Exit codes:** 0 finished (bookings and skips are normal), 1 stopped, 2 config/secrets/login, 3 accuracy breach.
- **Kill switch and caps:** `enabled = false` stops before any write that hasn't started; the run cap leaves the rest for the next run (`INFO  run cap reached: ...`).

Each file has: Sub-features, How to get to it (user POV), Driving it offline, End state (what proves it), Gotchas.
