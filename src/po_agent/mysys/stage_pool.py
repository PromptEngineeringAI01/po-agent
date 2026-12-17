"""A new Base Cut Inspection's owner pool, step C3 (Joey, 17 Dec 2026;
SPEC.md -> Client 2, Base Cut Inspection; screen-map rows 38-39).

MySys gives the new task's Active Stage the pool by itself, so the owner is
read first. When it is another, the agent assigns the pool in Assign Stage
Owner, only while the window's user list is at its placeholder, and reads
the owner again. Whatever can't be read or done is a False, never a stop:
the booking goes on and the run prints one ALERT. Only a refused guard act
goes through.
"""

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Locator, Page

from po_agent.core.errors import GuardRefusal, PoAgentError
from po_agent.core.models import BASE_CUT
from po_agent.mysys import booking, driver, variation, wait
from po_agent.mysys.guard import (
    LABEL_TARGETS,
    STAGE_POOL_PLACEHOLDER,
    STAGE_USER_PLACEHOLDER,
    ActionGuard,
    Refused,
)

_OPEN = "open_stage_owner"
_POOLS = LABEL_TARGETS["select_stage_owner_pool"]  # ("Assign Stage to", select)


def set_owner_pool(
    guard: ActionGuard,
    page: Page,
    project: Locator,
    task_no: str,
    *,
    creator: str,
    pool: str,
) -> bool:
    """Opens the new Base Cut Inspection `task_no` from its own details row in
    `project` and leaves its Active Stage owner `pool`: True once it reads
    so, as MySys made it or after the agent assigned it."""
    try:
        details = booking._details_row(project, task_no, BASE_CUT)
        booking.open_task_detail(guard, project, details, creator=creator)
        window = booking.task_detail_window(page, task_no, BASE_CUT)
        if not driver._shows(window, wait.LOAD_TIMEOUT_MS):
            return False
        if variation.read_stage_owner(page, window, pool) == pool:
            return True
        if not _assign(guard, page, window, pool):
            return False
        return variation.read_stage_owner(page, window, pool) == pool
    except GuardRefusal:
        raise
    except (PoAgentError, PlaywrightError):
        return False


def _assign(guard: ActionGuard, page: Page, window: Locator, pool: str) -> bool:
    """The Active Stage owner, as it reads now, opens Assign Stage Owner; the
    one option reading exactly `pool` is chosen and read back, the user list
    still at its placeholder, then Submit. Attach client file and Note are
    left as they are (row 39). False, with nothing submitted, when the
    window is not so. An owner the guard would refuse to open (asked first)
    is a False too, not a stop."""
    shown = variation._stage_owner(window)
    if shown.count() != 1:
        return False
    current = " ".join(shown.inner_text().split())
    if isinstance(guard.vet(_OPEN, window, shown, current), Refused):
        return False
    guard.act(_OPEN, window, shown, current)
    dialog = variation.stage_dialog(page)
    if not driver._shows(dialog, wait.LOAD_TIMEOUT_MS):
        return False
    users = driver.field_by_label(dialog, *variation.STAGE_USERS)
    pools = driver.field_by_label(dialog, *_POOLS)
    options = [text.strip() for text in pools.locator("option").all_text_contents()]
    if (
        booking._chosen(users) != STAGE_USER_PLACEHOLDER
        or booking._chosen(pools) != STAGE_POOL_PLACEHOLDER
        or options.count(pool) != 1
    ):
        return False
    guard.act("select_stage_owner_pool", dialog, pools, pool)
    if (
        booking._chosen(pools) != pool
        or booking._chosen(users) != STAGE_USER_PLACEHOLDER
    ):
        return False
    submit = dialog.get_by_role("button", name="Submit", exact=True)
    guard.act("submit_stage_owner", dialog, submit)
    return booking._gone(dialog)
