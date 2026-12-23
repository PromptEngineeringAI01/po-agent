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

## Actions (screen, guard target, code, proof)

Columns and the shared steps (login, pool read, stale-Note stop, caps, guard): `README.md`. Flow: peek every Note read-only -> take only a PROCEED -> book W1-W5 as B1 -> a Note taken and stopped before Submit goes back to its original assignee. Code: `summit/client.py`, `summit/decision.py`, `core/run.py::_peek_note`, `_take_and_book`, `mysys/booker.py`. W2-W5's screen steps are `b1-booking.md`'s rows (same booker, Creator and Documents name from the Proceed).

| Action / outcome | Screen, guard target | Code | Offline test | Drive line | Live |
|---|---|---|---|---|---|
| Peek: open the Note read-only, read "Assignee:", body (one iframe), link state, PDF | Note window (02, 30); `open_note`, `download_attachment` only | `run._peek_note`, `driver.note_body`, `read_assignee` | `tests/test_summit_decide_only.py::test_the_guard_history_of_a_decide_only_run_holds_only_read_only_actions`; `tests/test_summit_note_window.py::test_the_one_iframe_s_long_body_is_read_with_its_line_breaks`, `::test_link_state_and_attachment_read_on_a_summit_note_click_nothing` | none | trace: no write action in the peek |
| Decide: COMPACTION TEST, company, Client Internal No., lenient address, no duplicate | read only | `summit/decision.py`, `summit/eligibility.py`, `summit/address.py` | `tests/seam1/summit/test_summit_decide.py`, `tests/test_summit_address.py`, `tests/test_summit_eligibility.py`; `tests/test_summit_decide_only.py::test_a_project_whose_client_internal_no_differs_is_unexpected_screen` | none | none |
| **Untouched** with a skip reason (never taken) | none | `run._peek_note` | `tests/test_summit_decide_only.py::test_each_business_skip_is_untouched_with_its_reason_and_no_alert`, `::test_the_first_run_of_the_day_peeks_any_original_assignee_and_leaves_it` | `summit decide-only`: `NOTE {"outcome": "untouched", "reason": ...}`, no `ALERT` | reason words; the Note's assignee unchanged |
| **Untouched** DECIDE_ONLY (decide-only mode) | none | `run.decide_only` | `tests/test_summit_decide_only.py::test_a_note_that_would_be_booked_is_untouched_decide_only` | `NOTE {"outcome": "untouched", "reason": "DECIDE_ONLY"}` | not run live (live runs book) |
| **Untouched** DUPLICATE_TASK (same PO twice in one run) | none | `run._take_and_book` | `tests/test_summit_booking.py::test_a_second_note_for_a_project_booked_in_the_same_run_is_a_duplicate` | `summit skip-duplicate`: first `booked`, second `untouched DUPLICATE_TASK` | as Drive |
| Take: kill switch re-read, "Assignee:" still the original, Assign to Agent 2, Link to Project still shown | Note window (03-04, 31); `untick_send_email_notification`, `select_note_user`, `assign_note` | `run._take_and_book`, `driver.take_note`, `is_unlinked` | `tests/test_summit_take_return.py::test_a_proceed_note_still_with_its_original_assignee_is_taken_by_agent_2`, `::test_the_take_refuses_a_note_whose_assignee_changed_since_the_peek`, `::test_the_kill_switch_read_before_the_take_stops_with_nothing_taken` | a changed assignee: `NOTE {"outcome": "untouched", "reason": "NOTE_TAKEN"}` | trace take actions `pass` |
| W1 with the decided Creator (exactly one option) | Create New Task, Creator select (09, 32); `set_creator` + B1's W1 targets | `booker._w1`, `booking.fill_task_form` | `tests/test_summit_booking.py::test_the_decided_creator_reaches_the_w1_form_and_every_read_back`, `::test_the_previous_task_s_creator_reaches_the_w1_form_and_every_read_back`, `::test_a_creator_not_exactly_one_option_is_write_not_started_with_nothing_selected`, `::test_a_previous_task_s_creator_not_in_the_select_is_task_form_differs`, `::test_any_other_documents_name_at_w1_is_write_not_started` | none | task's Creator as decided |
| W2-W5 (Submit, read back, On Hold, Link, Solved) | as B1 | as B1 | `b1-booking.md` W2-W5 rows; plus `tests/test_summit_booking.py::test_w2_books_on_the_tasks_own_block_when_the_documents_tab_shows_nothing`, `::test_any_other_documents_name_at_w2_is_an_accuracy_breach` | as B1 | as B1, "Solved by" Agent 2 |
| **Booked** | none | `run._book_note` | `tests/test_summit_booking.py::test_run_client_summit_books_one_note_per_run_at_cap_1`, `::test_run_client_summit_books_several_notes_in_one_run`, `tests/test_summit_take_return.py::test_a_taken_proceed_is_booked_and_never_returned` | `summit book`: `NOTE {"outcome": "booked", ...}`, `RUN_SUMMARY "client": "summit", "booked": 1`, `INFO  run cap reached: 1 notes left for the next run` | `booked` count; Note Solved, stays with Agent 2 |
| Stop before Submit -> back to the original user or pool by one Assign | Note window (03-04, 15b); `untick_send_email_notification`, `select_note_user` or `select_note_pool`, `assign_note` | `driver.return_to_assignee` | `tests/test_summit_take_return.py::test_the_return_is_one_assign_to_the_original_assignee_s_list`, `::test_a_note_taken_and_stopped_before_submit_goes_back_to_its_original_assignee`, `::test_a_user_or_pool_return_never_presses_the_unlink`; `tests/test_summit_booking.py::test_a_creator_not_in_the_select_stops_and_returns_the_note` | `summit stop-return-original`: `ALERT UNEXPECTED_SCREEN` step W1 (CREATOR_UNKNOWN), no "Note not returned" | the Note back with its original assignee |
| Stop before Submit, original `---` -> the Assignee block's Unlink (the one pinned Unlink) | Note window Assignee block (30); `unlink_assignee` | `driver._return_by_unlink` | `tests/test_summit_take_return.py::test_a_dashes_original_is_returned_by_the_assignee_unlink`, `::test_a_dashes_original_is_not_unlinked_when_the_note_is_not_the_agent_s`; `tests/test_summit_booking.py::test_a_dashes_original_stopped_at_w1_goes_back_by_the_assignee_unlink`; `tests/test_guard.py::test_unlink_assignee_clicks_the_assignee_block_s_user_unlink`, `::test_unlink_assignee_on_a_pool_s_unlink_is_refused` | `summit stop-return-dashes`: `ALERT` at W1, Note back to `---` | trace `unlink_assignee` `pass` (`docs/ops-runbook.md`) |
| Return fails (name in both lists or neither, Unlink read-back fails) -> stays with Agent 2 | none | `driver.return_to_assignee`, `run._return_after_stop` | `tests/test_summit_take_return.py::test_a_name_in_both_lists_or_neither_is_not_returned_and_nothing_is_pressed`, `::test_an_unlink_whose_read_back_fails_is_not_returned`, `::test_a_note_not_returned_stays_with_agent_2`; `tests/test_summit_booking.py::test_a_dashes_original_whose_unlink_fails_stays_with_agent_2_naming_the_reason` | `ALERT` detail "Note not returned" with its reason, exit 1 | stale-Note stop holds later runs |
| Peek and run caps | none | `run._note_loop` | `tests/test_summit_decide_only.py::test_the_peek_cap_stops_opening_notes`, `::test_the_run_cap_counts_bookings_only` | `INFO  run cap reached: ...` | counts |
| **Partial** after Submit | as B1 | as B1 | `b1-booking.md` Partial row (shared booker and run loop) | as B1 | as B1 |
| Hold re-check of Summit's own bookings | `README.md` shared row | `run._hold_recheck` | `tests/test_hold_recheck.py::test_each_client_lists_only_its_own_bookings_and_b1_the_old_ones`, `::test_a_b1_run_does_not_recheck_summit_s_bookings` (listing only: **GAP**, no Summit run-level re-check test) | `INFO  hold re-check: ...` | the count line in Summit's run |
