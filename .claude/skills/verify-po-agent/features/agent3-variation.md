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

## Actions (screen, guard target, code, proof)

Columns and the shared steps (login, pool read, stale-Note stop, caps, guard): `README.md`. Flow: pair Note A (PO) with Note B (title holds `AMENDED`) -> peek both read-only -> take both -> V1-V3 per target task -> V4 Note A Linked and Solved -> V5 Note B assigned to Benson Hui then Linked (case c: Linked and Solved, left with Agent 3). Cases: b = Residential Analysis; a = Site Classification & Footing Details, then Residential Analysis; c = Site Classification only. Code: `summit_variation/client.py`, `summit_variation/decision.py`, `core/run.py::_peek_job`, `_take_job`, `_book_job`, `mysys/variation.py`.

| Action / outcome | Screen, guard target | Code | Offline test | Drive line | Live |
|---|---|---|---|---|---|
| Pool read with Note ids | Note Pool (01); `README.md` shared row | `run._read_eligible` | `tests/test_output_cli.py::test_pool_line_lists_note_ids_and_nothing_else` (output only: **GAP**, no run-level test asserts the line) | `POOL {"note_ids": [...]}` after `INFO  note pool read` | the POOL line present |
| Pair the two Notes into a job | read only | `summit_variation/client.py` | `tests/test_summit_variation_pairing.py` (e.g. `::test_a_note_a_and_its_note_b_are_one_job_in_either_title_form`, `::test_a_later_reply_held_by_a_person_leaves_the_job_untouched`); `tests/test_summit_variation_run.py::test_a_note_in_two_jobs_is_refused_before_any_note_is_opened` | none | `eligible` counts a job once |
| Peek Note B then Note A; decide case and targets | Note window, project Tasks table (02, 35); read only | `run._peek_job`, `summit_variation/decision.py`, `mysys/tasks.py` | `tests/test_summit_variation_run.py::test_decide_only_peeks_note_b_then_note_a_and_writes_nothing`, `::test_an_untouched_job_in_the_run_that_books_is_read_only`; `tests/seam1/summit_variation/test_variation_decide.py`; `tests/test_variation_tasks.py` | `agent3 decide-only`: `NOTE {"outcome": "untouched", "reason": "DECIDE_ONLY"}` | none |
| **Untouched** with a skip reason (NOT_RECERTIFICATION, TASK_NOT_FOUND, NO_VARIATION_BUTTON, OWNER_UNKNOWN, NO_REQUEST_BODY, ...) | none | `run._peek_job` | `tests/seam1/summit_variation/test_variation_decide.py`; `tests/test_summit_variation_run.py::test_note_b_with_no_body_skips_the_job_with_nothing_taken`, `::test_an_unexpected_screen_in_the_peek_stops_with_nothing_taken` | `NOTE {"outcome": "untouched", "reason": ...}` | reason words; both Notes unchanged |
| Take both Notes (Note B, then Note A) | Note window (03-04); `untick_send_email_notification`, `select_note_user`, `assign_note` | `run._take_job`, `driver.take_note` | `tests/test_summit_variation_run.py::test_the_run_books_a_case_b_job_v1_to_v5` (take order), `::test_a_note_b_changed_by_the_take_leaves_the_job_untouched`, `::test_a_note_a_taken_by_a_person_at_the_take_returns_note_b`, `::test_a_note_a_gone_from_the_list_at_the_take_returns_note_b`, `::test_the_kill_switch_read_before_the_take_takes_nothing` | a changed Note: `NOTE {"outcome": "untouched", "reason": "NOTE_TAKEN"}` | trace take actions `pass` |
| V1: reopen the project, recheck the task, open its Variation, Creator = Task Creator, fill PO Number, PDF to Client Documents, Note; read back; no Submit | Tasks table (35), New Variation (36); `open_variation_form`, `set_variation_po_number`, `upload_variation_client_document`, `set_variation_note` | `variation.variation` (step V1), `open_variation_form`, `fill_variation_form`, `check_variation_form` | `tests/test_variation_booker_offline.py::test_v1_opens_the_tasks_variation_fills_three_fields_and_reads_back_every_one`, `::test_each_read_back_mismatch_is_write_not_started_and_nothing_is_submitted`; `tests/test_guard_variation.py::test_open_variation_form_anywhere_but_a_top_level_header_is_refused`, `::test_the_new_variation_form_is_filled_uploaded_and_submitted`; `tests/test_summit_variation_run.py::test_a_recheck_change_opens_no_form` | none (trace step `V1`) | trace `V1` all `pass` |
| V2: Submit once, find the one new Variation sub-row, open its detail, read back | New Variation (36), sub-row and detail (35, 37); `submit_variation`, `open_variation_detail` | `variation.submit_variation`, `new_variation`, `open_variation_detail`, `check_variation_detail` | `tests/test_variation_booker_offline.py::test_v2_submits_once_and_finds_the_one_new_variation_sub_row`, `::test_a_new_sub_row_not_as_booked_is_an_accuracy_breach`, `::test_v2_opens_the_variations_detail_and_reads_it_back`, `::test_a_detail_value_not_as_booked_is_an_accuracy_breach` | none | the Variation under its task, PO and PDF (Joey in MySys) |
| V3: stage owner (Residential Analysis -> Benson Hui; Site Classification -> the task's Owner; only on a default owner) | Active Stage, Assign Stage Owner (38-39); `open_stage_owner`, `select_stage_owner`, `submit_stage_owner` | `variation.set_stage_owner` | `tests/test_variation_booker_offline.py::test_v3_assigns_the_stage_to_the_owners_one_option_and_reads_it_back`, `::test_v3_sets_the_owner_of_a_stage_reading_unassigned`, `::test_v3_sets_the_owner_of_a_stage_reading_live_s_completed_layout`, `::test_v3_never_opens_a_stage_owned_by_anyone_but_a_new_stage_default`, `::test_an_owner_not_read_back_after_submit_is_an_accuracy_breach`; `tests/test_guard_variation.py::test_a_complete_button_is_refused_for_any_action`, `::test_select_stage_owner_never_chooses_the_placeholder` | none | each Variation's stage owner |
| V3 kept: a pool-owned Site Classification stage is read, nothing pressed | Active Stage (38); read only | `variation.keep_stage_owner` | `tests/test_variation_booker_offline.py::test_v3_keeps_a_stage_reading_its_task_s_pool_and_presses_nothing`, `::test_v3_kept_stops_when_the_stage_is_not_the_pool_and_opens_nothing`; `tests/test_summit_variation_run.py::test_case_a_leaves_a_pool_owned_site_classification_s_stage_to_the_pool`, `::test_case_c_leaves_a_pool_owned_site_classification_s_stage_to_the_pool` | none | stage left to the pool |
| V4: Note A found again (still Agent 3), Linked, Solved | Link to Project, Solved (13-14, 20); `b1-booking.md` W4-W5 targets | `variation._solve_note`, `booking.link_project`, `mark_solved` | screen: B1's W4/W5 tests in `tests/test_booker_offline.py`; run: `tests/test_summit_variation_run.py::test_the_run_books_a_case_b_job_v1_to_v5`, `::test_a_note_a_person_takes_after_the_variations_is_left_partial` | none | Note A Linked and Solved by Agent 3 |
| V5 (a, b): Note B assigned to Benson Hui (exactly one option), read back | Note window (03-04); `untick_send_email_notification`, `select_note_user`, `assign_note` | `variation._note_b`, `driver.assign_to_user` | run (fake): `tests/test_summit_variation_run.py::test_the_run_books_a_case_b_job_v1_to_v5`; screen: only the refusal, `tests/test_variation_booker_offline.py::test_v5_a_user_not_once_in_the_list_is_never_pressed_for` (**GAP**: no screen-level happy path for `assign_to_user`) | none | Note B on Benson Hui |
| V5 (a, b): Note B found again ("Assignee:" Benson Hui), Linked, never Solved | Link to Project (13, 20) on a Note held by another user: not mapped (SPEC, safe side) | `variation._note_b`, `booking.link_project` | run (fake): `tests/test_summit_variation_run.py::test_the_run_books_a_case_b_job_v1_to_v5`, `::test_note_b_moved_after_the_assign_is_never_linked`, `::test_note_b_s_link_failing_after_the_assign_stops_at_v5` (**GAP**: screen-level only for the agent's own Note) | a failure: `ALERT PARTIAL_WRITE` or `GUARD_REFUSAL` step V5 | Note B Linked, on Benson Hui; first live use is the check |
| V5 (c): Note B Linked and Solved, left with Agent 3 | as V4 | `variation._solve_note` (step V5) | `tests/test_summit_variation_run.py::test_case_c_books_one_site_classification_variation_then_both_notes`, `::test_case_c_books_only_site_classification_beside_residential_analysis`, `::test_case_c_s_note_b_a_person_takes_before_v5_is_never_linked_or_solved` | none | both Notes Solved, with Agent 3 |
| **Booked** (cases a, b, c) | none | `run._book_job` (no trace `booked` event: no hold re-check) | `tests/test_summit_variation_run.py::test_the_run_books_a_case_b_job_v1_to_v5`, `::test_case_a_books_site_classification_then_residential_each_with_its_owner`, `::test_case_c_books_one_site_classification_variation_then_both_notes` | `agent3 book-case-a/b/c`: one `NOTE {"outcome": "booked", "task_id": ...}` for Note A (case a joins both Variations), `RUN_SUMMARY "client": "summit_variation", "booked": 1, "partial": 0` | `booked` count; MySys as the V rows above |
| Stop before the first Submit -> both Notes back to `---` by `unlink_assignee`, fresh context | Note window (30); `unlink_assignee` | `variation._stop`, `run._give_back` | `tests/test_summit_variation_run.py::test_a_stop_before_the_first_submit_returns_both_notes`, `::test_the_kill_switch_mid_job` | `agent3 stop-return-both`: `ALERT` at V1 (or kill switch `INFO`), both returned | both Notes back to `---` |
| Return fails -> both stay with Agent 3 | none | `run._give_back` | `tests/test_summit_variation_run.py::test_notes_not_returned_stay_with_agent_3_with_an_alert` | `ALERT` "Note not returned" | stale-Note stop holds later runs |
| **Partial** from the first Submit on (case a's second Variation included) -> both kept | none | `variation._stop` | `tests/test_summit_variation_run.py::test_case_a_s_second_variation_failing_is_a_partial_write_both_notes_kept`, `::test_a_note_a_person_takes_after_the_variations_is_left_partial`; `tests/test_variation_booker_offline.py::test_an_owner_not_once_among_the_options_is_a_partial_write_and_nothing_is_chosen` | `NOTE {"outcome": "partial"}`, `ALERT PARTIAL_WRITE` / `ACCURACY_BREACH` / `GUARD_REFUSAL` with step V2-V5 | a person finishes the job by hand |
| Job caps | none | `run._note_loop` | `tests/test_summit_variation_run.py::test_the_peek_cap_counts_jobs_and_names_them` | `INFO  run cap reached: {left} jobs left for the next run` | cap 1 per run for now |
