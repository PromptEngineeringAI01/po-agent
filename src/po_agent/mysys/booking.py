"""The supervised demo's screens: Note window, Projects, Create New Task,
Hold, Link to Project and Solved (decisions, 27 Oct 2026).

Built from docs/screen-map.md v1.2 (rows 02-14, 15b, 25-28) and the 16 Oct
captures, and SPEC.md -> MySys screen rules. Every page action goes through
the guard; everything else here only reads. Each window is the innermost
visible element that holds its heading and one control only it has, so a
minimised copy or a hidden twin is never in scope. Fields with no accessible
name are found by their visible label inside their window (open item 8);
never by generated id or position.

Link to Project selects the result's pln cell only (row 20; the guard
allows nothing else); the --probe-link snapshots stay for mapping.

Reads that fail become a fixed `UnexpectedScreen` (or `WriteNotStarted` /
`PartialWrite` for a failed check), never a Playwright message or page text.
"""

import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal

from playwright.sync_api import ElementHandle, FilePayload, Locator, Page
from playwright.sync_api import Error as PlaywrightError

from po_agent.core.errors import (
    AccuracyBreach,
    PartialWrite,
    UnexpectedScreen,
    WriteNotStarted,
)
from po_agent.core.models import BASE_CUT, COMPACTION_TEST, SkipReason
from po_agent.core.runlog import RunLog
from po_agent.mysys import driver, wait
from po_agent.mysys import tasks as task_table
from po_agent.mysys.guard import ActionGuard

HOLD_NOTE = "ON HOLD UNTIL CALL UP"
REMINDER = "Send me a reminder email every days"
# Row 11: "There are 58 related jobs with the same sales type/ suburb/ ...".
RELATED_JOBS = re.compile(r"^There are (\d+) related jobs\b")
OFFICE = "Prompt Engineering Pty Ltd"
NOT_CHOSEN = "Choose..."
SELECT_USER = driver.SELECT_USER
SELECT_POOL = driver.SELECT_POOL
ALL_POOLS = driver.ALL_POOLS
ALL_LOCKED = driver.ALL_LOCKED
PROJECTS_NO_RECORD = driver.PROJECTS_NO_RECORD
# A new task's Status cell (row 10). A Base Cut Inspection goes on to Report
# Analysis (Joey, 17 Dec 2026).
NEW_TASK_STATUSES = {
    COMPACTION_TEST: ("New Project", "Inspection Analysis"),
    BASE_CUT: ("New Project", "Report Analysis"),
}
# Each task's own checkbox in Create New Task, `- <name>` (row 08).
TICK_ACTIONS = {
    COMPACTION_TEST: "tick_compaction_test",
    BASE_CUT: "tick_base_cut_inspection",
}
SNAPSHOT_DIR = Path(__file__).resolve().parents[3] / "private" / "captures" / "test"
# The Projects list as a hashable state (_project_list): ("none",) or
# ("rows", row texts, pages).
ListState = tuple[Any, ...]


# Finding windows and fields; the shared ones live in driver.py.

_innermost = driver._innermost
_exact = driver._exact
_labelled = driver._labelled
_shows = driver._shows
_container = driver.label_block
_field = driver.field_by_label
note_window = driver.note_window
leave_menu = driver.leave_menu
read_assignee = driver.read_assignee
read_status = driver.read_status


def _chosen(select: Locator) -> str:
    return (select.locator("option:checked").text_content() or "").strip()


def _gone(locator: Locator) -> bool:
    try:
        locator.wait_for(state="detached", timeout=wait.LOAD_TIMEOUT_MS)
        return True
    except PlaywrightError:
        return False


def save_snapshot(page: Page, step: str) -> Path | None:
    """The page's ARIA snapshot to private/captures/test/demo-<step>.yml
    (real data: laptop only, never committed). Best effort: None on failure."""
    try:
        snapshot = page.locator("body").aria_snapshot()
        # A page's snapshot shows a child frame only as "- iframe".
        for frame in page.frames[1:]:
            inner = frame.locator("body").aria_snapshot()
            snapshot += f"\n# frame {frame.name or '(no name)'}\n{inner}"
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        path = SNAPSHOT_DIR / f"demo-{step}.yml"
        path.write_text(snapshot, encoding="utf-8")
        return path
    except (PlaywrightError, OSError):
        return None


# Note window (rows 02-04, 13-15b)


