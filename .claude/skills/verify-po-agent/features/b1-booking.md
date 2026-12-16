# B1 Homes booking (Agent 1)

## Sub-features

- Pick: eligible Notes in the agent's pool (test: Agent Pool; live: PO Allocation Pool) + Locked, `[B1 Homes] Order <internal no>/048`, the newest 10 first, then the older ones from a place that moves on each hour.
- Project check: search the project by the internal number first; none -> `skipped PROJECT_NOT_FOUND`, the Note never opened or taken (`driver.find_project`; `tests/seam2/test_run_loop_offline.py::test_a_note_whose_project_is_missing_is_never_opened_or_taken`).
- Decide: take the Note, two code readers (pdfplumber, pypdf) must agree on the PO PDF, the project is found by internal number (`/048`, company B1 Homes), its address matches the PDF's, no Compaction Test task for it yet.
- Book (W1-W5): Compaction Test task on the project with the PO PDF in Documents, On Hold, Note linked to the project and Solved; every write read back.
- Skip: return the Note to the pool by Assign (never Unassign), with its reason.
- Hold re-check: at run start, the tasks recently put On Hold are read again (a Note that stopped at W4 or W5 too); a lost hold alerts `HOLD_LOST`, and one MySys released silently (New Project, nothing after the agent's own hold in the project's Log) is held again once.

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

## Actions (screen, guard target, code, proof)

Columns and the shared steps (login, pool read, stale-Note stop, caps, guard): `README.md`. Flow: project check (none -> skipped, not taken) -> take the Note -> decide (readers, project, address, duplicate) -> book W1-W5, or return to the pool. Code: `b1/client.py`, `b1/decision.py`, `core/run.py::_one_note`, `mysys/booker.py`.

