"""B1 holds a silently released task again (Joey, 16 Dec 2026: "complete the
Hold again."; decisions, 16 Dec 2026, B1 holds a lost task again), offline.

MySys has put a held task back to "New Project" with no row in any Log (11 Nov
and 16 Dec 2026). A person's Un-Hold, such as a builder's call-up, leaves a
"Project Unhold" row and must never be overwritten. So the agent holds again
only when the project's Log, read in full, ends for this task with the
agent's own Project Hold. Values are fake.
"""

import pytest

from po_agent.mysys.hold_again import LogRow, released_silently

AGENT = "Agent 1 (B1 Homes)"
TASK = "tsk_200001"


def log_row(action: str, at: str, *, user: str = AGENT, entity: str = TASK) -> LogRow:
    return LogRow(entity=entity, action=action, user=user, at=f"16 Dec 2026 {at}")


CREATED = [
    log_row("Create Project", "08:19", user="Sample Person", entity="pln_10001"),
    log_row("Create Task", "08:19", user="Sample Person", entity="tsk_200000"),
    log_row("Status Change", "09:47"),
    log_row("Reset Initial Approval Date", "09:47"),
    log_row("Create Task", "09:47"),
    log_row("Create Task", "09:47", user="Perth Scheduling (Client)"),
]
HELD = [log_row("Status Change", "09:48"), log_row("Project Hold", "09:48")]
UNHELD = [
    log_row("Status Change", "11:23"),
    log_row("Reset turn around time", "11:23"),
    log_row("Project Unhold", "11:23"),
]


def test_our_own_hold_as_the_tasks_last_row_is_a_silent_release():
    assert released_silently([*CREATED, *HELD], TASK, AGENT)


def test_other_tasks_rows_after_it_do_not_matter():
    later = [
        log_row("Project Unhold", "10:00", user="Sample Person", entity="tsk_200000"),
        log_row("Document Upload", "10:00", user="Sample Person", entity="pln_10001"),
    ]
    assert released_silently([*CREATED, *HELD, *later], TASK, AGENT)


def test_held_again_after_an_older_unhold_is_a_silent_release():
    again = [log_row("Status Change", "12:00"), log_row("Project Hold", "12:00")]
    assert released_silently([*CREATED, *HELD, *UNHELD, *again], TASK, AGENT)


@pytest.mark.parametrize(
    "rows",
    [
        [],
        CREATED,
        [*CREATED, *HELD, *UNHELD],
        [*CREATED, *HELD, log_row("Project Unhold", "11:23", user="Sample Person")],
        [*CREATED, *HELD, log_row("Status Change", "11:23", user="Sample Person")],
        [*CREATED, *HELD, log_row("Something New", "11:23")],
        # Within one minute the rows' order is all there is: not enough.
        [*CREATED, log_row("Project Unhold", "09:48"), *HELD],
        [*CREATED, *HELD, log_row("Project Hold", "10:00", user="Sample Person")],
        # Newest first, or shuffled: not the order the rule reads.
        [*reversed([*CREATED, *HELD])],
        [*HELD, *CREATED],
        [*CREATED, *HELD, log_row("Status Change", "soon", entity="tsk_200000")],
        [*CREATED, log_row("Project Hold", "09:48", entity="tsk_2000011")],
    ],
    ids=[
        "empty",
        "never-held",
        "our-own-unhold",
        "a-persons-unhold",
        "a-status-change",
        "an-unknown-action",
        "an-unhold-in-the-same-minute",
        "a-persons-hold",
        "newest-first",
        "shuffled",
        "a-time-not-read",
        "a-longer-task-number",
    ],
)
def test_anything_else_is_not(rows):
    assert not released_silently(rows, TASK, AGENT)
