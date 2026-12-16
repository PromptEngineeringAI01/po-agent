# Feature Map

A snapshot of 11 Dec 2026, not maintained (decisions, 11 Dec 2026, Feature Map not maintained): its rows may be out of date, and checking a run against it is optional. The 4 gaps below have offline tests since that entry.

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

Each file has: Sub-features, How to get to it (user POV), Driving it offline, End state (what proves it), Gotchas, and Actions: every MySys action and printed outcome of that flow, skip and return paths included, with what proves each one.

## Actions every flow shares

Columns: the MySys screen (`docs/screen-map.md` row) and guard target (`ALLOWLIST` in `src/po_agent/mysys/guard.py`); the code path; the offline test(s), `file::test`, run by `check.py` and CI; the Drive line, the scenario and run-output line `uv run scripts/verify_drive.py <agent>` should show; Live, what to compare in the first live hourly run after the tag moves (`after-production-tag.md`). **GAP**: no offline proof at that layer. Seam 2 on the test site is by hand only and not counted.

| Action / outcome | Screen, guard target | Code | Offline test | Drive line | Live |
|---|---|---|---|---|---|
| Log in | login page; `login_username`, `login_password`, `login_submit` | `mysys/driver.py::login` | `tests/test_driver.py::test_login_fills_through_the_guard_and_waits_for_the_project_menu`, `::test_a_refused_login_is_login_failed_without_the_password` | `INFO  logged in` | `logged in` in runs.log; a bad login is `ALERT LOGIN_FAILED`, exit 2 |
| Hold re-check of recent Compaction Test bookings (B1, Summit; not Agent 3) | Projects search, project window, task row (rows 06-07, 19); `search_project`, `submit_project_search`, `open_project`, read only; B1's lost hold also `open_project_log`, `open_project_tasks` and W3's hold actions | `core/run.py::_hold_recheck`, `driver.recheck_hold`, `hold_again.hold_again` (B1) | `tests/test_hold_recheck.py::test_a_held_task_is_rechecked_before_any_note_and_the_run_goes_on`, `::test_a_lost_hold_alerts_with_the_bookings_note_and_the_run_goes_on`, `::test_a_cancelled_task_is_not_an_alert`, `::test_at_most_ten_are_rechecked_newest_first`; `tests/test_hold_again.py` | `INFO  hold re-check: {checked} checked, {lost} not on hold`; a lost hold `ALERT HOLD_LOST` | the count line; no `HOLD_LOST` unless a person changed a task |
| Stale-Note stop: a Note left with the agent stops the run | My Notes (row 29); `open_my_notes` | `driver.open_my_notes`, `read_my_notes` | `tests/test_assignee_offline.py::test_any_note_in_my_notes_stops_the_run_before_the_note_pool`, `::test_a_second_page_of_my_notes_stops_the_run_as_more_pages` | exit 1, before any Note | the hour after a partial write stops again until a person clears it |
| Note Pool read, filters set | Note Pool (rows 01, 27); `open_note_pool`, `set_pool_filter`, `set_locked_filter`, `set_source_filter` + `open_source_filter` (Summit, Agent 3), `refresh_note_pool` | `driver.set_note_pool_filters`, `read_note_pool`, `run._read_eligible` | `tests/test_driver.py::test_filters_are_set_by_name_and_read_back`; `tests/seam2/test_run_loop_offline.py::test_eligible_notes_go_newest_first_up_to_the_cap_from_one_list_read`; `::test_more_pages_in_the_eligible_read_alerts_before_any_note` | `INFO  note pool filters set`, `INFO  note pool read: {rows} rows, {eligible} eligible`; page 2 `ALERT MORE_PAGES` | rows/eligible counts plausible for the hour |
| Find a Note again, open it | Note Pool search, Note window (rows 02, 25); `search_note_pool`, `open_note` | `driver.find_note_again`, `open_note` | `tests/test_driver.py::test_the_search_is_filled_after_the_filters_then_refreshed` | none (trace) | trace steps, all `pass` |
| Download the PO PDF (exactly one `.pdf` link) | Note window (row 05); `download_attachment` | `driver.download_pdf` | `tests/test_download_cleanup.py::test_clicks_only_when_there_is_exactly_one_pdf_link`, `::test_download_folder_empty_after_an_exception_mid_note` | none | none |
| Kill switch, run window, run lock, caps | none | `core/controls.py`, `core/runlock.py`, `run._note_loop` | `tests/test_run_controls_offline.py::test_kill_switch_off_exits_0_before_any_browser`, `::test_decide_only_outside_the_window_exits_0_without_contacting_mysys`, `::test_the_note_cap_leaves_the_rest_for_the_next_run`, `::test_the_time_cap_stops_before_a_new_note_and_finishes_the_one_in_progress`; `tests/test_runlock.py` | `INFO  kill switch on: run not started` / `run stopped`, `INFO  outside the run window: run not started`, `INFO  run lock held: run not started`, `INFO  run cap reached: {left} notes left for the next run`; a stuck lock `ALERT RUN_LOCK_STUCK` | exit 0 for each; `RUN_SUMMARY` counts |
| Config or secrets wrong | none | `core/config.py`, `core/secrets.py` | `tests/test_exit_codes.py`, `tests/test_client_profile.py` | `ALERT CONFIG`, exit 2 | never after a tag move unless the config changed |
| Every write goes through the guard; denylist refused | every screen; `ActionGuard.act` / `vet` | `mysys/guard.py` | `tests/test_guard.py::test_act_refuses_each_denylisted_name_and_does_not_click`, `::test_denylist_is_the_spec_list`, `::test_allowlist_is_spec_section_5_plus_the_spec_additions`; `tests/test_guard_check.py` | a refusal is `ALERT GUARD_REFUSAL` | no `GUARD_REFUSAL` |

The run's last line is always `RUN_SUMMARY {... "client": ..., "booked", "skipped", "partial", "exit_code"}`; exit codes 0 finished, 1 stopped, 2 config/secrets/login, 3 accuracy breach.

## Gaps (no offline proof at that layer)

1. **Agent 3 V5, assign Note B to Benson Hui**: `driver.assign_to_user`'s happy path is proven only through the run-level fake; the fake-HTML test covers only its refusal (user not once in the list). B1's and Summit's take/return use the same `_assign`, so the shared part is covered.
2. **Agent 3 V5, Link Note B after its assign**: Link to Project on a Note held by another user is not mapped (screen-map row 20 is the agent's own Note; SPEC "safe side, Joey to confirm"). Offline only through the run-level fake; the first live booking is the proof.
3. **Agent 3 `POOL` line**: proven at the output layer only; no run-level test asserts the line appears after `note pool read` (the `agent3` Drive evidence shows it).
4. **Summit hold re-check**: the listing of Summit's own bookings is tested; no run-level test of a Summit run re-checking them (B1's run-level tests cover the shared code).
