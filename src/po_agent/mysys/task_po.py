"""The PO Number of each live Compaction Test, or Base Cut Inspection
(decisions, 17 Dec 2026), on the project, for Summit's duplicate check
(decisions, 15 Dec 2026: two or three compaction tasks can sit under one
PLN; docs/screen-map.md rows 07, 19). Read only,
before any write: at step 10, and again at W1's reopen.

The Tasks table doesn't show PO numbers, the task's own screen does. From
the project window, per task: its details row's Task Creator cell opens it
in the same window (`open_new_task_detail`, as W2's read-back), PO Number is
read, and "-- Select Task --" brings the project back (`back_to_project`).
The client's decision judges the numbers; a task not read counts as a
duplicate there.
"""

import re
from collections.abc import Sequence

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page

from po_agent.core.errors import GuardRefusal, PoAgentError
from po_agent.core.models import COMPACTION_TEST, TaskPo
from po_agent.mysys import booking, driver, wait
from po_agent.mysys import tasks as task_table
from po_agent.mysys.guard import ActionGuard, Refused

_OPEN = "open_new_task_detail"
_TASK_CREATOR_CELL = 1  # the details row's second cell (row 07)


def _variation_option(name: str) -> re.Pattern[str]:
    """A Variation of a task called `name` in the task select (row 35)."""
    return re.compile(rf"(?:↳ ?)?\(tsk_[0-9]+ Variation\) \[{re.escape(name)}\]")


def task_pos(
    guard: ActionGuard,
    page: Page,
    project: Locator,
    pln: str,
    task_nos: Sequence[str],
    name: str = COMPACTION_TEST,
) -> tuple[TaskPo, ...]:
    """The PO Number (whitespace collapsed) of each of `task_nos`, all tasks
    called `name`, in order, read from the settled project window `project`.
    A task not read is left out, and so is every task after it (one is enough
    for a duplicate, and the window is then not known to be the project's):
    its screen not as
    mapped or not shown within LOAD_TIMEOUT_MS, the project not back after
    it, no PO Number, a Task Creator cell the guard would refuse (asked
    first, so a blank one is a skip as today and not an ALERT), or a
    Variation under it, which may be another compaction with a PO of its
    own. None is read when the Variations can't be (`_varied`). A refused
    act goes through."""
    if not task_nos:
        return ()
    found: list[TaskPo] = []
    try:
        varied = _varied(page, project, task_nos, name)
        if varied is None:
            return ()
        for task_no in task_nos:
            if task_no in varied:
                break
            window = _open(guard, page, project, task_no, name)
            if window is None:
                break
            po_number = _po_number(page, window, task_no, name)
            if not po_number:
                break
            project = booking.back_to_project(guard, page, window, pln)
            found.append(TaskPo(task_no=task_no, po_number=po_number))
    except GuardRefusal:
        raise
    except (PoAgentError, PlaywrightError):
        pass  # what was read stands; the rest counts as not read
    return tuple(found)


def _varied(
    page: Page, project: Locator, task_nos: Sequence[str], name: str
) -> set[str] | None:
    """The tasks with a Variation under them, once two reads in a row of a
    table showing all of `task_nos` agree. None when they don't, or when the
    task select lists a Variation of a task called `name`: it doesn't say by
    itself whose, so every task counts as not read."""
    option = _variation_option(name)

    def read() -> tuple[set[str], bool] | None:
        try:
            tasks = task_table.tasks_with_variations(driver.task_rows(project))
            options = project.locator("option").all_inner_texts()
        except (PoAgentError, PlaywrightError):
            return None  # a half-rendered row
        if not set(task_nos) <= {task.task_no for task in tasks}:
            return None
        listed = any(option.fullmatch(" ".join(o.split())) for o in options)
        return {task.task_no for task in tasks if task.variations}, listed

    settled = wait.settled(wait.within(page), read, lambda _: True)
    if settled is None:
        return None
    varied, listed = settled
    return None if listed else varied


def _open(
    guard: ActionGuard, page: Page, project: Locator, task_no: str, name: str
) -> Locator | None:
    """The window showing the task, None when it can't be opened. The cell is
    found by its place, not its name: a task booked by hand can have the
    same person as Lodged By."""
    # The rows come back after the window does (row 10).
    if not driver._shows(
        booking._task_header(project, task_no, name), wait.LOAD_TIMEOUT_MS
    ):
        return None
    cell = (
        booking._details_row(project, task_no, name)
        .locator("td")
        .nth(_TASK_CREATOR_CELL)
    )
    if not cell.inner_text().strip():
        return None
    if isinstance(guard.vet(_OPEN, project, cell), Refused):
        return None
    guard.act(_OPEN, project, cell)
    window = booking.task_detail_window(page, task_no, name)
    return window if driver._shows(window, wait.LOAD_TIMEOUT_MS) else None


def _po_number(page: Page, window: Locator, task_no: str, name: str) -> str | None:
    """PO Number in the task's own section, once two reads agree; None when
    the label isn't there."""
    section = booking._section(
        window,
        page.get_by_role("heading", name=f"{task_no} [{name}]", exact=True),
        booking._bold(page, "PO Number:"),
    )

    def read() -> str | None:
        try:
            return driver._labelled(section, "PO Number:")
        except (PoAgentError, PlaywrightError):
            return None

    return wait.settled(wait.within(page), read, lambda _: True)