def open_note(guard: ActionGuard, page: Page, panel: Locator, note_id: str) -> Locator:
    """Opens the Note from its Note Pool row by the row's ID cell."""
    cell = panel.get_by_role("cell", name=note_id, exact=True)
    wait.retry_opening(guard, "open_note", panel, cell)
    window = note_window(page, note_id)
    if not _shows(window, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("Note window did not open")
    return window


def has_link_to_project(window: Locator) -> bool:
    """Step 2a: not linked yet (no project button, no Change Project)."""
    try:
        link = window.get_by_role("button", name="Link to Project", exact=True)
        change = window.get_by_role("button", name="Change Project", exact=True)
        return link.count() == 1 and change.count() == 0
    except PlaywrightError:
        raise UnexpectedScreen("Note window not readable") from None


# Send Email Notification: the driver's one control (decisions, 20 Nov
# 2026, one Send Email control); the demo records no event (no run log).
untick_send_email = driver.untick_send_email
check_send_email = driver.check_send_email


def _list(window: Locator, placeholder: str) -> Locator:
    # Row 26: the Note window's select that holds the placeholder option.
    option = window.page.locator("option").filter(has_text=_exact(placeholder))
    return window.locator("select").filter(has=option)


def _reads(window: Locator, label: str, wanted: str) -> bool:
    """Polls a label until it reads `wanted`, for up to 15 s; a label that
    is gone for a moment (the window re-rendering) is read again."""
    return wait.until(
        wait.within(window.page), lambda: _labelled(window, label) == wanted
    )


def _assign(guard: ActionGuard, window: Locator, assignee: str) -> None:
    """Assign, then wait for "Assignee:" to read `assignee`."""
    check_send_email(window, None, None, None)  # right before the committing click
    guard.act(
        "assign_note", window, window.get_by_role("button", name="Assign", exact=True)
    )
    if not _reads(window, "Assignee:", assignee):
        raise UnexpectedScreen("assignee did not read back")
    check_send_email(window, None, None, None)


def take_note(guard: ActionGuard, window: Locator, agent: str) -> None:
    """Step 2: Send Email unticked, user list = the agent, pool list left at
    --Select Pool--, Assign; read back the assignee."""
    untick_send_email(guard, window)
    guard.act("select_note_user", window, _list(window, SELECT_USER), agent)
    try:
        pool = _chosen(_list(window, SELECT_POOL))
    except PlaywrightError:
        raise UnexpectedScreen("pool list not readable") from None
    if pool != SELECT_POOL:
        raise UnexpectedScreen("pool list not at its placeholder")
    _assign(guard, window, agent)


def return_note(guard: ActionGuard, window: Locator, pool: str) -> None:
    """Row 15b: one Assign with --Select User-- and the pool."""
    untick_send_email(guard, window)
    guard.act("select_note_user", window, _list(window, SELECT_USER), SELECT_USER)
    guard.act("select_note_pool", window, _list(window, SELECT_POOL), pool)
    _assign(guard, window, pool)


def download_hrefs(window: Locator) -> list[str]:
    links = window.get_by_role("link", name="Download document", exact=True)
    try:
        return [link.get_attribute("href") or "" for link in links.all()]
    except PlaywrightError:
        raise UnexpectedScreen("attachment not readable") from None


# Moved to the driver for the decide-only run (3.3); the demo keeps the name.
note_body = driver.note_body


def download_pdf(guard: ActionGuard, page: Page, window: Locator) -> tuple[str, bytes]:
    """Step 3: the "Download document" click inside expect_download; the file
    is read into memory and deleted at once (D2). Returns its suggested name
    and bytes. A second download, if the click fires one, is left in the
    run's download folder, which the demo removes when it ends."""
    link = window.get_by_role("link", name="Download document", exact=True)
    try:
        with page.expect_download(timeout=wait.LOAD_TIMEOUT_MS) as info:
            guard.act("download_attachment", window, link)
        download = info.value
        try:
            data = Path(download.path()).read_bytes()
        finally:
            download.delete()
        return download.suggested_filename, data
    except (PlaywrightError, OSError):
        raise UnexpectedScreen("PDF did not download") from None


def mark_solved(
    guard: ActionGuard,
    window: Locator,
    agent: str,
    *,
    log: RunLog | None = None,
    note_id: str | None = None,
    step: str = "W5",
) -> None:
    """Step 9 / W5: Send Email unticked and checked right before Solved (an
    event in `log` under `step`: Agent 3's V4 passes its own); read back
    "Solved by <agent>" and Solved disabled."""
    untick_send_email(guard, window)
    check_send_email(window, log, note_id, step, log_may_fail=True)
    solved = window.get_by_role("button", name="Solved", exact=True)
    guard.act("mark_solved", window, solved)
    if not _reads(window, "Status:", f"Solved by {agent}"):
        raise PartialWrite("Solved did not read back")
    try:
        if solved.is_enabled():
            raise PartialWrite("Solved did not read back")
    except PlaywrightError:
        raise PartialWrite("Solved did not read back") from None


def find_note_again(
    guard: ActionGuard, page: Page, base_url: str, note_id: str
) -> Locator:
    """SPEC.md -> Finding a Note again: reload, Note Pool under All Pools and
    All, search the Note ID (fill, then Refresh), the row whose ID cell equals
    it, opened."""
    driver.go_home(page, base_url)
    panel = driver.open_note_pool(guard, page)
    leave_menu(guard, page)
    driver._set_filter(guard, panel, "set_pool_filter", driver.POOL_FILTER, ALL_POOLS)
    driver._set_filter(
        guard, panel, "set_locked_filter", driver.LOCK_FILTER, ALL_LOCKED
    )
    search = panel.get_by_role("textbox", name="Search/filter", exact=True)
    guard.act("search_note_pool", panel, search, note_id)
    try:
        before = driver._first_row(panel)
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool list not readable") from None
    refresh = panel.get_by_role("button", name="Refresh", exact=True)
    wait.retry_opening(guard, "refresh_note_pool", panel, refresh)
    driver.wait_for_list(panel, before)
    listing = driver.read_note_pool(guard, panel)
    if [row.note_id for row in listing.rows].count(note_id) != 1:
        raise UnexpectedScreen("Note not found again")
    return open_note(guard, page, panel, note_id)


# Link to Project (row 13; its window seen live on 28 Oct 2026)

CHOOSE_PROJECT = "Choose Project"


def choose_project_window(page: Page) -> Locator:
    """Live S8 (28 Oct 2026): "Link to Project" opens a floating window with
    heading "Choose Project" and textboxes "Search/filter", "After..." and
    "Before..."; its results show only after a search. The heading shows
    before the boxes, and the Note Pool panel has a "Search/filter" too, so
    the window is anchored on "After...", which only it has (live probe,
    12:28: heading + any Search/filter matched an ancestor of both)."""
    return _innermost(
        page,
        page.get_by_role("heading", name=CHOOSE_PROJECT, exact=True),
        page.get_by_role("textbox", name="After...", exact=True),
    )


def _still_open(picker: Locator, page: Page, step: str, snapshots: bool) -> None:
    """After each sub-step: Choose Project is still there (else stop), and,
    in the probe, a snapshot named for the sub-step."""
    if snapshots:
        save_snapshot(page, f"probe-link-{step}")
    try:
        open_now = picker.count() == 1
    except PlaywrightError:
        open_now = False
    if not open_now:
        raise UnexpectedScreen("Choose Project not open")


def _pln_cell(picker: Locator, pln: str) -> Locator:
    """Row 20: the one result cell named exactly the pln (up to 60 s for the
    results). Never the row: its name holds the Site Address, which could
    contain "Close" (M4 gate: no link, button or text fallback)."""
    cell = picker.get_by_role("cell", name=pln, exact=True)
    if not _shows(cell.first, wait.LINK_TIMEOUT_MS):
        raise UnexpectedScreen("project not listed in Choose Project")
    try:
        listed = cell.visible.count()
    except PlaywrightError:
        raise UnexpectedScreen("Choose Project results not readable") from None
    if listed != 1:
        raise UnexpectedScreen("project not listed once in Choose Project")
    return cell


def _plns_listed(picker: Locator) -> Locator:
    return picker.get_by_role("cell", name=driver.PROJECT_BUTTON).visible


def _old_cell(picker: Locator) -> ElementHandle | None:
    """A cell of the list on show before the search runs; None: no list yet."""
    plns = _plns_listed(picker)
    try:
        if plns.count() == 0:
            return None
        return plns.first.element_handle(timeout=wait.POLL_MS)
    except PlaywrightError:  # drawn again just now
        return None


def _settled_cell(picker: Locator, pln: str, old: ElementHandle | None) -> Locator:
    """_pln_cell once the list is the search's own and has stayed: `old`, a
    cell of the list from before Enter, is gone, every pln shown holds the
    searched one, and the very same cell is still on the page, on
    LINK_SETTLE_READS reads in a row within LINK_TIMEOUT_MS.

    Choose Project opens on the newest projects and keeps that list after
    Enter until the search's result replaces it, so a new project is on both
    (issues 289, 345 and 346): a cell of the old list is gone by the click. A
    list that never gets there goes on to the guard as it is. Reads only."""
    # Shown on any list yet; exactly once is checked on the settled one.
    cell = picker.get_by_role("cell", name=pln, exact=True)
    if not _shows(cell.first, wait.LINK_TIMEOUT_MS):
        raise UnexpectedScreen("project not listed in Choose Project")
    plns = _plns_listed(picker)
    held: ElementHandle | None = None
    reads = 0

    def stayed() -> bool:
        nonlocal held, reads
        # is_visible: False once the element has left the page:
        # https://playwright.dev/python/docs/api/class-elementhandle#element-handle-is-visible
        searched = (old is None or not old.is_visible()) and all(
            pln in text for text in plns.all_inner_texts()
        )
        if searched and held is not None and held.is_visible():
            reads += 1
        else:
            held, reads = None, 0
            if searched:
                held = cell.element_handle(timeout=wait.POLL_MS)
                reads = 1
        return reads >= wait.LINK_SETTLE_READS

    wait.until(wait.within(picker.page, wait.LINK_TIMEOUT_MS), stayed)
    return _pln_cell(picker, pln)


def _search_choose_project(
    guard: ActionGuard,
    page: Page,
    window: Locator,
    pln: str,
    snapshots: bool,
    log: RunLog | None = None,
    note_id: str | None = None,
    step: str = "W4",
) -> tuple[Locator, ElementHandle | None]:
    """Send Email unticked and checked (an event in `log` under `step`),
    Link to Project, then in Choose Project (up to 60 s to load): fill its
    own Search/filter with the pln and run the search. Only reads and
    opens: nothing is linked until a result is selected. Returns the window
    and a cell of the list it showed before the search (_old_cell)."""
    untick_send_email(guard, window)
    check_send_email(window, log, note_id, step, log_may_fail=True)
    link = window.get_by_role("button", name="Link to Project", exact=True)
    guard.act("link_to_project", window, link)
    picker = choose_project_window(page)
    if not _shows(picker, wait.LINK_TIMEOUT_MS):
        if snapshots:  # --probe-link only: the booker never writes page text
            save_snapshot(page, "S8-link-opened")
        raise UnexpectedScreen("Link to Project search did not show")
    _still_open(picker, page, "1-opened", snapshots)
    search = picker.get_by_role("textbox", name="Search/filter", exact=True)
    guard.act("link_search_project", picker, search, pln)
    _still_open(picker, page, "2-filled", snapshots)
    old = _old_cell(picker)
    guard.act("submit_link_search", picker, search, "Enter")  # Joey, 28 Oct
    _still_open(picker, page, "3-searched", snapshots)
    return picker, old


def probe_link(guard: ActionGuard, page: Page, window: Locator, pln: str) -> None:
    """--probe-link: open Choose Project, search the pln, snapshot each
    sub-step and the results (demo-probe-link-*.yml), select nothing; stops
    with UnexpectedScreen if the window closes or the pln isn't listed. The
    demo then abandons the window by closing the browser."""
    picker, _ = _search_choose_project(guard, page, window, pln, snapshots=True)
    listed = _shows(picker.get_by_text(pln, exact=True).first, wait.LINK_TIMEOUT_MS)
    save_snapshot(page, "probe-link-results")
    if not listed:
        raise UnexpectedScreen("project not listed in Choose Project")


def link_project(
    guard: ActionGuard,
    page: Page,
    window: Locator,
    pln: str,
    *,
    log: RunLog | None = None,
    note_id: str | None = None,
    step: str = "W4",
) -> None:
    """Step 8 / W4: Send Email unticked and checked, Link to Project ->
    Choose Project: search the pln (Enter), Send Email checked again (it
    ticks itself whenever a Note window opens, row 02), then the pln cell,
    once; read back the Note's project button and a Status that still starts
    "Pending" (live it reads "Pending by <user>"). Another pln on the button
    is a wrong project: AccuracyBreach (docs/specs/spec.md §6). Each check
    is an `email_notification_unticked` event in `log` under `step` (Agent
    3's V4 passes its own)."""
    picker, old = _search_choose_project(
        guard, page, window, pln, snapshots=False, log=log, note_id=note_id, step=step
    )
    cell = _settled_cell(picker, pln, old)
    # Right before the committing select.
    check_send_email(window, log, note_id, step, log_may_fail=True)
    guard.act("link_select_project", picker, cell)
    project = window.get_by_role("button", name=driver.PROJECT_BUTTON)
    if not _shows(project.first, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("project link did not read back")
    try:
        shown = [name.strip() for name in project.all_inner_texts()]
    except PlaywrightError:
        raise PartialWrite("project link did not read back") from None
    if shown != [pln]:
        raise AccuracyBreach("Note linked to another project", field="project")
    if not read_status(window).startswith("Pending"):
        raise PartialWrite("Note status not Pending after linking")


def _solved_log_line(window: Locator, before: int) -> bool:
    """One more log line than `before`, the newest "Status changed: ..."
    from Pending to Solved (row 14)."""
    lines = driver._log_lines(window)
    if lines.count() != before + 1:
        return False
    newest = lines.first
    said = " ".join(newest.locator("em").inner_text().split())
    states = [" ".join(s.split()) for s in newest.locator("strong").all_inner_texts()]
    return "Status changed:" in said and states == ["Pending", "Solved"]


def check_solved_log(window: Locator, before: int) -> None:
    """W5's log read-back, polled for up to 15 s; `before` is the line count
    read before Solved."""
    if not wait.until(
        wait.within(window.page), lambda: _solved_log_line(window, before)
    ):
        raise PartialWrite("Solved log line did not read back")


# Projects (rows 06, 07, 16, 25, 26)


def projects_panel(page: Page) -> Locator:
    """Row 26: the panel holding Reset Filter, Search..., All Projects and the
    results list."""
    return _innermost(
        page,
        page.get_by_role("button", name="Reset Filter", exact=True),
        page.get_by_role("textbox", name="Search...", exact=True),
        page.locator("option").filter(has_text=_exact("All Projects")),
        # and the list, as driver.note_pool_panel: the filters alone are a
        # smaller block that doesn't hold the results.
        page.locator("table").or_(page.get_by_text(PROJECTS_NO_RECORD, exact=True)),
    )


def open_projects(guard: ActionGuard, page: Page) -> Locator:
    """Project menu -> Projects, as driver.open_note_pool does Note Pool."""
    menu = driver._project_menu(page)
    item = driver._open_menu_item(guard, page, "Projects")
    if item is None:
        raise UnexpectedScreen("Projects menu item did not show")
    guard.act("open_projects_subtab", menu, item)
    leave_menu(guard, page)
    panel = projects_panel(page)
    if not _shows(panel, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("Projects panel did not show")
    return panel


def _table(container: Locator) -> list[dict[str, str]]:
    headers = [h.strip() for h in container.locator("thead th").all_inner_texts()]
    rows = []
    for row in container.locator("tbody tr").all():
        cells = [c.strip() for c in row.locator("td").all_inner_texts()]
        if len(cells) != len(headers):
            raise UnexpectedScreen("Projects row not recognised")
        rows.append(dict(zip(headers, cells, strict=True)))
    return rows


# Each Projects filter select, by the default option only it holds (row 26:
# they have no name), and its field identifier.
PROJECT_FILTERS = {
    "All Projects": "status",
    "All Eng Types": "eng_type",
    "All Sales Types": "sales_type",
}


def _check_project_filters(panel: Locator) -> None:
    """Every Projects filter at its default, so none hides the project (a
    Status other than All Projects could hide a Cancelled one). Read only:
    the agent never changes them.

    Live S5 (28 Oct 2026, 14:06): the labels and controls share one block,
    so a label can't scope its control. Each select is found by its default
    option; every textbox but the search box (Company "Select...", the two
    dates) must be empty."""
    page = panel.page
    try:
        for default, field in PROJECT_FILTERS.items():
            option = page.locator("option").filter(has_text=_exact(default))
            select = panel.locator("select").filter(has=option)
            if select.count() != 1:
                raise UnexpectedScreen("Projects filter not found once", field=field)
            if _chosen(select) != default:
                raise UnexpectedScreen(
                    "Projects filter not at its default", field=field
                )
        search = panel.get_by_role("textbox", name="Search...", exact=True)
        for box in panel.get_by_role("textbox").all():
            if box.and_(search).count() == 0 and box.input_value():
                raise UnexpectedScreen("Projects text filter not empty")
    except PlaywrightError:
        raise UnexpectedScreen("Projects filters not readable") from None


def _project_list(panel: Locator) -> ListState | None:
    """The list as a hashable state: ("none",) for "No record found.",
    ("rows", row texts, pages) for rows under a recognised footer, None while
    it reloads (a loading row, no footer, a re-render under the read). Three
    reads whatever the row count (one per row took 8 s on 50 rows, test site,
    12 Nov 2026); _table parses the settled result."""
    try:
        if panel.get_by_text(PROJECTS_NO_RECORD, exact=True).visible.count():
            return ("none",) if panel.locator("tbody tr").count() == 0 else None
        footer = panel.get_by_text(driver.FOOTER).visible
        if footer.count() != 1:
            return None
        match = driver.FOOTER.match((footer.text_content() or "").strip())
        if match is None:
            return None
        headers = panel.locator("thead th").count()
        rows = tuple(
            " ".join(text.split())
            for text in panel.locator("tbody tr").all_inner_texts()
        )
        # A loading row (one wide cell) is not a row of the table.
        if panel.locator("tbody tr td").count() != len(rows) * headers:
            return None
    except PlaywrightError:
        return None
    return ("rows", rows, int(match.group(2)))


def search_projects(
    guard: ActionGuard, page: Page, panel: Locator, internal_no: str
) -> list[dict[str, str]]:
    """The demo's search: search_project_rows, a second results page counted
    as ambiguous."""
    rows, pages = search_project_rows(guard, page, panel, internal_no)
    if pages > 1:
        raise WriteNotStarted("project ambiguous", reason="PROJECT_AMBIGUOUS")
    return rows


def search_project_rows(
    guard: ActionGuard, page: Page, panel: Locator, internal_no: str
) -> tuple[list[dict[str, str]], int]:
    """Step 5: fill Search... with the internal number, press Enter (Joey,
    28 Oct 2026), then wait up to 60 s for the list to settle on its result.

    Ways the search could miss a project that exists, and what this does:
    the old list (or a stale "No record found.") is still showing -> only a
    list that differs from it, or whose rows all hold the number, counts; a
    loading row or a re-render mid-read -> read again; a slow load -> 60 s,
    not 15; a hit on a field not shown -> any settled list counts, and
    match_project picks the row; the same row twice -> match_project counts
    projects, not rows; a filter left set -> refused before searching. A
    settled list is the same in two reads in a row. Returns page 1's rows
    and the number of results pages.

    A reload keeps the search text and its result (test site, 12 Nov 2026),
    and the same text again runs no search. So the list is read settled
    first, and a "No record found." showing then (the previous Note's, or
    this number's own) is cleared by an empty search, which lists every
    project, before this Note's search: a not-found is then always new."""
    _check_project_filters(panel)
    search = panel.get_by_role("textbox", name="Search...", exact=True)
    before = _settled_list(panel, lambda state: True, _search_deadline(page))
    if before == ("none",):
        guard.act("search_project", panel, search, "")
        guard.act("submit_project_search", panel, search, "Enter")
        before = _settled_list(
            panel, lambda state: state[0] == "rows", _search_deadline(page)
        )
    guard.act("search_project", panel, search, internal_no)
    guard.act("submit_project_search", panel, search, "Enter")
    wanted = internal_no.lower()

    def result(state: ListState) -> bool:
        holds_it = state[0] == "rows" and all(wanted in row.lower() for row in state[1])
        return state != before or holds_it

    deadline = _search_deadline(page)
    while True:
        state = _settled_list(panel, result, deadline)
        if state[0] == "none":
            return [], 1
        # The settled rows, parsed and read again unchanged (a re-render
        # between the reads is read again).
        try:
            rows = _table(panel)
        except (PlaywrightError, UnexpectedScreen):
            rows = None
        if rows is not None and len(rows) == len(state[1]):
            if _project_list(panel) == state:
                return rows, state[2]


def _search_deadline(page: Page) -> wait.Deadline:
    return wait.within(page, wait.SEARCH_TIMEOUT_MS)


def _settled_list(
    panel: Locator,
    counts: Callable[[ListState], bool],
    deadline: wait.Deadline,
) -> ListState:
    """The list once two reads in a row are equal and `counts` takes it,
    before `deadline`; else UnexpectedScreen."""
    state = wait.settled(deadline, lambda: _project_list(panel), counts)
    if state is None:
        raise UnexpectedScreen("project search did not finish")
    return state


def project_window(page: Page, pln: str) -> Locator:
    heading = page.get_by_role("heading", name=re.compile(rf"^{re.escape(pln)} "))
    create = page.get_by_role("button", name="Create New Task", exact=True)
    return _innermost(page, heading, create)


def open_project(guard: ActionGuard, page: Page, panel: Locator, pln: str) -> Locator:
    link = panel.get_by_role("link", name=pln, exact=True)
    wait.retry_opening(guard, "open_project", panel, link)
    window = project_window(page, pln)
    if not _shows(window, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("project window did not open")
    return window


def client_internal_no(window: Locator) -> str:
    return _labelled(window, "Client Internal No.:")


task_rows = driver.task_rows


# Create New Task (rows 08-10)


def task_form(page: Page) -> Locator:
    return _innermost(
        page,
        page.get_by_role("heading", name="Create New Task", exact=True),
        page.get_by_role("button", name="Submit", exact=True),
    )


def open_task_form(guard: ActionGuard, page: Page, project: Locator) -> Locator:
    create = project.get_by_role("button", name="Create New Task", exact=True)
    guard.act("open_create_new_task", project, create)
    form = task_form(page)
    if not _shows(form, wait.LOAD_TIMEOUT_MS):
        raise WriteNotStarted("Create New Task did not open")
    return form


def creator_option(select: Locator, creator: str) -> str:
    """The Creator option to choose, read before anything is selected
    (task 9.14; advisor, 26 Nov 2026): the one option whose text, surrounding
    whitespace stripped, equals `creator` stripped, case-sensitive; returned
    as the page shows it (the guard selects only an option's exact text).
    None or more than one -> WriteNotStarted CREATOR_UNKNOWN: no near match,
    no repair of a repeated label."""
    if select.count() != 1:
        raise UnexpectedScreen("Creator select not found once")
    try:
        texts = select.locator("option").all_text_contents()
    except PlaywrightError:
        raise UnexpectedScreen("Creator options not readable") from None
    wanted = creator.strip()
    found = [text for text in texts if text.strip() == wanted]
    if len(found) != 1:
        raise WriteNotStarted(
            "creator not an option",
            reason=SkipReason.CREATOR_UNKNOWN.value,
            step="W1",
        )
    return found[0]


def fill_task_form(
    guard: ActionGuard,
    form: Locator,
    po_number: str,
    body: str,
    file_name: str,
    data: bytes,
    *,
    creator: str,
    filed_as: Sequence[str] | None = None,
    name: str = COMPACTION_TEST,
    look_first: bool = False,
) -> None:
    """Step 6 up to Submit: Creator (the Proceed's, an option read first:
    `creator_option`), the task's own checkbox (`name`), PO Number, the PDF
    to Documents from memory (the admin's block: the task's own Client
    Documents; decisions, 12 Nov 2026), Note = the email body; then every
    read-back. `filed_as`: the names the Documents block may show the PDF as
    (the Proceed's `document_names`; None: `file_name` only). `look_first`:
    each control not there once is WriteNotStarted naming it, before the
    guard is asked, so a form that differs is not a guard refusal."""

    def there_once(**controls: Locator) -> None:
        for field, control in controls.items() if look_first else ():
            try:  # none within the load wait, or two, raises
                control.wait_for(state="attached", timeout=wait.LOAD_TIMEOUT_MS)
            except PlaywrightError:
                raise WriteNotStarted(
                    "task form not as expected", field=field
                ) from None

    select = _field(form, "Creator", "select")
    tick = form.get_by_role("checkbox", name=f"- {name}", exact=True)
    there_once(creator=select, task=tick)
    guard.act("set_creator", form, select, creator_option(select, creator))
    guard.act(TICK_ACTIONS[name], form, tick)
    po_box = _field(form, "PO Number", "input")
    if not _shows(po_box, wait.LOAD_TIMEOUT_MS):
        raise WriteNotStarted(
            "the task's form did not open", field="po_number" if look_first else None
        )
    upload = _field(form, "Documents", 'input[type="file"]')
    note = _field(form, "Note", "textarea")
    there_once(documents=upload, note=note)
    guard.act("set_po_number", form, po_box, po_number)
    payload: FilePayload = {
        "name": file_name,
        "mimeType": "application/pdf",
        "buffer": data,
    }
    guard.act("upload_document", form, upload, payload)
    guard.act("set_task_note", form, note, body)
    check_task_form(
        form, po_number, body, file_name, creator=creator, filed_as=filed_as, name=name
    )


def check_task_form(
    form: Locator,
    po_number: str,
    body: str,
    file_name: str,
    *,
    creator: str,
    filed_as: Sequence[str] | None = None,
    name: str = COMPACTION_TEST,
) -> None:
    """Row 09 read-back before Submit; any mismatch -> WriteNotStarted.
    The one ticked checkbox is `- <name>`.
    The Documents block shows the PDF as exactly one of `filed_as` (None:
    `file_name`)."""
    documents = _container(form, "Documents", 'input[type="file"]')
    names = tuple(filed_as) if filed_as else (file_name,)
    shown = documents.get_by_text(names[0], exact=True)
    for filed in names[1:]:
        shown = shown.or_(documents.get_by_text(filed, exact=True))
    if not _shows(shown, wait.LOAD_TIMEOUT_MS):
        raise WriteNotStarted("task form not as expected", field="documents")
    # No file row (a header row is not one); not found once is not empty.
    po_docs = _container(form, "PO Documents", 'input[type="file"]')
    try:
        checks = {
            "creator": _chosen(_field(form, "Creator", "select")) == creator,
            "ticked": form.get_by_role("checkbox", checked=True).count() == 1
            and form.get_by_role("checkbox", name=f"- {name}", exact=True).is_checked(),
            "task_client": "Same as Project"
            in _container(form, "Task Client", "button").inner_text(),
            "task_name": form.get_by_role(
                "textbox", name="Task Name", exact=True
            ).input_value()
            == "",
            "po_number": _field(form, "PO Number", "input").input_value() == po_number,
            "documents": documents.locator("tr").count() == 1,
            "po_documents": po_docs.count() == 1 and po_docs.locator("td").count() == 0,
            "note": _field(form, "Note", "textarea").input_value() == body,
            "sale_office": _chosen(_field(form, "Sale Office", "select")) == OFFICE,
            "po_contact": _chosen(_field(form, "PO Contact", "select")) == NOT_CHOSEN,
            "delivery_office": _chosen(_field(form, "Delivery Office", "select"))
            == NOT_CHOSEN,
        }
    except PlaywrightError:
        raise WriteNotStarted("task form not readable") from None
    for field, ok in checks.items():
        if not ok:
            raise WriteNotStarted("task form not as expected", field=field)


def submit_task(guard: ActionGuard, form: Locator) -> None:
    guard.act(
        "submit_task", form, form.get_by_role("button", name="Submit", exact=True)
    )


def wait_new_task(form: Locator, project: Locator, before: set[str]) -> str:
    """Row 10: the form closes, then exactly one new Compaction Test task
    shows, with Status New Project or Inspection Analysis.

    Live S6 (28 Oct 2026, 17:15): MySys adds the new task's header row before
    its details row, and the Status cell can fill in later still. A read in
    between is not an answer: the table is read again until the new task is
    whole or 15 s have passed; only then does the last problem stop the run."""
    if not _gone(form):
        raise PartialWrite("Create New Task did not close")
    found: list[str] = []
    problem: list[PartialWrite | UnexpectedScreen] = []

    def read() -> bool:
        try:
            tasks = task_table.compaction_tasks(task_rows(project))
            task_id = task_table.new_task(before, tasks)
            if tasks[task_id] not in NEW_TASK_STATUSES[COMPACTION_TEST]:
                raise PartialWrite(
                    "new task status not as expected", reason="TASK_STATUS"
                )
        except (PartialWrite, UnexpectedScreen) as error:
            problem[:] = [error]
            return False
        found.append(task_id)
        return True

    if not wait.until(wait.within(project.page), read):
        raise problem[0]
    return found[0]


# W2: the new task and its read-back (rows 10, 19)


def new_task_after_submit(
    form: Locator, project: Locator, before: set[str], *, name: str = COMPACTION_TEST
) -> str:
    """Row 10: the form closes, then the settled task table (as at step 10)
    shows exactly one number of a task called `name` not in `before`, with one
    of its new Statuses (NEW_TASK_STATUSES), within 15 s (one settled read may add up
    to its own 15 s). None, more than one (rows that arrived after step 10's
    wait, decisions 4 Nov 2026) or the form still open -> PartialWrite."""
    if not _gone(form):
        raise PartialWrite("Create New Task did not close")
    found: list[str] = []
    problem = "NO_NEW_TASK"

    def read() -> bool:
        nonlocal problem
        try:
            tasks = driver.settled_tasks(project, name)
        except UnexpectedScreen:
            return False
        new = [task for task in tasks if task not in before]
        if len(new) > 1:
            raise PartialWrite("more than one new task", reason="NO_NEW_TASK")
        if len(new) == 1:
            if tasks[new[0]] in NEW_TASK_STATUSES[name]:
                found.append(new[0])
                return True
            problem = "TASK_STATUS"  # the Status cell can fill in later
        return False

    if not wait.until(wait.within(project.page), read):
        raise PartialWrite("new task not found", reason=problem)
    return found[0]


def _details_row(
    project: Locator, task_no: str, name: str = COMPACTION_TEST
) -> Locator:
    """The row right after the task's own header row: anchored on the task
    number, never on a value older tasks share."""
    header = _task_header(project, task_no, name)
    if header.count() != 1:
        raise UnexpectedScreen("task row not found once")
    return header.locator("xpath=following-sibling::tr[1]")


def check_new_task_row(
    project: Locator,
    task_no: str,
    agent: str,
    *,
    creator: str,
    name: str = COMPACTION_TEST,
) -> Locator:
    """Row 10: the new task's details row shows Lodged By the agent and Task
    Creator the Proceed's creator (the first two columns); returns that row."""
    details = _details_row(project, task_no, name)
    try:
        cells = [c.strip() for c in details.locator("td").all_inner_texts()]
    except PlaywrightError:
        raise UnexpectedScreen("task row not readable") from None
    if len(cells) < 3:
        raise UnexpectedScreen("task row not recognised")
    if cells[0] != agent:
        raise AccuracyBreach("new task not as booked", field="lodged_by")
    if cells[1] != creator:
        raise AccuracyBreach("new task not as booked", field="task_creator")
    return details


def _section(window: Locator, heading: Locator, content: Locator) -> Locator:
    """The innermost visible element in `window` holding `heading` and
    `content` (both page-level locators)."""
    found = window.page.locator("*").filter(has=heading).filter(has=content)
    return window.locator("*").and_(found.filter(has_not=found)).visible


def _bold(page: Page, label: str) -> Locator:
    return page.locator("strong").filter(has_text=driver._label_pattern(label))


def task_detail_window(
    page: Page, task_no: str, name: str = COMPACTION_TEST
) -> Locator:
    """Row 19: the project window showing the task: its heading `TSK_<n> `
    and its section `tsk_<n> [<name>]`, for this number only."""
    number = task_no.removeprefix("tsk_")
    return _innermost(
        page,
        page.get_by_role("heading", name=re.compile(rf"^TSK_{number} ")),
        page.get_by_role("heading", name=f"{task_no} [{name}]", exact=True),
    )


def open_task_detail(
    guard: ActionGuard, project: Locator, details: Locator, *, creator: str
) -> None:
    """The Task Creator cell (`creator`) of the new task's details row (never
    its header row, which holds Cancel and Hold)."""
    cell = details.get_by_role("cell", name=creator, exact=True)
    guard.act("open_new_task_detail", project, cell)


def check_task_detail(
    page: Page,
    task_no: str,
    po_number: str,
    body: str,
    agent: str,
    *,
    creator: str,
    name: str = COMPACTION_TEST,
) -> Locator:
    """Row 19: the screen must name the new task, else PartialWrite; then
    PO Number, Lodged By and Notes in its `tsk_<n> [<name>]`
    section and Task Creator in the Client section. Nothing here is
    clicked. Returns the window."""
    window = task_detail_window(page, task_no, name)
    if not _shows(window, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("task detail not as mapped")
    task = _section(
        window,
        page.get_by_role("heading", name=f"{task_no} [{name}]", exact=True),
        _bold(page, "PO Number:"),
    )
    client = _section(
        window,
        page.get_by_role("heading", name="Client", exact=True),
        _bold(page, "Task Creator:"),
    )
    values = {
        "po_number": (_labelled(task, "PO Number:"), po_number),
        "lodged_by": (_labelled(task, "Lodged By:"), agent),
        "notes": (_labelled(task, "Notes"), " ".join(body.split())),
        "task_creator": (_labelled(client, "Task Creator:"), creator),
    }
    for field, (read, wanted) in values.items():
        if read != wanted:
            raise AccuracyBreach("task detail not as booked", field=field)
    return window


def _texts(locator: Locator) -> tuple[str, ...]:
    return tuple(" ".join(text.split()) for text in locator.all_inner_texts())


# A file's text: the row's file (on live an <a> with no href, so it has no
# link role; issue 298), never its download link (an href and no text).
_NAMED = re.compile(r"\S")
_ANY_HEADING = "*[self::h1 or self::h2 or self::h3 or self::h4 or self::h5 or self::h6]"


# One read of a `<document_type> (<n>)` block: the headings like the
# pattern, those of exactly `(1)`, and the files' texts.
type DocumentsRead = tuple[int, int, tuple[str, ...]]


def documents_block(
    page: Page, window: Locator, document_type: str
) -> Callable[[], DocumentsRead | None]:
    """Row 19 (and row 37, a Variation's detail): one read, no click, of
    `window`'s own `document_type` block as live lays it out (a page Joey
    saved on 9 Dec 2026, issue 298): the Client, Certified and Internal
    Documents blocks are siblings in one container, each a heading
    `<document_type> (<n>)` in its bar, followed by its own table. A read
    counts the headings like the pattern in `window` and those reading
    exactly `(1)`; with exactly one such heading, the files are the texts
    of the `<a>` elements with text in the first table after it, and only
    if that table's nearest heading before it is this block's (never the
    next block's table). None when not readable now; `one_document` says
    whether a read shows the PDF once."""
    if "'" in document_type:
        raise ValueError("a document type with a quote can't be located")
    pattern = re.compile(rf"^{re.escape(document_type)} \(\d+\)$")
    headings = window.get_by_role("heading", name=pattern)
    ones = window.get_by_role("heading", name=f"{document_type} (1)", exact=True)
    table = window.locator("table").and_(
        headings.locator(
            f"xpath=following::table[1][preceding::{_ANY_HEADING}[1]"
            f"[starts-with(normalize-space(.), '{document_type} (')]]"
        )
    )
    files = table.locator("a").filter(has_text=_NAMED)

    def read() -> DocumentsRead | None:
        """Both heading counts by accessible name, so a CSS text-transform
        changes nothing."""
        try:
            count = headings.count()
            texts = _texts(files) if count == 1 else ()
            return count, ones.count(), texts
        except PlaywrightError:
            return None

    return read


def one_document(value: DocumentsRead, names: Sequence[str]) -> bool:
    """Exactly one heading like the pattern, reading `(1)`, and exactly one
    file, its text starting with one of `names`. Never "at least one"."""
    headings, ones, links = value
    return (
        headings == ones == 1 and len(links) == 1 and links[0].startswith(tuple(names))
    )


def task_documents_shown(
    page: Page,
    window: Locator,
    file_name: str,
    document_type: str,
    *,
    filed_as: Sequence[str] | None = None,
) -> bool:
    """Row 19: the task detail's own `document_type` block
    (`documents_block`; live 4 Dec 2026, issue 268). True only once two
    reads in a row are equal and show the PDF once (`one_document`, by the
    PDF's file name or one of `filed_as`); else False after
    LOAD_TIMEOUT_MS. Nothing is clicked and it never raises: W2's fallback
    when the project's Documents tab shows nothing (check_project_document;
    decisions, 6 Dec 2026)."""
    read = documents_block(page, window, document_type)
    names = tuple(filed_as) if filed_as else (file_name,)
    try:
        shown = wait.settled(
            wait.within(page), read, lambda value: one_document(value, names)
        )
    except PlaywrightError:  # the page closed while waiting
        return False
    return shown is not None


def back_to_project(
    guard: ActionGuard, page: Page, window: Locator, pln: str
) -> Locator:
    """Chooses "-- Select Task --" in the window's select: the project again."""
    placeholder = page.locator("option").filter(has_text=_exact(driver.SELECT_TASK))
    select = window.locator("select").filter(has=placeholder)
    guard.act("back_to_project", window, select, driver.SELECT_TASK)
    project = project_window(page, pln)
    if not _shows(project, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("project window did not come back")
    return project


# A section of the project's Documents tab is headed by a task or project
# number (row 19), a Variation's by "tsk_<n> Variation" (live 23 Dec 2026).
_SECTION_HEADING = re.compile(r"^(tsk|pln)_\d+( Variation)?$", re.IGNORECASE)


def project_tabs_window(page: Page, pln: str) -> Locator:
    """The project window on any of its tabs: Create New Task shows on the
    Tasks tab only (seam 2, 4 Nov 2026), so the Documents tab is found by the
    heading and the Tasks button."""
    heading = page.get_by_role("heading", name=re.compile(rf"^{re.escape(pln)} "))
    tasks = page.get_by_role("button", name="Tasks", exact=True)
    return _innermost(page, heading, tasks)


def check_project_document(
    guard: ActionGuard,
    page: Page,
    pln: str,
    task_no: str,
    file_name: str,
    document_type: str,
    *,
    filed_as: Sequence[str] | None = None,
    task_documents: bool = False,
    name: str = COMPACTION_TEST,
) -> bool:
    """Row 19: the project's Documents tab, the section headed by the new
    task number (older tasks have their own copies): exactly one row, Type
    `document_type` (the profile's: Client Documents on both sites, the
    Documents block's Type; decisions, 12 Nov 2026), File starting with the
    PDF's file name, or with one of `filed_as` when given (the Proceed's
    `document_names`, task 9.14). The rows count once settled (issue
    256). No section -> PartialWrite; "No Document Found" or any other row
    -> AccuracyBreach. One pass path besides (issue 268; decisions, 6 Dec
    2026): with `task_documents` (the task's own block showed the one row,
    task_documents_shown), a tab that showed no row and "No Document Found"
    in the task's section and under every section heading, and no row
    anywhere in the window, on every read that counted (MySys's server
    error on the tab) passes. A breach of
    `documents` names in its `reason` the part that did not pass.
    Then the Tasks button, back to the task table for W3; returns True
    only when W2 passed on that pass path (the booker's INFO line)."""
    window = project_tabs_window(page, pln)
    documents = window.get_by_role("button", name="Documents", exact=True)
    guard.act("open_project_documents", window, documents)
    none = page.get_by_text("No Document Found", exact=True)
    section = _section(
        window,
        page.get_by_role("heading", name=task_no, exact=True),
        page.locator("table").or_(none),
    )
    if not _shows(section, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("project documents not as mapped")
    # The tab's sections come after its button. The card on the window's left,
    # on every tab, is headed by the project's number too: counted with them,
    # the fallback never passed on live (issue 357, 23 Dec 2026).
    section_headings = window.get_by_role("heading", name=_SECTION_HEADING).and_(
        documents.locator("xpath=following::*")
    )
    any_row = window.locator("tr").filter(has=page.locator("td")).visible
    readable = False
    tab_empty = True  # every read that counted: the issue 268 shape

    def read() -> tuple[tuple[str, ...], ...] | None:
        """The section's rows; None while it is not the task's own section
        (one task or project heading: until the task's rows render, the
        innermost match is the container of every section) or not readable."""
        nonlocal readable, tab_empty
        try:
            if section.get_by_role("heading", name=_SECTION_HEADING).count() != 1:
                return None
            rows = section.locator("tr").filter(has=page.locator("td")).all()
            read_rows = tuple(
                tuple(c.strip() for c in row.locator("td").all_inner_texts())
                for row in rows
            )
            headings = section_headings.count()
            empty = (
                not read_rows
                and any_row.count() == 0
                and section.get_by_text("No Document Found", exact=True).count() == 1
                and window.get_by_text("No Document Found", exact=True).visible.count()
                == headings
            )
        except PlaywrightError:
            return None
        readable = True
        tab_empty = tab_empty and empty
        return read_rows

    # Live 3 Dec 2026 (issue 256): read once, the tab showed the section
    # before its one row. Exactly one row, the same on two reads in a row,
    # within LOAD_TIMEOUT_MS; none or several -> AccuracyBreach, never
    # readable as the task's own section -> UnexpectedScreen.
    settled = wait.settled(wait.within(page), read, lambda rows: len(rows) == 1)
    if settled is None:
        if not readable:
            raise UnexpectedScreen("project documents not readable")
        # Live 4 Dec 2026 (issue 268): the tab failed server-side and showed
        # "No Document Found" everywhere; the task's own block showed the
        # one row. Only that shape and that block pass; never "at least one".
        failed = [
            part
            for part, passed in (
                ("DOCUMENTS_TAB", tab_empty),
                ("TASK_BLOCK", task_documents),
            )
            if not passed
        ]
        if failed:
            raise AccuracyBreach(
                "document not as booked", field="documents", reason="_AND_".join(failed)
            )
        fallback = True
    else:
        fallback = False
        (cells,) = settled
        if len(cells) < 3 or cells[1] != document_type:
            raise AccuracyBreach("document not as booked", field="document_type")
        names = tuple(filed_as) if filed_as else (file_name,)
        if not any(cells[2].startswith(filed) for filed in names):
            raise AccuracyBreach("document not as booked", field="document_file")
    tasks = window.get_by_role("button", name="Tasks", exact=True)
    guard.act("open_project_tasks", window, tasks)
    project = project_window(page, pln)
    if not _shows(_task_header(project, task_no, name), wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("task table did not come back")
    return fallback


# Hold (rows 11-12)


def _task_header(
    project: Locator, task_id: str, name: str = COMPACTION_TEST
) -> Locator:
    text = project.page.get_by_text(f"({task_id}) | {name}", exact=True)
    return project.get_by_role("row").filter(has=text)


def hold_dialog(page: Page, task_id: str) -> Locator:
    return _innermost(
        page,
        page.get_by_role("heading", name=f"Hold Task: {task_id}", exact=True),
        page.get_by_role("textbox", name="Note", exact=True),
    )


def open_hold(
    guard: ActionGuard,
    page: Page,
    project: Locator,
    task_id: str,
    name: str = COMPACTION_TEST,
) -> Locator:
    """The new task's own Hold (exact name: never Un-Hold); `name` is the
    task's."""
    header = _task_header(project, task_id, name)
    hold = header.get_by_role("button", name="Hold", exact=True)
    guard.act("open_hold", project, hold)
    dialog = hold_dialog(page, task_id)
    if not _shows(dialog, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("Hold Task did not open")
    return dialog


def _related_rows_read(dialog: Locator) -> bool:
    """Related Tasks (row 11): the "There are N related jobs" text is the
    only one on the page and inside `dialog`, and the dialog's table holds N
    row checkboxes plus Select-all (hidden ones too), so no related job is
    paged out, still loading or outside the ticked-box read. No such text
    (row 11 always shows it): the ticked-box count alone applies."""
    stated = dialog.page.get_by_text(RELATED_JOBS).visible
    if stated.count() == 0:
        return True
    if stated.count() != 1 or dialog.get_by_text(RELATED_JOBS).count() != 1:
        return False
    match = RELATED_JOBS.search(stated.inner_text().strip())
    if match is None:
        return False
    table = dialog.get_by_role("table")
    boxes = table.get_by_role("checkbox", include_hidden=True).count()
    return boxes == int(match.group(1)) + 1


def fill_hold(guard: ActionGuard, dialog: Locator) -> None:
    """Types the hold note and touches no checkbox; then reads every check
    (row 11): only the reminder ticked, hidden boxes counted too (a Related
    Tasks row the table hides would still be held with it), so every Related
    Tasks box, Select-all, Reset turn around time and "at this date" are
    unticked; every related job read (`_related_rows_read`); the reminder
    with 0 days; the note exact."""
    note = dialog.get_by_role("textbox", name="Note", exact=True)
    guard.act("set_hold_note", dialog, note, HOLD_NOTE)
    try:
        checks = {
            "ticked": dialog.get_by_role(
                "checkbox", checked=True, include_hidden=True
            ).count()
            == 1,
            "related": _related_rows_read(dialog),
            "reminder": dialog.get_by_role(
                "checkbox", name=REMINDER, exact=True
            ).is_checked(),
            "reminder_days": dialog.get_by_role("spinbutton").input_value() == "0",
            "note": note.input_value() == HOLD_NOTE,
        }
    except PlaywrightError:
        raise PartialWrite("Hold dialog not readable") from None
    for name, ok in checks.items():
        if not ok:
            raise PartialWrite("Hold dialog not as expected", field=name)


def confirm_hold(guard: ActionGuard, page: Page, dialog: Locator) -> None:
    """The dialog's own Hold (scoped by its "Hold Task: tsk_..." heading)."""
    guard.act(
        "confirm_hold", dialog, dialog.get_by_role("button", name="Hold", exact=True)
    )
    if not _gone(dialog):
        raise PartialWrite("Hold Task did not close")


def check_on_hold(project: Locator, task_id: str, name: str = COMPACTION_TEST) -> None:
    """Row 12: the row of the task, called `name`, has Un-Hold and its Status
    starts On-hold with the hold note."""
    un_hold = _task_header(project, task_id, name).get_by_role(
        "button", name="Un-Hold", exact=True
    )
    if not _shows(un_hold):
        raise PartialWrite("task not on hold")
    status = task_table.compaction_tasks(task_rows(project), name).get(task_id, "")
    if not status.startswith("On-hold") or HOLD_NOTE not in status:
        raise PartialWrite("task not on hold")


# The hold re-check (decisions, 11 Nov 2026, hold re-check; rows 07, 12)

HoldState = Literal["on_hold", "cancelled", "not_on_hold", "not_found"]


def read_hold(project: Locator, task_id: str, name: str = COMPACTION_TEST) -> HoldState:
    """Read only: the row of the task, called `name`, in the settled task
    table. Status Cancelled
    is "cancelled" (a person's choice); Un-Hold in its own header row and a
    Status starting "On-hold" is "on_hold" (whatever the hold note: a person
    may hold it again by hand); no such task is "not_found"; anything else
    (the 11 Nov live revert: Hold and "New Project") is "not_on_hold".
    Nothing is clicked."""
    status = driver.settled_tasks(project, name).get(task_id)
    if status is None:
        return "not_found"
    if status == task_table.CANCELLED:
        return "cancelled"
    un_hold = _task_header(project, task_id, name).get_by_role(
        "button", name="Un-Hold", exact=True
    )
    try:
        held = un_hold.count() == 1
    except PlaywrightError:
        raise UnexpectedScreen("task row not readable") from None
    return "on_hold" if held and status.startswith("On-hold") else "not_on_hold"
