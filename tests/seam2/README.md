# Seam 2 on the test site

Not a required step since 3 Dec 2026: Joey stopped B1 seam-2 runs on the
test site (decisions, 3 Dec 2026). The tests stay here, runnable by hand.

Seam 2 drives the MySys test site (marker `testsite`). "Full seam 2 green" is
the one fixed sequence of runs below, each started from the state it needs,
with the output of every run shown (task 5.2).

Before the first run:

- Nothing else runs against the test site (one agent at a time): no other
  laptop seam-2 run, `run` or `spike`, and no manual Mac Mini test-site run.
  The Mac Mini's live job keeps running: it uses another site, account and
  secrets (decisions, 20 Nov 2026, one Send Email control).
  On the laptop a second seam-2 run from any worktree stops at collection,
  naming the run that holds the lock (`tests/testsite_lock.py`).
- The test site is reset (`docs/workflow.md` 6.1, Joey, by hand, with his own
  account): no non-cancelled Compaction Test task on the 3 trial plns, exactly
  one Pending, unlinked Note per trial PO in the Agent Pool, nothing assigned
  to the agent account. How to place a fresh trial Note: `docs/workflow.md`
  6.1, "Placing a fresh trial Note".

After every reset, run `uv run po-agent run --site test --decide-only` first
and read the skip reasons: a seam-2 failure report shows only the test name
and the exception type, so a leftover state (a `DUPLICATE_TASK`, say) shows
only there.

A reset follows every W-step or booking run. The read-only and take-and-return
runs leave the reset state as they found it, so they run back to back.

| # | Run | Needs first |
|---|---|---|
| 1 | `uv run pytest tests/seam2 -m testsite -k test_spike` | reset |
| 2 | `uv run pytest tests/seam2 -m testsite -k test_note_window` | - |
| 3 | `uv run pytest tests/seam2 -m testsite -k test_reads` | - |
| 4 | `uv run pytest tests/seam2 -m testsite -k test_decide_only` | - |
| 5 | `uv run pytest tests/seam2 -m testsite -k test_assignee_check` | - |
| 6 | `uv run pytest tests/seam2 -m testsite -k test_booker_w1` | - |
| 7 | `uv run pytest tests/seam2 -m testsite -k test_booker_w2` | reset |
| 8 | `uv run pytest tests/seam2 -m testsite -k test_booker_w3` | reset |
| 9 | `uv run pytest tests/seam2 -m testsite -k test_booker_w4_w5` | reset |
| 10 | `uv run pytest tests/seam2 -m testsite -k test_run_book` | reset |
| 10a | `uv run pytest tests/seam2 -m testsite -k test_hold_read` | - (read only, any state; after run 10 the 3 bookings read held) |
| 11 | `uv run pytest tests/seam2 -m testsite -k "test_run_book and fresh_copy"` | Joey places a fresh copy of the 2609034B Note and a non-`/048` Note in the Agent Pool |
| 12 | `uv run pytest tests/seam2 -m testsite -k test_safety` | reset, leaving run 11's non-`/048` Note in the Agent Pool |

Reset again after run 12.

Notes:

- `-k` matches test and module names as substrings, so each name keeps its
  `test_` prefix: plain `-k reads` would also pick up tests whose names
  contain "reads" in other files.
- Run 10a (`test_hold_read.py`, decisions 11 Nov 2026, hold re-check) re-reads every Compaction Test task on the 3 trial projects the way a run's hold re-check does: each reads held, Cancelled or not held as its Status says, and a task the project hasn't got reads not found. It only reads.
- Run 10 books the 3 trial POs and reruns; its second test skips until the
  Notes for run 11 are in place. Run 11 checks the `DUPLICATE_TASK` skip and
  that a non-`/048` Note is untouched (S5).
- Run 12 (`test_safety.py`): `guard.vet()` refuses Discard in an open trial
  Note window (D3), then one booking run with `--detailed-log` must read Send
  Email back unticked after the latest assignee check and the previous write,
  before every Note-window write (W4's check for W4 and W5, D7), and touch no
  Note but the trial ones. It fails without a non-`/048` Note in the Agent
  Pool, so that case is never passed untested.
  Its detailed log goes to pytest's temporary folder, not `logs/`.
- To check what a run selects without logging in, add `--collect-only`.
  Running a seam-2 file by path without `-m "not testsite"` logs in to MySys.
- Failure reports are cut to the test name and the exception type
  (`conftest.py`): page text never reaches the terminal.
