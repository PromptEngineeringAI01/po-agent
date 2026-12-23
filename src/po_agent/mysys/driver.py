"""Login, navigation and reads on MySys; every page action through guard.py.

Built from docs/screen-map.md v1.2 (rows 01, 26, 27) and SPEC.md -> MySys
screen rules. Read-only here except the guarded clicks, fills and selects.
Waits and reads that fail become a fixed `UnexpectedScreen`, never a
Playwright message (it can quote page text).

Found on the test site in 1.8 (25-27 Oct 2026, observed only):
- After login the page needs a moment before the Project menu responds:
  the driver waits for the network to go quiet first.
- The section tab bar's tabs can't be clicked by Playwright (the page body
  takes the click), so the driver opens the Note Pool from the Project
  menu's own list: a first Project click loads the module, a second one
  opens the list.
- A filter change or Refresh replaces the list's rows and hides the footer
  until the reload is done. The footer's text is "Page 1 of 1(N Items)";
  its inner text has a line break before "(".
"""

import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import (
    Download,
    ElementHandle,
    Locator,
    Page,
    sync_playwright,
)
from playwright.sync_api import Error as PlaywrightError
from pydantic import ValidationError

from po_agent.core.errors import (
    LoginFailed,
    UnexpectedScreen,
    WriteNotStarted,
)
from po_agent.core.models import (
    COMPACTION_TEST,
    BodyRule,
    CreatorRow,
    MySysLookup,
    NewTask,
    NotePoolFilters,
    NotePoolRow,
    OneIframeBody,
    Proceed,
    ProjectRule,
    ProjectTask,
    SearchRow,
    Skip,
    StageCertifier,
    TaskPo,
    TaskWithVariations,
)
from po_agent.core.runlog import RunLog
from po_agent.core.trace import Booking
from po_agent.mysys import tasks as task_table
from po_agent.mysys import wait
from po_agent.mysys.guard import UNLINK_USER_BINDING, ActionGuard

if TYPE_CHECKING:  # booking imports this module
    from po_agent.mysys.booking import HoldState

FOOTER = re.compile(r"^Page (\d+) of (\d+)\s*\((\d+) Items?\)$")
NO_RECORD = "No record could be found."
PROJECTS_NO_RECORD = "No record found."
SELECT_USER = "--Select User--"
SELECT_POOL = "--Select Pool--"
UNASSIGNED = "---"  # "Assignee:" of a Note with no assignee (screen-map row 01)
ALL_POOLS = "All Pools"
ALL_LOCKED = "All"
# Row 13: a linked Note shows a button named for its project.
PROJECT_BUTTON = re.compile(r"^pln_\d+$")
POOL_FILTER = "filter_allocation_pool_id"
LOCK_FILTER = "filter_lock_status"
SOURCE_FILTER = "filter_source"
USER_FILTER = "filter_user_id"
ALL_USERS = "All Users"
PENDING = "Pending"
MY_NOTES = "My Notes"  # the Project menu item (decisions, 10 Nov 2026, My Notes)
# Every Note Pool filter and its default after a fresh login (rows 01, 27).
FILTER_DEFAULTS = {
    USER_FILTER: ALL_USERS,
    POOL_FILTER: "All Pools",
    "filter_creator_id": "All Creators",
    SOURCE_FILTER: "All Sources",
    "filter_status": PENDING,
    LOCK_FILTER: "All",
    "filter_note_type": "All Note Types",
}
COLUMNS = {
    "note_id": "ID",
    "assignee": "Assignee",
    "project": "Project",
    "subject_note": "Subject/Note",
}
SOURCE_COLUMN = {"source": "Source"}  # read when asked (task 9.11)
# Read with Source when the list shows it, never required: Summit's read is
# as before, and Agent 3 leaves a Note with no date untouched (task 10.5).
DATE_COLUMN = {"date": "Date"}


@dataclass(frozen=True)
class NotePoolList:
    """Page 1 of the Note Pool as read; `total` and `pages` from its footer."""

    rows: tuple[NotePoolRow, ...]
    total: int
    pages: int


@contextmanager
def open_browser(
    *, headed: bool, slow_mo: int, downloads: Path | None = None
) -> Iterator[Page]:
    """A fresh Chromium context; no storage state is loaded or saved.
    Downloads go to `downloads`, the run's po-agent-dl-<run_id> folder (D2)."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=not headed, slow_mo=slow_mo, downloads_path=downloads
        )
        try:
            context = browser.new_context(accept_downloads=downloads is not None)
            page = context.new_page()
            page.set_default_timeout(wait.LOAD_TIMEOUT_MS)
            yield page
        finally:
            browser.close()


def go_home(page: Page, base_url: str) -> None:
    """Load base_url (a navigation, not a click)."""
    try:
        page.goto(base_url)
    except PlaywrightError:
        raise UnexpectedScreen("base_url did not load") from None


def login(guard: ActionGuard, page: Page, username: str, password: str) -> None:
    """Log in on the login page; LoginFailed if the app doesn't appear."""
    body = page.locator("body")
    guard.act(
        "login_username",
        body,
        page.get_by_role("textbox", name="Username", exact=True),
        username,
    )
    guard.act(
        "login_password",
        body,
        page.get_by_role("textbox", name="Password", exact=True),
        password,
    )
    guard.act(
        "login_submit", body, page.get_by_role("button", name="Log in", exact=True)
    )
    try:
        _project_title(page).wait_for(state="visible", timeout=wait.LOAD_TIMEOUT_MS)
    except PlaywrightError:
        raise LoginFailed("login did not reach the app") from None
    _network_idle(page)


def open_note_pool(guard: ActionGuard, page: Page) -> Locator:
    """Project menu -> Note Pool; returns the panel once its list is shown."""
    menu = _project_menu(page)
    item = _open_menu_item(guard, page, "Note Pool")
    if item is None:
        raise UnexpectedScreen("Note Pool menu item did not show")
    guard.act("open_note_pool", menu, item)
    panel = note_pool_panel(page)
    wait_for_list(panel)
    return panel


def note_pool_panel(page: Page) -> Locator:
    """The innermost element holding New Note, Search/filter and the list.

    Row 26: the panel has no heading and a generated id. Every ancestor holds
    the same controls, so the panel is the candidate with no candidate inside.
    """
    listed = page.locator("table").or_(page.get_by_text(NO_RECORD, exact=True))
    candidates = (
        page.locator("*")
        .filter(has=page.get_by_role("button", name="New Note", exact=True))
        .filter(has=page.get_by_role("textbox", name="Search/filter", exact=True))
        .filter(has=listed)
    )
    return candidates.filter(has_not=candidates)


def wait_for_list(panel: Locator, before: ElementHandle | None = None) -> None:
    """Wait for a (re)loaded list: `before`, a row from the old list, goes
    away, then the footer or "No record could be found." shows."""
    try:
        if before is not None:
            before.wait_for_element_state("hidden", timeout=wait.LOAD_TIMEOUT_MS)
        _footer(panel).or_(_no_record(panel)).wait_for(
            state="visible", timeout=wait.LOAD_TIMEOUT_MS
        )
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool list did not load") from None


def set_note_pool_filters(
    guard: ActionGuard, panel: Locator, filters: NotePoolFilters
) -> None:
    """Assigned Pool, Source and Locked/Unlocked as the client's `filters`
    say (a filter it leaves None stays at its default), each read back;
    every other filter at its default and every textbox empty. B1 sets its
    pool and Locked; Summit Source and Unlocked (task 9.11), Source opened
    first when its option isn't there yet (`_load_source_options`). Then,
    with `filters.search` (B1 on live, decisions, 7 Dec 2026), the search
    (`_search_list`) and a second read-back: Search/filter must read the
    search, every other textbox empty, every filter still as set; else
    UnexpectedScreen before any row is read."""
    wanted: dict[str, str] = {LOCK_FILTER: filters.locked}
    if filters.pool is not None:
        _set_filter(guard, panel, "set_pool_filter", POOL_FILTER, filters.pool)
        wanted[POOL_FILTER] = filters.pool
    if filters.source is not None:
        _load_source_options(guard, panel, filters.source)
        _set_filter(guard, panel, "set_source_filter", SOURCE_FILTER, filters.source)
        wanted[SOURCE_FILTER] = filters.source
    _set_filter(guard, panel, "set_locked_filter", LOCK_FILTER, filters.locked)
    _check_filters(panel, {**FILTER_DEFAULTS, **wanted})
    if filters.search is not None:
        _search_list(guard, panel, filters.search)
        _check_filters(panel, {**FILTER_DEFAULTS, **wanted}, filters.search)


