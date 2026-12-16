"""The hold re-check's one write: a silently released task is put On Hold
again (Joey, 16 Dec 2026: "complete the Hold again."; SPEC.md -> Hold
re-check). B1 only (`core/run.py`).

MySys has put a held task back to "New Project" with no row in any Log (11
Nov, 7 Dec and 16 Dec 2026). A person's Un-Hold, such as a builder's
call-up, leaves a "Project Unhold" row and is never overwritten. So the task
is held again only when all of this is read, on the project window the
re-check left open:

- its row says exactly "New Project", with its own Hold and no Un-Hold;
- the project's Log (`open_project_log`, read only), read in full, has the
  agent's own Project Hold as this task's last row (`released_silently`);
- back on the Tasks tab, the row still says so, and the agent is still
  enabled (the kill switch, re-read).

Then W3's own path, once: Hold, the note, every dialog check, the dialog's
Hold, and the read-back. Anything else, and any error before Hold is pressed,
writes nothing and lets the run go on.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page

from po_agent.core.errors import PoAgentError, UnexpectedScreen
from po_agent.core.trace import Booking
from po_agent.mysys import booking, driver, wait
from po_agent.mysys.guard import ActionGuard

NEW_PROJECT = "New Project"
HOLD = "Project Hold"
UNHOLD = re.compile(r"un-?\s*hold", re.IGNORECASE)
_AT = "%d %b %Y %H:%M"
LOG_HEADER = ("Entity", "Name", "Type", "Action", "User", "Date Time", "Note")
# The same rows on this many reads in a row (a second at POLL_MS): a Log still
# loading could lack the Un-Hold.
LOG_SETTLE_READS = 3

# What became of a lost hold: "held_again" is the only one that wrote.
Outcome = Literal[
    "held_again", "log_not_read", "not_silent", "other_status", "not_read"
]


@dataclass(frozen=True)
class LogRow:
    """One row of a project's Log tab, without its Name, Type and Note."""

    entity: str
    action: str
    user: str
    at: str


def released_silently(rows: Sequence[LogRow], task_id: str, agent: str) -> bool:
    """The Log, oldest row first, says nobody released the task: its last row
    is the agent's own Project Hold, and no Un-Hold of it shares that minute
    (the Log has no seconds), nor of the project itself then or later. A
    row out of time order, or whose time can't be read, is False: the rule
    needs the order."""
    try:
        times = [datetime.strptime(row.at, _AT) for row in rows]
    except ValueError:
        return False
    if times != sorted(times):
        return False
    dated = list(zip(rows, times, strict=True))
    task = [(row, at) for row, at in dated if row.entity == task_id]
    if not task:
        return False
    last, held_at = task[-1]
    if last.action != HOLD or last.user != agent:
        return False
    return not any(
        UNHOLD.search(row.action) and at >= held_at
        for row, at in dated
        if row.entity == task_id or not row.entity.startswith("tsk_")
    )


def hold_again(
    guard: ActionGuard,
    page: Page,
    booked: Booking,
    agent: str,
    before_write: Callable[[], None],
) -> Outcome:
    """Holds `booked`'s task again if it was released silently (module
    docstring), else writes nothing and says why; "not_read" for an error
    while reading, a guard refusal included (the trace names the action).
    `page` shows its project, as `driver.recheck_hold` left it.
    `before_write` re-reads the kill switch and raises to stop. An error from
    the Hold click on means the write is not known to have worked."""
    try:
        why_not = _why_not(guard, page, booked, agent)
    except (PoAgentError, PlaywrightError):
        return "not_read"
    if why_not is not None:
        return why_not
    before_write()
    project = booking.project_window(page, booked.pln)
    dialog = booking.open_hold(guard, page, project, booked.task_id)
    booking.fill_hold(guard, dialog)
    booking.confirm_hold(guard, page, dialog)
    booking.check_on_hold(project, booked.task_id)
    return "held_again"


def _why_not(
    guard: ActionGuard, page: Page, booked: Booking, agent: str
) -> Outcome | None:
    """None when the task was released silently and the window is back on its
    Tasks tab, else why it is not held again. Reads only."""
    project = booking.project_window(page, booked.pln)
    if not _new_project(project, booked.task_id):
        return "other_status"
    rows = _read_log(guard, page, booked.pln)
    if rows is None:
        return "log_not_read"
    if not released_silently(rows, booked.task_id, agent):
        return "not_silent"
    window = booking.project_tabs_window(page, booked.pln)
    tasks = window.get_by_role("button", name="Tasks", exact=True)
    guard.act("open_project_tasks", window, tasks)
    project = booking.project_window(page, booked.pln)
    if not driver._shows(project, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("project window did not come back")
    return None if _new_project(project, booked.task_id) else "other_status"


def _new_project(project: Locator, task_id: str) -> bool:
    """The task's row in the settled table: Status exactly "New Project", one
    Hold and no Un-Hold."""
    if driver.settled_tasks(project).get(task_id) != NEW_PROJECT:
        return False
    header = booking._task_header(project, task_id)
    hold = header.get_by_role("button", name="Hold", exact=True)
    un_hold = header.get_by_role("button", name="Un-Hold", exact=True)
    return hold.count() == 1 and un_hold.count() == 0


def _read_log(guard: ActionGuard, page: Page, pln: str) -> tuple[LogRow, ...] | None:
    """The project's whole Log, oldest first; None when it isn't known to be
    whole within LOAD_TIMEOUT_MS. The tab loads its rows after the click, so
    the same rows must be read LOG_SETTLE_READS times in a row."""
    window = booking.project_tabs_window(page, pln)
    log = window.get_by_role("button", name="Log", exact=True)
    guard.act("open_project_log", window, log)
    return wait.settled(
        wait.within(page), lambda: _whole_log(window), bool, LOG_SETTLE_READS
    )


def _whole_log(window: Locator) -> tuple[LogRow, ...] | None:
    """The Log as live shows it (docs/screen-map.md, the Log tab): one table,
    its first row the seven names, every other row seven cells. None for
    anything else, and for any sign that rows are left out: "Show System
    Logs" (live shows it when there are system rows) or a pager."""
    heading = window.page.locator("th, td").filter(
        has_text=re.compile(r"^\s*Entity\s*$")
    )
    try:
        table = window.locator("table").filter(has=heading)
        left_out = (
            window.get_by_text(re.compile(r"System Logs|Page \d+ of", re.IGNORECASE))
            .or_(window.get_by_text("Next", exact=True))
            .or_(window.get_by_role("checkbox"))
        ).visible
        if table.count() != 1 or left_out.count() != 0:
            return None
        # One call for every row: a row's innerText holds its cells separated
        # by tabs (driver.task_rows).
        texts = table.locator("tr").all_inner_texts()
    except PlaywrightError:
        return None
    rows = [tuple(" ".join(c.split()) for c in text.split("\t")) for text in texts]
    if not rows or rows[0] != LOG_HEADER or any(len(r) != 7 for r in rows):
        return None
    return tuple(
        LogRow(entity=entity, action=action, user=user, at=at)
        for entity, _, _, action, user, at, _ in rows[1:]
    )
