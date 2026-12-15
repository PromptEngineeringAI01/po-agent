"""Agent 3's peek: each target task's Certify Analysis person, from its
Stage Table (Joey, 14 Dec 2026; SPEC.md -> Agent 3; docs/screen-map.md
row 19). Read only, before any write: the Variation owner the decision
expects (or assigns, Summit Homes Display) is named by it.

From the project window, per task: its details row's Task Creator cell
opens the task in the same window (`open_new_task_detail`, as W2's
read-back), its "Stage Table" button shows the table
(`open_stage_table`), the rows whose Stage is exactly "Certify Analysis"
give their Completed By, and "-- Select Task --" brings the project back
(`back_to_project`). Cells are counted by their place in the row (live's
empty cells have no accessibility node), header and rows alike, th or
td.
"""

import re
from collections.abc import Sequence

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page

from po_agent.core.errors import GuardRefusal, PoAgentError
from po_agent.core.models import StageCertifier, TaskWithVariations
from po_agent.mysys import booking, driver, wait
from po_agent.mysys.guard import ActionGuard

STAGE_TABLE = "Stage Table"
STAGE = "Stage"
COMPLETED_BY = "Completed By"
CERTIFY_ANALYSIS = "Certify Analysis"


def certified_by(
    guard: ActionGuard,
    page: Page,
    project: Locator,
    pln: str,
    tasks: Sequence[TaskWithVariations],
) -> tuple[StageCertifier, ...]:
    """Each of `tasks`' Certify Analysis person, in order: its Completed By
    (whitespace collapsed), "" when it has no such row or the cell is blank.
    A task not read (its window, tab or table not shown and settled within
    LOAD_TIMEOUT_MS, two Certify Analysis rows naming different people, or
    the page not as mapped) is left out, and so is every task after it: the
    window is then not known to be the project's. A guard refusal goes
    through."""
    found: list[StageCertifier] = []
    for task in tasks:
        try:
            window, person = _read(guard, page, project, task)
            if person is None:
                break
            found.append(StageCertifier(task_no=task.task_no, completed_by=person))
            project = booking.back_to_project(guard, page, window, pln)
        except GuardRefusal:
            raise
        except (PoAgentError, PlaywrightError):
            break
    return tuple(found)


def _read(
    guard: ActionGuard, page: Page, project: Locator, task: TaskWithVariations
) -> tuple[Locator, str | None]:
    """The task opened from the project and its Stage Table read."""
    if not task.task_creator.strip():
        return project, None  # its details row unread: nothing to open
    header = project.locator("tbody tr").filter(
        has_text=re.compile(rf"^\s*\({re.escape(task.task_no)}\)\s*\|")
    )
    if header.count() != 1:
        return project, None
    details = header.locator("xpath=following-sibling::tr[1]")
    cell = details.get_by_role("cell", name=task.task_creator, exact=True)
    guard.act("open_new_task_detail", project, cell)
    number = task.task_no.removeprefix("tsk_")
    window = driver._innermost(
        page,
        page.get_by_role("heading", name=re.compile(rf"^TSK_{number}\s")),
        page.get_by_role("button", name=STAGE_TABLE, exact=True),
    )
    if not driver._shows(window, wait.LOAD_TIMEOUT_MS):
        return window, None
    tab = window.get_by_role("button", name=STAGE_TABLE, exact=True)
    guard.act("open_stage_table", window, tab)
    people = wait.settled(
        wait.within(page), lambda: _certifiers(window), lambda _: True
    )
    if people is None or len(people) > 1:
        return window, None
    return window, people[0] if people else ""


def _cells(row: Locator) -> list[str]:
    return [" ".join(text.split()) for text in row.locator("th, td").all_inner_texts()]


def _certifiers(window: Locator) -> tuple[str, ...] | None:
    """The distinct Completed By of the Stage Table's Certify Analysis
    rows, sorted (a blank one is ""); None while the one table with a
    Completed By header, and at least one stage row (as many cells as the
    header), is not shown: a header alone names nobody, its rows may come
    later (PR review, 14 Dec 2026). A read that fails (a Playwright error,
    the table re-rendering) is None too, not settled yet, as wait.settled
    asks (PR 329's CI flake, 15 Dec 2026)."""
    try:
        return _read_certifiers(window)
    except (PoAgentError, PlaywrightError):
        return None


def _read_certifiers(window: Locator) -> tuple[str, ...] | None:
    heading = window.page.locator("th, td").filter(
        has_text=re.compile(rf"^\s*{COMPLETED_BY}\s*$")
    )
    table = window.locator("table").filter(has=heading)
    if table.count() != 1:
        return None
    header: list[str] | None = None
    stages = 0
    people: set[str] = set()
    for row in table.locator("tr").all():
        cells = _cells(row)
        if header is None:
            if STAGE in cells and COMPLETED_BY in cells:
                header = cells
            continue
        if len(cells) != len(header):
            continue
        stages += 1
        if cells[header.index(STAGE)] == CERTIFY_ANALYSIS:
            people.add(cells[header.index(COMPLETED_BY)])
    if header is None or not stages:
        return None
    return tuple(sorted(people))