def read_agent_notes(guard: ActionGuard, panel: Locator, agent: str) -> NotePoolList:
    """The test profile's stale-Note read (D6): Assigned Pool = All Pools and
    Locked/Unlocked = All, each read back; Assigned User at All Users (the
    test site's Assigned User list has no agent; decisions, 3 Nov 2026),
    Status left at Pending, every other filter at its default and
    Search/filter empty. Page 1's rows with `agent` as Assignee; `total` and
    `pages` as the footer says. Live reads My Notes instead (read_my_notes)."""
    _set_filter(guard, panel, "set_pool_filter", POOL_FILTER, ALL_POOLS)
    _set_filter(guard, panel, "set_locked_filter", LOCK_FILTER, ALL_LOCKED)
    _check_filters(panel, FILTER_DEFAULTS)
    listing = read_note_pool(guard, panel)
    rows = tuple(row for row in listing.rows if row.assignee == agent)
    return NotePoolList(rows=rows, total=listing.total, pages=listing.pages)


# Live's stale-Note read: My Notes (decisions, 10 Nov 2026, My Notes)


def open_my_notes(guard: ActionGuard, page: Page) -> Locator:
    """Project menu -> My Notes, as open_note_pool does Note Pool; then the
    pointer off the menu and the list loaded. Read only: nothing in MySys
    changes. Returns the My Notes panel."""
    menu = _project_menu(page)
    item = _open_menu_item(guard, page, MY_NOTES)
    if item is None:
        raise UnexpectedScreen("My Notes menu item did not show")
    guard.act("open_my_notes", menu, item)
    leave_menu(guard, page)
    panel = my_notes_panel(page)
    wait_for_list(panel)
    return panel


def my_notes_panel(page: Page) -> Locator:
    """The My Notes panel: the innermost visible element holding New Note,
    Search/filter and the list, and no Assigned User or Assigned Pool
    filter. The Note Pool panel holds the same New Note, Search/filter and
    list plus those two filters, so neither it nor any element holding both
    panels matches. Never a generated id or nth (row 26)."""
    listed = page.locator("table").or_(page.get_by_text(NO_RECORD, exact=True))
    pool_filters = (
        page.locator(f'select[name="{POOL_FILTER}"]')
        .or_(page.locator(f'select[name="{USER_FILTER}"]'))
        .or_(page.get_by_text("Assigned Pool", exact=True))
        .or_(page.get_by_text("Assigned User", exact=True))
    )
    candidates = (
        page.locator("*")
        .filter(has=page.get_by_role("button", name="New Note", exact=True))
        .filter(has=page.get_by_role("textbox", name="Search/filter", exact=True))
        .filter(has=listed)
        .filter(has_not=pool_filters)
    )
    return candidates.filter(has_not=candidates).visible


def read_my_notes(panel: Locator) -> NotePoolList:
    """Page 1 of My Notes, once its filters read back: Status = Pending,
    every textbox (Search/filter too) empty, Filter No Company Note unticked
    where shown. My Notes lists the Notes assigned to the logged-in agent
    (Joey, live, 10 Nov 2026), so every row is listed, whatever its
    Assignee cell. The one empty list is "No record could be found." with
    no rows, read twice wait.EMPTY_SETTLE_MS apart; rows that don't match the
    footer are an UnexpectedScreen (no Refresh: nothing on My Notes is
    clicked). Reads only."""
    try:
        if panel.count() != 1:
            raise UnexpectedScreen("My Notes panel not found once")
        _check_my_notes_filters(panel)
        listing = _read_my_notes_list(panel)
        if not listing.rows:
            # An empty list counts only if it is still empty a moment later:
            # "No record could be found." can show while the rows load, and
            # networkidle doesn't wait for a list loaded after the page.
            panel.page.wait_for_timeout(wait.EMPTY_SETTLE_MS)
            listing = _read_my_notes_list(panel)
        return listing
    except PlaywrightError:
        raise UnexpectedScreen("My Notes list not readable") from None


def _check_my_notes_filters(panel: Locator) -> None:
    page = panel.page
    # The Status filter's block: the innermost element holding the exact
    # text "Status" and a select, outside the list (whose header also reads
    # "Status").
    blocks = (
        page.locator("*")
        .filter(has=page.get_by_text("Status", exact=True))
        .filter(has=page.locator("select"))
        .filter(has_not=page.locator("table"))
    )
    status = panel.locator("*").and_(blocks.filter(has_not=blocks)).locator("select")
    if status.count() != 1:
        raise UnexpectedScreen("My Notes Status filter not found once")
    chosen = (status.locator("option:checked").text_content() or "").strip()
    if chosen != PENDING:
        raise UnexpectedScreen("My Notes filter not as expected", field="Status")
    if any(box.input_value() for box in panel.get_by_role("textbox").all()):
        raise UnexpectedScreen("My Notes text filter not empty")
    no_company = panel.get_by_role(
        "checkbox", name="Filter No Company Note", exact=True
    )
    if no_company.count() and no_company.is_checked():
        raise UnexpectedScreen("My Notes filter not as expected")


def _read_my_notes_list(panel: Locator) -> NotePoolList:
    rows = panel.locator("tbody tr")
    if _no_record(panel).count():
        if rows.count():
            raise UnexpectedScreen("My Notes rows do not match the footer")
        return NotePoolList(rows=(), total=0, pages=1)
    match = FOOTER.match((_footer(panel).text_content() or "").strip())
    if match is None:
        raise UnexpectedScreen("My Notes footer not recognised")
    pages, total = int(match.group(2)), int(match.group(3))
    count = rows.count()
    if count == 0 or (pages == 1 and count != total):
        raise UnexpectedScreen("My Notes rows do not match the footer")
    headers = [h.strip() for h in panel.locator("thead th").all_text_contents()]
    try:
        index = {field: headers.index(name) for field, name in COLUMNS.items()}
    except ValueError:
        raise UnexpectedScreen("My Notes columns not recognised") from None
    read = []
    for row in rows.all():
        cells = [c.strip() for c in row.locator("td").all_inner_texts()]
        if len(cells) != len(headers):
            raise UnexpectedScreen("My Notes row not recognised")
        try:
            read.append(NotePoolRow(**{f: cells[i] for f, i in index.items()}))
        except ValidationError:
            # from None: pydantic's message quotes the cell.
            raise UnexpectedScreen("My Notes row not recognised") from None
    return NotePoolList(rows=tuple(read), total=total, pages=pages)


def _check_filters(
    panel: Locator, wanted: dict[str, str], search: str | None = None
) -> None:
    """Each filter in `wanted` reads its label; Search/filter reads `search`
    (None: empty) and every other textbox is empty."""
    try:
        for name, label in wanted.items():
            if _chosen(panel, name) != label:
                raise UnexpectedScreen("Note Pool filter not as expected", field=name)
        texts = [box.input_value() for box in panel.get_by_role("textbox").all()]
        if search is None:
            if any(texts):
                raise UnexpectedScreen("Note Pool text filter not empty")
        elif _search_box(panel).input_value() != search or sum(map(bool, texts)) != 1:
            raise UnexpectedScreen("Note Pool search not as expected")
        no_company = panel.get_by_role(
            "checkbox", name="Filter No Company Note", exact=True
        )
        if no_company.is_checked():
            raise UnexpectedScreen("Note Pool filter not as expected")
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool filters not readable") from None


def read_note_pool(
    guard: ActionGuard, panel: Locator, *, with_source: bool = False
) -> NotePoolList:
    """Page 1 of the list. Its row count must equal the footer's (or the page
    size, with more pages); else one more Refresh, then UnexpectedScreen.
    `with_source`: the Source column is read too, and a list without one is
    UnexpectedScreen (Summit's eligible read, task 9.11). It also reads the
    Date column when the list has one; a list without it still reads, every
    row's date None (task 10.5)."""
    columns = {**COLUMNS, **SOURCE_COLUMN} if with_source else COLUMNS
    optional = DATE_COLUMN if with_source else {}
    try:
        listing = _read_list(panel, columns, optional)
        if listing is None:
            before = _first_row(panel)
            refresh = panel.get_by_role("button", name="Refresh", exact=True)
            guard.act("refresh_note_pool", panel, refresh)
            wait_for_list(panel, before)
            listing = _read_list(panel, columns, optional)
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool list not readable") from None
    if listing is None:
        raise UnexpectedScreen("Note Pool rows do not match the footer")
    return listing


def _project_menu(page: Page) -> Locator:
    # The top menu's Project item; its own list holds Note Pool (row 26).
    return (
        page.locator("li")
        .filter(has=page.get_by_text("Project", exact=True))
        .filter(has=page.get_by_text("Note Pool", exact=True))
    )