| Action / outcome | Screen, guard target | Code | Offline test | Drive line | Live |
|---|---|---|---|---|---|
| Take the Note (Send Email unticked, Assign to Agent 1, read back) | Note window (rows 03-04); `untick_send_email_notification`, `select_note_user`, `assign_note` | `driver.take_note` | `tests/test_driver_note_window.py::test_take_note_unticks_email_assigns_once_and_reads_back`, `::test_take_note_with_no_new_log_line_stops`; `tests/seam2/test_run_loop_offline.py::test_a_note_a_person_holds_is_never_taken` | none (trace) | trace `select_note_user`, `assign_note` `pass` |
| Decide: both readers agree, B1 `/048`, project found, address matches, no Compaction Test yet | read only (rows 02, 05-07, 19) | `b1/decision.py`, `b1/readers.py`, `b1/address.py` | seam 1: `tests/seam1/test_seam1_decide.py`, `tests/seam1/test_seam1_readers.py`, `tests/seam1/test_address_normaliser.py`; `tests/properties/test_prop_decision.py` | none | none |
| W1: reopen the project, open Create New Task, fill (Creator, Compaction Test, PO Number, PDF, Note), read back, no Submit | Projects (06-07), Create New Task (08-09); `search_project`, `submit_project_search`, `open_project`, `open_create_new_task`, `set_creator`, `tick_compaction_test`, `set_po_number`, `upload_document`, `set_task_note` | `booker._w1`, `booking.open_task_form`, `fill_task_form` | `tests/test_booker_offline.py::test_w1_checks_the_note_reopens_the_project_and_fills_the_form_without_submitting`, `::test_each_read_back_mismatch_is_write_not_started_and_never_submits`, `::test_a_reopened_project_not_as_decided_is_write_not_started` | none (trace step `W1`) | trace `W1` all `pass` |
| W2: Submit once, find the new task, read back its row, detail and PDF in Documents | After Submit (10), task detail (19); `submit_task`, `open_new_task_detail`, `back_to_project`, `open_project_documents`, `open_project_tasks` | `booker._w2`, `booking.submit_task`, `check_new_task_row`, `check_task_detail`, `check_project_document` | `tests/test_booker_offline.py::test_w2_submits_once_finds_the_new_task_and_reads_it_back`, `::test_w2_reads_back_the_profiles_document_type`, `::test_w2_books_on_the_tasks_own_block_when_the_documents_tab_shows_nothing`, `::test_a_w2_fallback_pass_prints_one_info_line` | the fallback only: `INFO  W2: document read on the task's own block (Documents tab empty)` | task under the project with the PDF (Joey in MySys) |
| W3: On Hold with its note, read back | Hold Task dialog (11-12); `open_hold`, `set_hold_note`, `confirm_hold` (no Hold checkbox ever) | `booker._w3`, `booking.open_hold`, `fill_hold`, `confirm_hold`, `check_on_hold` | `tests/test_booker_offline.py::test_w3_holds_the_new_task_once_and_reads_it_back`, `::test_a_hold_dialog_not_as_mapped_closes_the_context_and_is_never_confirmed`; `tests/test_guard.py::test_any_checkbox_in_a_hold_window_is_refused` | none | task On Hold; next run's hold re-check counts it |
| W4: Note found again (still Agent 1), Link to Project by the pln cell, read back | Link to Project (13, 20); `link_to_project`, `link_search_project`, `submit_link_search`, `link_select_project` | `booker._w4`, `driver.find_note_again`, `booking.link_project` | `tests/test_booker_offline.py::test_w4_w5_link_the_pln_cell_mark_solved_and_read_back`, `::test_a_project_button_with_another_pln_is_an_accuracy_breach`; `tests/test_assignee_offline.py::test_someone_else_at_w4_is_a_partial_write`; `tests/test_guard.py::test_link_select_is_allowed_on_the_pln_cell` | none (trace `email_notification_unticked`) | Note Linked to the project |
| W5: Solved, read back the log line, gone from Pending | Solved (14); `mark_solved` | `booker._w5`, `booking.mark_solved`, `check_solved_log`, `driver.gone_from_pending` | `tests/test_booker_offline.py::test_w4_w5_link_the_pln_cell_mark_solved_and_read_back`, `::test_after_solved_a_read_back_not_as_mapped_is_a_partial_write` | none | Note Solved by Agent 1 |
| **Booked** | none | `run._book_note`, `trace.booked` | `tests/test_hold_recheck.py::test_a_booking_writes_a_booked_event_with_its_pln_task_and_internal_no`; `tests/seam2/test_run_loop_offline.py::test_run_books_a_proceed_w1_to_w5_and_returns_a_skip` | `b1 book`: `NOTE {"outcome": "booked", "po_number": ".../048", "pln", "task_id"}`, `RUN_SUMMARY "booked": 1, "exit_code": 0` | `booked` count and exit 0; the Note in MySys as the rows above |
| **Skipped** (any skip reason) -> Note returned to the pool | Note window (15, 15b); `untick_send_email_notification`, `select_note_pool`, `assign_note` (never Unassign) | `driver.return_note`, `run._one_note` | `tests/test_driver_note_window.py::test_return_note_is_one_assign_from_a_fresh_window_and_reads_back`, `::test_return_note_reads_back_the_pool_line_with_a_blank_target`; `tests/seam2/test_run_loop_offline.py::test_run_books_a_proceed_w1_to_w5_and_returns_a_skip`; reasons: `tests/seam1/test_seam1_decide.py` (`false PROCEED: 0`) | `b1 decide-only`: `NOTE {"outcome": "skipped", "reason": "NO_PDF"}` | reason words only; Note back in the pool |
| **Untouched** NOTE_TAKEN (a person holds it, or takes it at W1) | none | `run._one_note` | `tests/seam2/test_run_loop_offline.py::test_a_note_taken_at_the_w1_check_is_untouched_and_the_next_runs_in_a_new_context`, `::test_a_note_a_person_takes_mid_run_is_not_returned` | `NOTE {"outcome": "untouched", "reason": "NOTE_TAKEN"}` | rare; no alert |
| Stop before Submit (kill switch, WRITE_NOT_STARTED, unexpected screen) -> returned in a fresh context | as Skipped | `run._return_after_stop` | `tests/test_run_controls_offline.py::test_a_kill_switch_mid_note_returns_it_in_a_fresh_context_and_exits_0`; `tests/seam2/test_run_loop_offline.py::test_write_not_started_returns_the_note_in_a_fresh_context_and_stops`, `::test_an_unexpected_screen_returns_the_note_in_a_fresh_context_then_stops`, `::test_custody_matrix_before_the_submit_click_the_note_is_returned` | `b1 kill-switch-return`: `INFO  kill switch on: run stopped`, exit 0; otherwise `ALERT UNEXPECTED_SCREEN` with its step, exit 1 | Note back in the pool |
| Return fails -> Note stays with Agent 1 | none | `run._return_after_stop` | `tests/seam2/test_run_loop_offline.py::test_a_failed_return_leaves_the_note_with_the_agent_and_the_alert_says_so`, `::test_ctrl_c_after_the_take_names_the_note_as_not_returned` | `ALERT` detail "Note not returned", exit 1 | the stale-Note stop holds later runs |
| **Partial** (any stop from W2's Submit on) -> never returned, run stops | none | `booker._stop_after_submit`, `run._note_loop` | `tests/seam2/test_run_loop_offline.py::test_from_the_submit_click_on_the_note_is_never_returned_and_the_run_stops`, `::test_custody_matrix_from_the_submit_click_on_the_note_is_never_returned`; `tests/test_booker_offline.py::test_after_submit_a_screen_not_as_mapped_is_a_partial_write`, `::test_after_submit_a_wrong_value_is_an_accuracy_breach`, `::test_the_kill_switch_at_w4_or_w5_is_a_partial_write` | `NOTE {"outcome": "partial"}`, `ALERT PARTIAL_WRITE` / `ACCURACY_BREACH` (exit 3) / `GUARD_REFUSAL` with step W2-W5 | a person finishes the Note by hand (`docs/ops-runbook.md`) |