def _project_title(page: Page) -> Locator:
    return page.locator("li").get_by_text("Project", exact=True)


def _network_idle(page: Page) -> None:
    # https://playwright.dev/python/docs/api/class-page#page-wait-for-load-state
    try:
        page.wait_for_load_state("networkidle", timeout=wait.LOAD_TIMEOUT_MS)
    except PlaywrightError:
        raise UnexpectedScreen("page did not settle") from None


def _open_menu_item(guard: ActionGuard, page: Page, name: str) -> Locator | None:
    """Clicks Project until the Project menu's item `name` shows, up to
    wait.MENU_TRIES times (the first click can only load the module, row 27);
    returns the item, else None. Nothing is chosen here."""
    item = _project_menu(page).get_by_text(name, exact=True)

    def shown() -> bool:
        _network_idle(page)
        return _shows(item, wait.MENU_ITEM_MS)

    menu, title = _project_menu(page), _project_title(page)
    if not wait.retry_opening(
        guard, "open_project_tab", menu, title, tries=wait.MENU_TRIES, shown=shown
    ):
        return None
    return item


def _footer(panel: Locator) -> Locator:
    return panel.get_by_text(FOOTER).visible


def _no_record(panel: Locator) -> Locator:
    return panel.get_by_text(NO_RECORD, exact=True).visible


def _first_row(panel: Locator) -> ElementHandle | None:
    rows = panel.locator("tbody tr")
    return rows.first.element_handle() if rows.count() else None


def _chosen(panel: Locator, name: str) -> str:
    select = panel.locator(f'select[name="{name}"]')
    return (select.locator("option:checked").text_content() or "").strip()


def _load_source_options(guard: ActionGuard, panel: Locator, label: str) -> None:
    """Live's Source select lists only "All Sources" until it is opened
    (decisions, 27 Nov 2026, Source options load on open): when `label` is
    neither chosen nor exactly one option's text, open the select through
    the guard, then wait (LOAD_TIMEOUT_MS) for exactly one option with that
    exact text. If it never comes, set_source_filter is refused
    (OPTION_NOT_FOUND), as before."""
    select = panel.locator(f'select[name="{SOURCE_FILTER}"]')

    def loaded() -> bool:
        return select.locator("option").all_text_contents().count(label) == 1

    try:
        if _chosen(panel, SOURCE_FILTER) == label or loaded():
            return
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool filters not readable") from None
    guard.act("open_source_filter", panel, select)
    wait.until(wait.within(panel.page), loaded)


def _set_filter(
    guard: ActionGuard, panel: Locator, action: str, name: str, label: str
) -> None:
    try:
        if _chosen(panel, name) == label:
            return  # already set: choosing it again wouldn't reload the list
        before = _first_row(panel)
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool filters not readable") from None
    guard.act(action, panel, panel.locator(f'select[name="{name}"]'), label)
    wait_for_list(panel, before)


def _read_list(
    panel: Locator, columns: dict[str, str], optional: dict[str, str]
) -> NotePoolList | None:
    """The list, or None if its row count doesn't match the footer. Every
    column in `columns` must be there; one in `optional` is read if it is."""
    rows = panel.locator("tbody tr")
    if _no_record(panel).count():
        return NotePoolList(rows=(), total=0, pages=1) if rows.count() == 0 else None
    match = FOOTER.match((_footer(panel).text_content() or "").strip())
    if match is None:
        raise UnexpectedScreen("Note Pool footer not recognised")
    pages, total = int(match.group(2)), int(match.group(3))
    expected = total if pages == 1 else _page_size(panel)
    if rows.count() != expected:
        return None
    headers = [h.strip() for h in panel.locator("thead th").all_text_contents()]
    try:
        index = {field: headers.index(name) for field, name in columns.items()}
    except ValueError:
        raise UnexpectedScreen("Note Pool columns not recognised") from None
    index |= {f: headers.index(n) for f, n in optional.items() if n in headers}
    read = []
    for row in rows.all():
        cells = [c.strip() for c in row.locator("td").all_inner_texts()]
        if len(cells) != len(headers):
            raise UnexpectedScreen("Note Pool row not recognised")
        try:
            read.append(NotePoolRow(**{f: cells[i] for f, i in index.items()}))
        except ValidationError:
            # from None: pydantic's message quotes the cell.
            raise UnexpectedScreen("Note Pool row not recognised") from None
    return NotePoolList(rows=tuple(read), total=total, pages=pages)


def _page_size(panel: Locator) -> int:
    # Row 26: the page size is the select in the footer (`.limit > select`).
    size = panel.locator(".limit > select option:checked").text_content() or ""
    if not size.strip().isdigit():
        raise UnexpectedScreen("Note Pool page size not recognised")
    return int(size.strip())


# Windows and labels (row 26), shared with booking.py


def _innermost(page: Page, *holds: Locator) -> Locator:
    """The innermost visible element that holds every locator in `holds`."""
    found = page.locator("*")
    for inner in holds:
        found = found.filter(has=inner)
    return found.filter(has_not=found).visible


def _exact(text: str) -> re.Pattern[str]:
    return re.compile(rf"^{re.escape(text)}$")


def _label_pattern(label: str) -> re.Pattern[str]:
    """The label's words with any whitespace between them: live S5 (28 Oct
    2026) failed on "Client Internal No.:" whose spaces aren't plain spaces
    in the page (ARIA snapshots show them as plain). JavaScript's \\s, which
    Playwright uses for the match, includes the non-breaking space."""
    words = (re.escape(word) for word in label.split())
    return re.compile(r"^\s*" + r"\s+".join(words) + r"\s*$")


def _labelled(window: Locator, label: str) -> str:
    """The text after a bold label: "Assignee: Agent Pool" -> "Agent Pool".
    The label's parent also holds an Unlink button on the Note window.

    Waits up to 15 s for exactly one visible label: live (28 Oct 2026) the
    project window's details render after the window shows, and Assign
    re-renders the Note window. Two visible labels fail at once (strict)."""
    strong = window.locator("strong").filter(has_text=_label_pattern(label)).visible
    try:
        strong.wait_for(state="visible", timeout=wait.LOAD_TIMEOUT_MS)
    except PlaywrightError:
        raise UnexpectedScreen("label not found once") from None
    try:
        text = strong.locator("xpath=..").inner_text()
    except PlaywrightError:
        raise UnexpectedScreen("label not readable") from None
    # str.split() splits on any Unicode whitespace, the non-breaking space too.
    value = " ".join(text.split()).removeprefix(" ".join(label.split())).strip()
    return value.removesuffix("Unlink").strip()


def label_block(window: Locator, label: str, control: str) -> Locator:
    """The innermost element in `window` holding the exact label text and a
    `control` (CSS), e.g. the "PO Number" block and its input (rows 08-09:
    every Create New Task field sits in its own label block). Built from the
    page root: a has_not locator is evaluated inside each candidate."""
    page = window.page
    found = (
        page.locator("*")
        .filter(has=page.get_by_text(label, exact=True))
        .filter(has=page.locator(control))
    )
    return window.locator("*").and_(found.filter(has_not=found))


def field_by_label(window: Locator, label: str, control: str) -> Locator:
    """The `control` in its label block: never `nth` or a generated id."""
    return label_block(window, label, control).locator(control)


def _shows(locator: Locator, timeout: int | None = None) -> bool:
    """Waits (the page's default timeout, else `timeout`) for one element."""
    try:
        locator.wait_for(state="visible", timeout=timeout)
        return True
    except PlaywrightError:
        return False


# Moving between windows (rows 25, 27)


def leave_menu(guard: ActionGuard, page: Page) -> None:
    """Moves the pointer off the header after a Project menu choice.

    Root cause of "page blocked" (27-28 Oct 2026): Playwright's pointer stays
    where its last click left it, in the header; while the header is hovered
    the page covers the body and takes no click below it ("<body> intercepts
    pointer events"). A click elsewhere in the header keeps it there. So the
    guard moves the pointer, with no click, onto the list's status line below
    the header (move_pointer_off_menu; decisions, 28 Oct 2026)."""
    status = (
        page.get_by_text(FOOTER)
        .or_(page.get_by_text(NO_RECORD, exact=True))
        .or_(page.get_by_text(PROJECTS_NO_RECORD, exact=True))
        .visible
    )
    if not _shows(status, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("list status line not shown")
    guard.act("move_pointer_off_menu", page.locator("body"), status)
    item = _project_menu(page).get_by_text("Note Pool", exact=True)
    try:
        item.wait_for(state="hidden", timeout=wait.LOAD_TIMEOUT_MS)
    except PlaywrightError:
        raise UnexpectedScreen("Project menu did not close") from None


def reload_home(
    guard: ActionGuard, page: Page, base_url: str, username: str, password: str
) -> None:
    """Reloads base_url between Notes (every window closes, nothing in MySys
    changes) and logs in again if the login page shows. After a reload the
    tab bar is hidden until Project is clicked, which open_note_pool does
    (row 27). Never Minimize or a taskbar entry."""
    go_home(page, base_url)
    login_box = page.get_by_role("textbox", name="Username", exact=True)
    if not _shows(_project_title(page).or_(login_box).first, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("base_url showed neither the app nor the login")
    try:
        logged_out = login_box.count() > 0
    except PlaywrightError:
        raise UnexpectedScreen("base_url not readable") from None
    if logged_out:
        login(guard, page, username, password)
    else:
        _network_idle(page)


def search_note(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    note_id: str,
) -> tuple[Locator, NotePoolList]:
    """Cross-cutting rule "Finding a Note again", up to the read: reload, the
    Note Pool under All Pools and All, search the Note ID (fill, then
    Refresh: row 27), page 1 read. Every row whose ID contains the Note ID
    is listed: pick the one with exact_row."""
    reload_home(guard, page, base_url, username, password)
    panel = open_note_pool(guard, page)
    leave_menu(guard, page)
    _set_filter(guard, panel, "set_pool_filter", POOL_FILTER, ALL_POOLS)
    _set_filter(guard, panel, "set_locked_filter", LOCK_FILTER, ALL_LOCKED)
    _search_list(guard, panel, note_id)
    return panel, read_note_pool(guard, panel)


def _search_box(panel: Locator) -> Locator:
    return panel.get_by_role("textbox", name="Search/filter", exact=True)


def _search_list(guard: ActionGuard, panel: Locator, text: str) -> None:
    """`text` into Search/filter, then the panel's Refresh, which also moves
    focus off the box (the search runs only then: row 27), and the list
    reloaded."""
    guard.act("search_note_pool", panel, _search_box(panel), text)
    try:
        before = _first_row(panel)
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool list not readable") from None
    refresh = panel.get_by_role("button", name="Refresh", exact=True)
    wait.retry_opening(guard, "refresh_note_pool", panel, refresh)
    wait_for_list(panel, before)


def find_note_again(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    note_id: str,
) -> Locator:
    """search_note, then the one row whose ID cell equals the Note ID,
    opened. The reopened window has Send Email ticked again."""
    window = find_listed_note(guard, page, base_url, username, password, note_id)
    if window is None:
        raise UnexpectedScreen("Note not found again", note_id=note_id)
    return window


def find_listed_note(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    note_id: str,
) -> Locator | None:
    """As find_note_again, but None when the list doesn't show the Note
    once: Agent 3's Note B, which a person may have Solved, Discarded or
    moved, leaves its job untouched (Joey, 2 Dec 2026; task 10.9)."""
    panel, listing = search_note(guard, page, base_url, username, password, note_id)
    if not found_once(listing, note_id):
        return None
    return open_note(guard, page, panel, note_id)


def gone_from_pending(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    note_id: str,
) -> None:
    """W5's last read-back (row 14): search_note, the Status filter read
    back at Pending (never chosen: it lists Discard), and no row whose ID
    cell equals the Note ID. Not find_note_again, which needs the Note."""
    panel, listing = search_note(guard, page, base_url, username, password, note_id)
    try:
        status = _chosen(panel, "filter_status")
    except PlaywrightError:
        raise UnexpectedScreen("Note Pool filters not readable") from None
    if status != FILTER_DEFAULTS["filter_status"]:
        raise UnexpectedScreen("Note Pool not filtered on Pending", note_id=note_id)
    # Only page 1 is read: a second page could still hold the Note.
    if listing.pages != 1 or any(row.note_id == note_id for row in listing.rows):
        raise UnexpectedScreen("Note still Pending after Solved", note_id=note_id)


def exact_row(listing: NotePoolList, note_id: str) -> NotePoolRow | None:
    """The one row whose ID cell equals the Note ID, else None (none, or the
    same ID twice): the search matches substrings, so 300001 also lists
    3000012."""
    rows = [row for row in listing.rows if row.note_id == note_id]
    return rows[0] if len(rows) == 1 else None


def found_once(listing: NotePoolList, note_id: str) -> bool:
    return exact_row(listing, note_id) is not None


# Note window (rows 02-04, 13, 15b)


def note_window(page: Page, note_id: str) -> Locator:
    heading = page.get_by_role(
        "heading", name=re.compile(rf"^Note {re.escape(note_id)} - ")
    )
    return _innermost(page, heading, page.get_by_role("group", name="Status buttons"))


def open_note(guard: ActionGuard, page: Page, panel: Locator, note_id: str) -> Locator:
    """Opens the Note from its Note Pool row by the row's ID cell."""
    cell = panel.get_by_role("cell", name=note_id, exact=True)
    wait.retry_opening(guard, "open_note", panel, cell)
    window = note_window(page, note_id)
    if not _shows(window, wait.LOAD_TIMEOUT_MS):
        raise UnexpectedScreen("Note window did not open", note_id=note_id)
    return window


def read_assignee(window: Locator) -> str:
    return _labelled(window, "Assignee:")


def read_status(window: Locator) -> str:
    return _labelled(window, "Status:")


def _log_lines(window: Locator) -> Locator:
    # Row 02: the list beside the h4 "Logs", one item per line, newest first.
    page = window.page
    logs = page.locator("*").filter(
        has=page.get_by_role("heading", name="Logs", exact=True)
    )
    holder = logs.filter(has=page.get_by_role("list")).filter(
        has_not=logs.filter(has=page.get_by_role("list"))
    )
    return window.locator("*").and_(holder).get_by_role("list").get_by_role("listitem")


def log_line_count(window: Locator) -> int:
    try:
        return _log_lines(window).count()
    except PlaywrightError:
        raise UnexpectedScreen("Note log not readable") from None


def _new_log_line(
    window: Locator, before: int, was: str, now: str, *, to_pool: bool = False
) -> bool:
    """One more log line than `before`: the newest is "User Assigned" from
    `was` (when known) to `now`. `to_pool` (a return to a pool: B1's, and
    Summit's when its original assignee is a pool) also takes the other
    form MySys writes for it, "Unassigned from <was> to" with an empty
    target (decisions, 26 Nov 2026, pool return log line). A user Unlink
    logs the same line, so only "Assignee:" reading the pool, read back
    first, tells them apart."""
    newest = _newest_line(window, before)
    if newest is None:
        return False
    said, names, text = newest
    if "User Assigned:" not in said or len(names) != 2:
        return False
    if was and names[0] != was:
        return False
    if names[1] == now:
        return True
    blank = names[1] == "" and "Unassigned from" in text
    return to_pool and bool(was) and blank


def _newest_line(window: Locator, before: int) -> tuple[str, list[str], str] | None:
    """With exactly one log line more than `before`: the newest line's
    italic part, its bold names and its whole text; else None."""
    lines = _log_lines(window)
    if lines.count() != before + 1:
        return None
    newest = lines.first
    said = " ".join(newest.locator("em").inner_text().split())
    names = [" ".join(s.split()) for s in newest.locator("strong").all_inner_texts()]
    return said, names, newest.inner_text()


def _unlinked_line(window: Locator, before: int, was: str) -> bool:
    """Exactly one log line more than `before`, the newest the one the
    Assignee block's user Unlink writes (screen-map row 30): "User
    Assigned: ... Unassigned from <was> to" with an empty target."""
    newest = _newest_line(window, before)
    if newest is None:
        return False
    said, names, text = newest
    return "User Assigned:" in said and names == [was, ""] and "Unassigned from" in text


def is_unlinked(window: Locator, log: RunLog, note_id: str) -> bool:
    """Step 2a: True if Link to Project shows (go on); False if a project
    button or Change Project shows (NOTE_ALREADY_LINKED). Anything else stops.
    Presses nothing: never Change Project (Must never #2)."""
    try:
        link = window.get_by_role("button", name="Link to Project", exact=True)
        change = window.get_by_role("button", name="Change Project", exact=True)
        project = window.get_by_role("button", name=PROJECT_BUTTON)
        links, linked = link.count(), change.count() + project.count()
    except PlaywrightError:
        raise UnexpectedScreen("Note window not readable", note_id=note_id) from None
    known = (links, linked) == (1, 0) or (links == 0 and linked > 0)
    log.event(
        "read_back", note_id=note_id, step="2a", ok=known, field="link_to_project"
    )
    if not known:
        raise UnexpectedScreen("link state not recognised", note_id=note_id, step="2a")
    return links == 1


# Send Email Notification: one control for every Note-window write (Must
# never #4; decisions, 20 Nov 2026, one Send Email control). Two operations,
# called at the same points by the run (take, return, W4, W5) and the demo:
# untick it, then check it right before each committing click.


def _email_box(window: Locator) -> Locator:
    return window.get_by_role("checkbox", name="Send Email Notification", exact=True)


def _email_ticked(window: Locator) -> bool:
    try:
        return _email_box(window).is_checked()
    except PlaywrightError:
        raise UnexpectedScreen("Send Email Notification not readable") from None


def untick_send_email(guard: ActionGuard, window: Locator) -> None:
    """Unticks Send Email Notification if it is ticked (it is whenever a
    Note window opens, row 02). Records no event: `check_send_email` reads
    it back before the click that commits."""
    if _email_ticked(window):
        guard.act("untick_send_email_notification", window, _email_box(window))


def check_send_email(
    window: Locator,
    log: RunLog | None,
    note_id: str | None,
    step: str | None,
    *,
    log_may_fail: bool = False,
) -> None:
    """Right before a committing click: reads Send Email Notification back
    unticked and records `email_notification_unticked` (ok true or false) in
    `log`; still ticked -> UnexpectedScreen with `note_id` and `step`.

    Without a run log (the demo) nothing is recorded and the error carries
    no IDs, so the demo names its own step. With `log_may_fail` (the
    booker) a run-log write that fails is ignored: the log is evidence, not
    a control (SPEC -> Safe trace)."""
    unticked = not _email_ticked(window)
    if log is not None:
        try:
            log.event(
                "email_notification_unticked", note_id=note_id, step=step, ok=unticked
            )
        except OSError:
            if not log_may_fail:
                raise
    if unticked:
        return
    if log is None:
        raise UnexpectedScreen("Send Email Notification still ticked")
    raise UnexpectedScreen(
        "Send Email Notification still ticked", note_id=note_id, step=step
    )


def _list(window: Locator, placeholder: str) -> Locator:
    # Row 26: the Note window's select that holds the placeholder option.
    option = window.page.locator("option").filter(has_text=_exact(placeholder))
    return window.locator("select").filter(has=option)


def _chosen_in(select: Locator) -> str:
    try:
        return (select.locator("option:checked").text_content() or "").strip()
    except PlaywrightError:
        raise UnexpectedScreen("Note window list not readable") from None


def _read_back(
    window: Locator,
    log: RunLog,
    note_id: str,
    step: str,
    field: str,
    read: Callable[[], bool],
) -> None:
    ok = wait.until(wait.within(window.page), read)
    log.event("read_back", note_id=note_id, step=step, ok=ok, field=field)
    if not ok:
        raise UnexpectedScreen(
            "read-back failed", note_id=note_id, step=step, field=field
        )


def _assign(
    guard: ActionGuard,
    window: Locator,
    log: RunLog,
    note_id: str,
    step: str,
    was: str,
    now: str,
    *,
    to_pool: bool = False,
) -> None:
    """Send Email checked right before the one Assign (Must never #4), then
    "Assignee:" and the new log line read back (`to_pool`: _new_log_line)."""
    check_send_email(window, log, note_id, step)
    before = log_line_count(window)
    assign = window.get_by_role("button", name="Assign", exact=True)
    guard.act("assign_note", window, assign)
    _read_back(
        window, log, note_id, step, "assignee", lambda: read_assignee(window) == now
    )
    _read_back(
        window,
        log,
        note_id,
        step,
        "log_line",
        lambda: _new_log_line(window, before, was, now, to_pool=to_pool),
    )


def take_note(
    guard: ActionGuard, window: Locator, agent: str, log: RunLog, note_id: str
) -> None:
    """Step 2: Send Email unticked, user list = the agent, pool list left at
    --Select Pool--, one Assign; read back the assignee and the new log line
    "User Assigned: ... to <agent>"."""
    step = "2"
    untick_send_email(guard, window)
    guard.act("select_note_user", window, _list(window, SELECT_USER), agent)
    if _chosen_in(_list(window, SELECT_POOL)) != SELECT_POOL:
        raise UnexpectedScreen("pool list not at its placeholder", note_id=note_id)
    _assign(guard, window, log, note_id, step, was="", now=agent)
    log.flush(note_id=note_id, step=step)


def return_note(
    guard: ActionGuard,
    window: Locator,
    agent: str,
    pool: str,
    log: RunLog,
    note_id: str,
) -> None:
    """Row 15b: Send Email unticked, --Select User-- and the pool, one Assign,
    no key press; read back Assignee = pool, the new log line "From <agent>
    to <pool>" (or "Unassigned from <agent> to" with an empty target, the
    other form MySys writes) and Status Pending. The lists reset and Assign is disabled
    afterwards, as expected."""
    step = "return"
    untick_send_email(guard, window)
    guard.act("select_note_user", window, _list(window, SELECT_USER), SELECT_USER)
    guard.act("select_note_pool", window, _list(window, SELECT_POOL), pool)
    _assign(guard, window, log, note_id, step, was=agent, now=pool, to_pool=True)
    _read_back(
        window,
        log,
        note_id,
        step,
        "status",
        lambda: read_status(window).startswith("Pending"),
    )
    log.flush(note_id=note_id, step=step)


def _option_names(select: Locator, placeholder: str) -> set[str]:
    """The list's option texts as they are (the guard selects an option
    only by its exact text), its placeholder left out (a placeholder is no
    name: S6)."""
    try:
        texts = select.locator("option").all_text_contents()
    except PlaywrightError:
        raise UnexpectedScreen("Note window list not readable") from None
    return set(texts) - {placeholder}


def return_to_assignee(
    guard: ActionGuard,
    window: Locator,
    agent: str,
    assignee: str,
    log: RunLog,
    note_id: str,
) -> None:
    """Summit's return (task 9.13; SPEC.md -> Return to the original
    assignee): one Assign back to `assignee`, "Assignee:" as the peek read
    it. Whitespace around it is stripped, then it is matched exactly,
    case-sensitive, against the option texts: never a near match. Only in the user
    list: user list = that user, pool list --Select Pool--, Assign, then
    "Assignee:" and a new "User Assigned" log line read back. Only in the
    pool list: B1's return (`return_note`). `---`, checked before any list
    is read: the Assignee block's user Unlink (`_return_by_unlink`; Joey,
    decisions 27 Nov 2026), never an Assign. A name in both lists or
    neither: nothing is pressed, UnexpectedScreen "Note not returned", and
    the Note stays with the agent. Never Unassign, and no other Unlink
    (Must never #2)."""
    step = "return"
    name = assignee.strip()
    if name == UNASSIGNED:  # whatever the lists hold: an Assign can't give it back
        _return_by_unlink(guard, window, agent, log, note_id)
        return
    users = _option_names(_list(window, SELECT_USER), SELECT_USER)
    pools = _option_names(_list(window, SELECT_POOL), SELECT_POOL)
    if (name in users) == (name in pools):
        raise UnexpectedScreen("Note not returned", note_id=note_id, step=step)
    if name in pools:
        return_note(guard, window, agent, name, log, note_id)
        return
    untick_send_email(guard, window)
    guard.act("select_note_user", window, _list(window, SELECT_USER), name)
    guard.act("select_note_pool", window, _list(window, SELECT_POOL), SELECT_POOL)
    _assign(guard, window, log, note_id, step, was=agent, now=name)
    log.flush(note_id=note_id, step=step)


def assign_to_user(
    guard: ActionGuard,
    window: Locator,
    agent: str,
    user: str,
    log: RunLog,
    note_id: str,
    step: str,
) -> None:
    """Agent 3's V5 (SPEC.md -> Agent 3, The take and the writes): the
    Note, held by `agent`, to `user` with one Assign. `user` must be exactly
    one option of the user list, matched exactly, case-sensitive, before
    anything is pressed (else UnexpectedScreen, nothing pressed); then Send
    Email unticked, user list = `user`, pool list left at --Select Pool--,
    Send Email read back right before Assign, "Assignee:" and the new "User
    Assigned" log line read back (`_assign`)."""
    users = _list(window, SELECT_USER)
    try:
        texts = users.locator("option").all_text_contents()
    except PlaywrightError:
        raise UnexpectedScreen("Note window list not readable") from None
    if texts.count(user) != 1 or user.strip() != user or not user:
        raise UnexpectedScreen("user not one option", note_id=note_id, step=step)
    untick_send_email(guard, window)
    guard.act("select_note_user", window, users, user)
    if _chosen_in(_list(window, SELECT_POOL)) != SELECT_POOL:
        raise UnexpectedScreen(
            "pool list not at its placeholder", note_id=note_id, step=step
        )
    _assign(guard, window, log, note_id, step, was=agent, now=user)
    log.flush(note_id=note_id, step=step)


def _unlink_user(window: Locator) -> Locator:
    # Row 30: the Assignee block's Unlink while a user is assigned.
    return window.locator(f'button[data-bind="{UNLINK_USER_BINDING}"]')


def _return_by_unlink(
    guard: ActionGuard, window: Locator, agent: str, log: RunLog, note_id: str
) -> None:
    """Summit's `---` return (Joey, decisions 27 Nov 2026; screen-map row
    30): only while "Assignee:" reads the agent (else "Note not returned",
    nothing pressed). Send Email unticked and read back, then one
    `unlink_assignee`; read back "Assignee:" `---`, exactly one new log line
    "Unassigned from <agent> to" with an empty target, and no user Unlink
    left. The open window's user list and Status stay stale after it, so
    only "Assignee:" is read."""
    step = "return"
    if read_assignee(window) != agent:
        raise UnexpectedScreen("Note not returned", note_id=note_id, step=step)
    untick_send_email(guard, window)
    check_send_email(window, log, note_id, step)
    before = log_line_count(window)
    guard.act("unlink_assignee", window, _unlink_user(window))
    _read_back(
        window,
        log,
        note_id,
        step,
        "assignee",
        lambda: read_assignee(window) == UNASSIGNED,
    )
    _read_back(
        window,
        log,
        note_id,
        step,
        "log_line",
        lambda: _unlinked_line(window, before, agent),
    )
    _read_back(
        window,
        log,
        note_id,
        step,
        "unlink_button",
        lambda: _unlink_user(window).count() == 0,
    )
    log.flush(note_id=note_id, step=step)


# Attachment and download (rows 02, 05)


def note_body(window: Locator, body: BodyRule) -> str:
    """The Note's body (row 02) by the client's body rule. A pattern (B1's:
    ends with the file name): the one source in the window whose text
    `body` finds, either a <pre> (test site, 27 Oct 2026; the title heading
    and the file-name <span> end with it too) or the document body of an
    iframe (live email Notes: MySys's get_email_body; decisions, 10 Nov
    2026, Note body iframe). None or more than one -> UnexpectedScreen.
    OneIframeBody (Summit's): `_one_iframe_body`.

    An iframe's document loads after the window shows, so while any iframe
    in the window is still empty the read waits, up to 15 s. Read only:
    nothing in a frame is clicked. Untrusted data: never printed."""
    if isinstance(body, OneIframeBody):
        return _one_iframe_body(window)
    pres = window.locator("pre").filter(has_text=body)
    frames = window.locator("iframe")

    def read() -> tuple[list[str], bool]:
        """Every matching body, and whether every iframe has loaded."""
        found = [pre.inner_text().strip() for pre in pres.all()]
        loaded = True
        for frame in frames.all():
            text = frame.content_frame.locator("body").inner_text().strip()
            if not text:
                loaded = False
            elif body.search(text):
                found.append(text)
        return found, loaded

    def settled() -> bool:
        found, loaded = read()
        return bool(found) and loaded

    try:
        if frames.count():
            wait.until(wait.within(window.page), settled)
        found, _ = read()
    except PlaywrightError:
        raise UnexpectedScreen("Note body not readable") from None
    if len(found) != 1:
        raise UnexpectedScreen("Note body not found once")
    return found[0]


def _one_iframe_body(window: Locator) -> str:
    """Summit's rule (task 9.12; SPEC.md -> Client 2, Email body): the text
    of the one iframe in the window whose document body is not empty, its
    line breaks kept. Read once the window holds an iframe and every iframe
    has its text, the same on BODY_SETTLE_READS reads in a row (about a
    second: a body still arriving is never read cut short, as it becomes
    the task Note), or when the load wait
    (15 s) runs out; then none, or more than one, non-empty ->
    UnexpectedScreen. A <pre> is never the body."""
    frames = window.locator("iframe")

    def texts() -> tuple[str, ...]:
        return tuple(
            frame.content_frame.locator("body").inner_text().strip()
            for frame in frames.all()
        )

    def read() -> tuple[str, ...] | None:
        try:
            return texts()
        except PlaywrightError:
            return None  # a frame re-rendering: read again

    def loaded(found: tuple[str, ...]) -> bool:
        return bool(found) and all(found)

    try:
        settled = wait.settled(
            wait.within(window.page), read, loaded, reads=wait.BODY_SETTLE_READS
        )
        found = [text for text in (settled or texts()) if text]
    except PlaywrightError:
        raise UnexpectedScreen("Note body not readable") from None
    if len(found) != 1:
        raise UnexpectedScreen("Note body not found once")
    return found[0]


@dataclass(frozen=True)
class Pdf:
    """The one downloaded PDF, in memory only (D2)."""

    file_name: str
    data: bytes = field(repr=False)


def _download_links(window: Locator) -> Locator:
    return window.get_by_role("link", name="Download document", exact=True)


def attachment_names(window: Locator) -> tuple[str, ...]:
    """Each "Download document" link's URL file_name (URL-decoded), "" when
    it has none. The link's name is only "Download document" (row 02)."""
    try:
        hrefs = [
            link.get_attribute("href") or "" for link in _download_links(window).all()
        ]
    except PlaywrightError:
        raise UnexpectedScreen("attachment not readable") from None
    names = (parse_qs(urlsplit(href).query).get("file_name", []) for href in hrefs)
    return tuple(found[0] if len(found) == 1 else "" for found in names)


def download_pdf(guard: ActionGuard, page: Page, window: Locator) -> Pdf | None:
    """The links are counted first: None, with no click, unless there is
    exactly one and its file_name ends .pdf (any case); decide() gives the
    skip reason (NO_PDF, MULTIPLE_PDFS). Else the click inside
    expect_download, the first file read into memory and deleted at once.
    A second download is deleted unread by note_downloads. Never the preview
    window."""
    names = attachment_names(window)
    if len(names) != 1 or not names[0].lower().endswith(".pdf"):
        return None
    try:
        with page.expect_download(timeout=wait.LOAD_TIMEOUT_MS) as info:
            guard.act("download_attachment", window, _download_links(window))
        download = info.value
        try:
            data = Path(download.path()).read_bytes()
        finally:
            download.delete()
        downloaded = download.suggested_filename
    except (PlaywrightError, OSError):
        raise UnexpectedScreen("PDF did not download") from None
    if downloaded != names[0]:
        raise UnexpectedScreen("download not the linked file")
    return Pdf(file_name=downloaded, data=data)


@contextmanager
def note_downloads(page: Page, folder: Path) -> Iterator[None]:
    """One Note's downloads: when the Note ends, even by an exception, every
    download it fired is deleted and the folder emptied (D2)."""
    seen: list[Download] = []

    def record(download: Download) -> None:
        seen.append(download)

    page.on("download", record)
    try:
        yield
    finally:
        page.remove_listener("download", record)
        for download in seen:
            try:
                download.delete()
            except PlaywrightError:
                pass
        for path in folder.rglob("*"):
            if path.is_file():
                path.unlink(missing_ok=True)


# Project reads (rows 06, 07, 10, 25, 26)

SELECT_TASK = "-- Select Task --"
NAMED_TASK_OPTION = re.compile(r"^\((tsk_\d+)\) \[(.+)\]$")  # any name (row 35)
# Any task's option, its Task Name and a Variation's included (row 35).
_ANY_TASK_OPTION = re.compile(r"(?:↳ ?)?\((tsk_\d+)(?: Variation)?\) ")


def task_rows(window: Locator) -> list[list[str]]:
    """The Tasks table's rows as cell texts (header and details rows), in one
    call: a row's innerText holds its cells separated by tabs. Seam 2 (6 Nov
    2026): one call per row took 8-11 s for 74 rows, too slow for the
    settled read's 15 s, and W2 stopped with NO_NEW_TASK."""
    try:
        return [
            [c.strip() for c in text.split("\t")]
            for text in window.locator("tbody tr").all_inner_texts()
        ]
    except PlaywrightError:
        raise UnexpectedScreen("task table not readable") from None


def settled_tasks(window: Locator, name: str = COMPACTION_TEST) -> dict[str, str]:
    """Task number -> Status of every task called `name`, from the settled
    table (settled_project_tasks)."""
    return {
        task.task_no: task.status
        for task in settled_project_tasks(window, (name,))
        if task.name == name
    }


def settled_project_tasks(
    window: Locator, names: Sequence[str] = (COMPACTION_TEST,)
) -> tuple[ProjectTask, ...]:
    """Every task (task 9.8), from a settled table: the window shows before
    its task rows render (row 10, live S6), so an empty read can't be told
    from "no tasks". Tasks count once two reads in a row are equal and their
    numbers match the select's options (decisions, 3 Nov 2026, M4 gate), for
    the tasks of `names`: Compaction Test, and Base Cut Inspection when the
    PO orders one (decisions, 17 Dec 2026). The rows and the options render
    together and an empty project shows nothing else (probe, 4 Nov 2026), so
    "no such task" counts only when every read for the full 15 s shows none
    and matches the select; the last two of those reads must then be equal,
    and are the answer. Otherwise after 15 s UnexpectedScreen."""
    whole_reads: list[tuple[ProjectTask, ...]] = []
    none_throughout = True

    def read() -> tuple[ProjectTask, ...] | None:
        """The tasks once the table is whole, else None."""
        nonlocal none_throughout
        try:
            tasks = task_table.project_tasks(task_rows(window), names)
            named = {t.task_no for t in tasks if t.name in names}
            whole = named == _named_task_options(window, names)
        except (UnexpectedScreen, PlaywrightError):
            tasks, named, whole = (), set(), False  # a half-rendered row
        if not (whole and not named):
            none_throughout = False
        else:
            whole_reads.append(tasks)
        return tasks if whole else None

    def has_one(tasks: tuple[ProjectTask, ...]) -> bool:
        return any(task.name in names for task in tasks)

    tasks = wait.settled(wait.within(window.page), read, has_one)
    if tasks is not None:
        return tasks
    if none_throughout and (
        len(whole_reads) == 1 or whole_reads[-1] == whole_reads[-2]
    ):
        return whole_reads[-1]
    raise UnexpectedScreen("task table did not settle")


def _named_task_options(window: Locator, names: Sequence[str]) -> set[str]:
    """The numbers of the top-level tasks named one of `names` in the
    window's "-- Select Task --" select (row 35: `(tsk_<n>) [<task>]`; a
    Variation's `↳ (tsk_<n> Variation) [<task>]` never matches)."""
    options = set()
    for text in _task_options(window):
        match = NAMED_TASK_OPTION.fullmatch(text)
        if match and match.group(2) in names:
            options.add(match.group(1))
    return options


def _task_options(window: Locator) -> list[str]:
    """The "-- Select Task --" select's option texts, whitespace collapsed."""
    placeholder = window.page.locator("option").filter(has_text=_exact(SELECT_TASK))
    select = window.locator("select").filter(has=placeholder)
    if select.count() != 1:
        raise UnexpectedScreen("task select not found once")
    options = select.locator("option").all_inner_texts()
    return [" ".join(text.split()) for text in options]


def creator_rows(window: Locator) -> tuple[CreatorRow, ...] | None:
    """Every task and Variation with its creator (`tasks.creator_rows`) from
    a settled table: two equal reads in a row whose numbers are exactly those
    the task select lists. None when that doesn't come in time: a task the
    table didn't give could be the previous one (Joey, 23 Dec 2026). No task
    at all is () only when the list has loaded (`_no_task_loaded`). Call it
    after `settled_project_tasks`, as `_lookup_and_window` does: with no such
    task that waits its full 15 s, the main protection against a slow list."""

    def read() -> tuple[CreatorRow, ...] | None:
        try:
            found = task_table.creator_rows(task_rows(window))
            options = map(_ANY_TASK_OPTION.match, _task_options(window))
            listed = {match.group(1) for match in options if match}
            if not found and not _no_task_loaded(window):
                return None
        except (UnexpectedScreen, PlaywrightError):
            return None  # a half-rendered row
        return found if {row.task_no for row in found} == listed else None

    return wait.settled(wait.within(window.page), read, lambda _: True)


def _no_task_loaded(window: Locator) -> bool:
    """The task list has loaded and is empty (row 10): by the page's source,
    the body holds a row template until the tasks' rows replace it, so a body
    with no row has been filled, with none. Exactly one such table, and
    nothing but the placeholder in the task select."""
    tables = [
        table
        for table in window.locator("table").all()
        if _is_task_header(table.locator("thead th").all_inner_texts())
    ]
    return (
        len(tables) == 1
        and tables[0].locator("tbody").count() == 1
        and tables[0].locator("tbody tr").count() == 0
        and _task_options(window) == [SELECT_TASK]
    )


def _is_task_header(cells: Sequence[str]) -> bool:
    """The task table's header row, by its mapped first two and last cells."""
    names = [" ".join(cell.split()) for cell in cells]
    return names[:2] == ["Lodged By", "Task Creator"] and names[-1] == "Status"


VariationRead = tuple[tuple[ProjectTask, ...], tuple[TaskWithVariations, ...]]


def settled_variation_tasks(window: Locator, names: Sequence[str]) -> VariationRead:
    """Agent 3's peek (task 10.9): every task and Agent 3's Tasks read
    (`tasks.tasks_with_variations`), both from the same rows of one settled
    table. The settling rule is settled_project_tasks's, keyed on the
    tasks named one of `names` (Agent 3's target tasks) against the
    select's options of those names instead of on Compaction Test: a
    project with a target task settles once two reads agree, without the
    full 15 s a project with no Compaction Test would cost (10.6
    carry-over); with none, only after the full wait, as there. B1's and
    Summit's read stays settled_project_tasks."""
    whole_reads: list[VariationRead] = []
    none_throughout = True

    def read() -> VariationRead | None:
        """Both reads once the table is whole, else None."""
        nonlocal none_throughout
        try:
            rows = task_rows(window)
            both = (
                task_table.project_tasks(rows),
                task_table.tasks_with_variations(rows),
            )
            targets = {t.task_no for t in both[1] if t.name in names}
            whole = targets == _named_task_options(window, names)
        except (UnexpectedScreen, PlaywrightError):
            both, targets, whole = ((), ()), set(), False  # a half-rendered row
        if not (whole and not targets):
            none_throughout = False
        else:
            whole_reads.append(both)
        return both if whole else None

    def has_target(both: VariationRead) -> bool:
        return any(task.name in names for task in both[1])

    both = wait.settled(wait.within(window.page), read, has_target)
    if both is not None:
        return both
    if none_throughout and (
        len(whole_reads) == 1 or whole_reads[-1] == whole_reads[-2]
    ):
        return whole_reads[-1]
    raise UnexpectedScreen("task table did not settle")


def find_project(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    internal_no: str,
    rule: ProjectRule,
) -> Skip | str:
    """Step 8's search alone, before B1 takes the Note (decisions, 15 Dec
    2026, project check before the take): the pln the client's `rule`
    matches, else its Skip. Read only: no project is opened."""
    _, search_rows, more_pages = _search_projects(
        guard, page, base_url, username, password, internal_no
    )
    return rule.match(search_rows, more_pages, internal_no)


def project_lookup(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    internal_no: str,
    rule: ProjectRule,
    *,
    variation_targets: Sequence[str] = (),
    task_names: Sequence[str] = (COMPACTION_TEST,),
) -> MySysLookup:
    """Steps 8-10's reads (see _lookup_and_window). `variation_targets`:
    Agent 3's target task names; the Tasks read then settles on them and
    fills `variation_tasks` from the same rows (task 10.9), and each live
    task of those names gets its Stage Table's Certify Analysis person read
    (`certified_by`; Joey, 14 Dec 2026), read only. For a rule that asks
    (Summit's Agent 2) each live task of `task_names`, the tasks the PO
    orders, gets its PO Number read (`task_pos`; decisions, 15 and 17 Dec
    2026), read only too; the Tasks read settles on those names and
    Compaction Test."""
    lookup, _ = _lookup_and_window(
        guard,
        page,
        base_url,
        username,
        password,
        internal_no,
        rule,
        variation_targets=variation_targets,
        certifiers=bool(variation_targets),
        settle_names=tuple(dict.fromkeys((COMPACTION_TEST, *task_names))),
        pos_names=task_names if rule.reads_task_pos else (),
    )
    return lookup


def reopen_project(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    proceed: Proceed,
    rule: ProjectRule,
    *,
    task: NewTask | None = None,
) -> Locator:
    """W1's reopen (the assignee check reloaded, so step 10's window is
    gone), and C1's: the same reads as step 10, and the project must still be
    the one decided: the client's `rule` matches the Proceed's pln, its judge
    of the opened project (Client Internal No. for B1) passes, the settled
    tasks of the name being made (`task`; None: the Proceed's first) are
    those step 10 saw (none created meanwhile), the live ones among them are
    those step 10 read with another PO (none for B1) and still show it (read
    again for a rule that `reads_task_pos`: a person may have corrected one
    to this PO, or put a Variation under it; then the task numbers once
    more, as those reads take seconds), and the rule's recheck passes
    (Summit: a previous-task row's creator unchanged, decisions 23 Dec 2026).
    Any mismatch -> WriteNotStarted."""
    from po_agent.mysys import task_po  # it imports this module

    task = task or proceed.new_tasks[0]
    lookup, window = _lookup_and_window(
        guard,
        page,
        base_url,
        username,
        password,
        proceed.internal_no,
        rule,
        decided_pln=proceed.pln,
        settle_names=proceed.settle_names,
    )
    if window is None or rule.judge(lookup, proceed.internal_no) != proceed.pln:
        raise WriteNotStarted("project not as decided", step="W1")
    statuses = {
        t.task_no: t.status for t in lookup.project_tasks if t.name == task.name
    }
    if set(statuses) != set(task.existing_task_nos):
        raise WriteNotStarted("project tasks changed since step 10", step="W1")
    # Step 10 passed, so each was Cancelled or read with another PO; a
    # Cancelled one live again (Undo Cancellation meanwhile) was not read and
    # could make this booking a duplicate.
    live = task_table.live_tasks(statuses)
    decided = tuple(po for po in task.other_pos if po.task_no in live)
    if not set(live) <= {po.task_no for po in task.other_pos}:
        raise WriteNotStarted("project tasks changed since step 10", step="W1")
    if not rule.recheck(lookup, proceed):
        raise WriteNotStarted("project changed since the decision", step="W1")
    if rule.reads_task_pos and live:
        read = task_po.task_pos(guard, page, window, proceed.pln, live, task.name)
        if read != decided:
            raise WriteNotStarted("project tasks changed since step 10", step="W1")
        # A person may have added a task, or undone a cancellation, meanwhile.
        now = settled_tasks(window, task.name)
        if set(now) != set(task.existing_task_nos) or not (
            set(task_table.live_tasks(now)) <= set(live)
        ):
            raise WriteNotStarted("project tasks changed since step 10", step="W1")
    return window


def reopen_variation_project(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    pln: str,
    internal_no: str,
    rule: ProjectRule,
    names: Sequence[str],
) -> tuple[Locator, tuple[TaskWithVariations, ...]]:
    """Agent 3's V1 reopen (task 10.10): the peek's reads again, the Tasks
    read settled on the target task `names`; the project must still be the
    one decided (the client's `rule` matches and judges it `pln`), else
    WriteNotStarted. Returns the project window and Agent 3's Tasks read;
    the booker rechecks the target task against the peek's."""
    lookup, window = _lookup_and_window(
        guard,
        page,
        base_url,
        username,
        password,
        internal_no,
        rule,
        decided_pln=pln,
        variation_targets=names,
    )
    if window is None or rule.judge(lookup, internal_no) != pln:
        raise WriteNotStarted("project not as decided", step="V1")
    return window, lookup.variation_tasks


def recheck_hold(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    booked: Booking,
    rule: ProjectRule,
) -> "HoldState":
    """The hold re-check of one earlier booking (decisions, 11 Nov 2026,
    hold re-check), read only: step 8's reads (reload, Projects search by
    the internal number, the client's match `rule`, the project opened by its pln
    link), then the task's row (booking.read_hold). A project that no longer
    matches, or matches another pln, is "not_found". A screen not as mapped
    is UnexpectedScreen, as in every read."""
    from po_agent.mysys import booking  # booking imports this module

    lookup, window = _lookup_and_window(
        guard,
        page,
        base_url,
        username,
        password,
        booked.internal_no,
        rule,
        settle_names=(booked.task_name,),
    )
    if window is None or rule.judge(lookup, booked.internal_no) != booked.pln:
        return "not_found"
    return booking.read_hold(window, booked.task_id, booked.task_name)


def _search_projects(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    internal_no: str,
) -> tuple[Locator, tuple[SearchRow, ...], bool]:
    """Reload, Project -> Projects, the demo's search (Enter): the Projects
    panel, every row on page 1, and whether there are more pages."""
    from po_agent.mysys import booking  # booking imports this module

    reload_home(guard, page, base_url, username, password)
    panel = booking.open_projects(guard, page)
    rows, pages = booking.search_project_rows(guard, page, panel, internal_no)
    try:
        search_rows = tuple(
            SearchRow(
                pln=row["Project No."],
                client_ref_no=row["Client Ref No."],
                company=row["Company"],
                # Not shown: "", so the row is kept (Summit drops Cancelled).
                status=row.get("Status", ""),
            )
            for row in rows
        )
    except KeyError:
        raise UnexpectedScreen("Projects columns not recognised") from None
    return panel, search_rows, pages > 1


def _lookup_and_window(
    guard: ActionGuard,
    page: Page,
    base_url: str,
    username: str,
    password: str,
    internal_no: str,
    rule: ProjectRule,
    *,
    decided_pln: str | None = None,
    variation_targets: Sequence[str] = (),
    certifiers: bool = False,
    settle_names: Sequence[str] = (COMPACTION_TEST,),
    pos_names: Sequence[str] = (),
) -> tuple[MySysLookup, Locator | None]:
    """Steps 8-10's reads: reload (the Note window would cover the results, row 25),
    Project -> Projects, the demo's search (Enter), every row on page 1; the
    client's `rule.match` chooses the row, opened by its pln link; then its Client
    Internal No., Address and tasks, settled on `settle_names` (every name; B1's
    Compaction Test ones in `tasks`). With no single match nothing is opened, the
    project fields stay empty and the window is None. With `decided_pln` (W1's
    reopen), a match that isn't it is WriteNotStarted before anything is opened.
    With `variation_targets` (Agent 3's peek), settled_variation_tasks; with
    `certifiers` too, each live target task's Stage Table read last
    (`stage_table.certified_by`), after the project's own fields; with `pos_names`
    (Summit's peek), each live task's PO Number instead, one name after the other
    (`task_po.task_pos`); once a task of one name is not read, the next names are
    not read either. Both open tasks in the project's window, so it is not to be
    used after them."""
    from po_agent.mysys import (
        booking,  # booking imports this module
        stage_table,  # it imports this module
        task_po,  # it imports this module
    )

    panel, search_rows, more_pages = _search_projects(
        guard, page, base_url, username, password, internal_no
    )
    pln = rule.match(search_rows, more_pages, internal_no)
    if isinstance(pln, Skip):
        return MySysLookup(search_rows=search_rows, more_pages=more_pages), None
    if decided_pln is not None and pln != decided_pln:
        raise WriteNotStarted("project not as decided", step="W1")
    project = booking.open_project(guard, page, panel, pln)
    variation_tasks: tuple[TaskWithVariations, ...] = ()
    if variation_targets:
        project_tasks, variation_tasks = settled_variation_tasks(
            project, variation_targets
        )
    else:  # B1's and Summit's read
        project_tasks = settled_project_tasks(project, settle_names)
    project_internal_no = booking.client_internal_no(project)
    address = _labelled(project, "Address:")
    # Row 07's Client block and every task's creator, only for a rule that
    # takes its creator from them (Summit's Agent 2; decisions, 23 Dec 2026).
    project_creator, creators = "", None
    if rule.reads_project_creator:
        project_creator = _labelled(project, "Project Creator:")
        creators = creator_rows(project)
    certified_by: tuple[StageCertifier, ...] = ()
    if certifiers:  # Agent 3's peek: read only (Joey, 14 Dec 2026)
        live = [
            task
            for task in variation_tasks
            if task.name in variation_targets
            and task.status.strip() != task_table.CANCELLED
        ]
        certified_by = stage_table.certified_by(guard, page, project, pln, live)
    task_pos: tuple[TaskPo, ...] = ()
    for name in pos_names:  # Summit's peek: read only (15 Dec 2026)
        statuses = {t.task_no: t.status for t in project_tasks if t.name == name}
        live_nos = task_table.live_tasks(statuses)
        read = task_po.task_pos(guard, page, project, pln, live_nos, name)
        task_pos += read
        if len(read) != len(live_nos):
            break  # the window is not known to be the project's
    lookup = MySysLookup(
        search_rows=search_rows,
        more_pages=more_pages,
        project_internal_no=project_internal_no,
        address=address,
        project_creator=project_creator,
        creator_rows=creators,
        project_tasks=project_tasks,
        task_pos=task_pos,
        variation_tasks=variation_tasks,
        certified_by=certified_by,
    )
    return lookup, project
