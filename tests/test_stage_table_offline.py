# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""Agent 3's Stage Table read at the peek, on a fake page (Joey, 14 Dec 2026;
`mysys.stage_table.certified_by`).

Headless Chromium on local HTML (page.set_content), offline: a Summit
project window whose Tasks table holds each target task's header row and
details row (row 35). Clicking a details row's Task Creator cell turns the
window into the task's view (heading `TSK_<n> PLN_<n> ...`, the "-- Select
Task --" select, the tab buttons Certify Form, Stage Table, Communication,
Documents, Result, Log, Timesheet, Dev Comm); its Stage Table button shows,
300 ms later, a table headed Stage ... Completed By; choosing "-- Select
Task --" shows the project again. Tests never act on the page themselves
(guard_check.py). Every value is fake but the staff names SPEC lets us
commit (Lalji Valani, Punit Kerai).

Per target task, read only: the Task Creator cell (open_new_task_detail),
Stage Table (open_stage_table), back to the project (back_to_project). The
rows whose Stage is exactly "Certify Analysis": none -> "", one Completed
By (whitespace collapsed) -> it, two different -> not read. A task whose
window, tab or table never shows is left out, and no later task is read.
"""

import html
import json
from collections.abc import Iterator

import pytest
from fakes.browser import BOOKING_LOAD_MS, set_load_timeout
from playwright.sync_api import Browser, Page
from playwright.sync_api import Error as PlaywrightError
from pydantic import ValidationError

from po_agent.core.models import StageCertifier, TaskWithVariations
from po_agent.mysys import booking, stage_table
from po_agent.mysys.guard import ActionGuard

pytestmark = pytest.mark.usefixtures("short_waits")

PLN = "pln_20001"
CREATOR = "Fake Creator"  # each task's Task Creator
RESIDENTIAL = "Residential Analysis"
SITE = "Site Classification & Footing Details"
CLOSE = '<div><span title="Close">close</span></div>'
TABS = [
    "Certify Form",
    "Stage Table",
    "Communication",
    "Documents",
    "Result",
    "Log",
    "Timesheet",
    "Dev Comm",
]
COLUMNS = [
    "Stage",
    "Project",
    "Task",
    "Client",
    "Stage Owner",
    "Days",
    "Stage Status",
    "Task Status",
    "Sales Type",
    "Start Date",
    "Complete Date",
    "Completed By",
]
# A finished task's stages as live lists them, Certify Analysis among them.
LALJI = [
    ("New Project", "Fake Admin"),
    ("Under Analysis", "Fake Engineer"),
    ("Certify Analysis", "Lalji Valani"),
    ("Certification Passed", "Fake Admin"),
]
READ_ONE = ["open_new_task_detail", "open_stage_table", "back_to_project"]


def task(task_no: str, name: str = RESIDENTIAL) -> TaskWithVariations:
    return TaskWithVariations(
        task_no=task_no,
        name=name,
        status="Certification Passed",
        task_creator=CREATOR,
        owner="Punit Kerai",
        variation_button=True,
        variations=(),
    )


RA = task("tsk_300002")
SC = task("tsk_300003", SITE)


def details_cells(click: str) -> str:
    """A details row's 10 live cells (row 35): Task Creator, the second,
    opens the task."""
    cells = [
        "Fake Admin",
        CREATOR,
        "02 Dec",
        "Fake Company",
        "Certification Passed",
        "Punit Kerai",
        "5",
        "0",
        "09 Dec",
        "Certification Passed",
    ]
    return "".join(
        f'<td onclick="{click}">{html.escape(c)}</td>'
        if i == 1
        else f"<td>{html.escape(c)}</td>"
        for i, c in enumerate(cells)
    )


def fake_project(
    stages: dict[str, list[tuple[str, str]] | None],
    *,
    header_cells: str = "th",
    names: dict[str, str] | None = None,
    late_ms: int = 0,
) -> str:
    """The project window with one header and details row per task in
    `stages` (task number -> its Stage Table rows as (Stage, Completed By);
    None: the table never shows). `header_cells`: the table's header row as
    th or td cells."""
    names = names or {}
    rows = "".join(
        f"<tr><td><span>({no})</span> <span>| {html.escape(names.get(no, RESIDENTIAL))}</span> <button>Variation</button><button>Unassign</button></td></tr>"
        f"<tr>{details_cells(f'openTask(&quot;{no}&quot;)')}</tr>"
        for no in stages
    )
    options = "".join(
        f"<option>({no}) [{html.escape(names.get(no, RESIDENTIAL))}]</option>"
        for no in stages
    )
    tabs = "".join(
        f'<button onclick="openTab(&quot;{t}&quot;)">{t}</button>' for t in TABS
    )
    data = json.dumps(
        {"stages": stages, "columns": COLUMNS, "cell": header_cells, "late": late_ms}
    )
    return f"""
<div id="project"><div>
  <h3 id="heading">{PLN} Fake Company Lot 1 Fake Street</h3>
  <select id="task_select" onchange="chosen(this.value)"><option selected>-- Select Task --</option>{options}</select>
  <div id="tabs"><button>Tasks</button><button>Documents</button><button>Create New Task</button></div>
  <div id="tasks"><table><tbody>{rows}</tbody></table></div>
  <div id="task_view" hidden><div id="task_tabs">{tabs}</div><div id="tab_content"></div></div>
</div>{CLOSE}</div>
<script>
const FAKE = {data};
const byId = (id) => document.getElementById(id);
let current = null;
function openTask(task) {{
  current = task;
  byId('heading').textContent = 'TSK_' + task.slice(4) + ' PLN_{PLN[4:]} Fake Company Lot 1 Fake Street';
  byId('task_select').selectedIndex = Object.keys(FAKE.stages).indexOf(task) + 1;
  byId('tabs').hidden = true;
  byId('tasks').hidden = true;
  byId('tab_content').innerHTML = '';
  byId('task_view').hidden = false;
}}
function openTab(name) {{
  document.body.dataset.tabs = (document.body.dataset.tabs || '') + name + ';';
  if (name !== 'Stage Table') return;
  const rows = FAKE.stages[current];
  if (rows === null) return;
  const cell = FAKE.cell;
  setTimeout(() => {{
    const head = '<tr>' + FAKE.columns.map((c) => '<' + cell + '>' + c + '</' + cell + '>').join('') + '</tr>';
    const body = rows.map(([stage, by]) =>
      '<tr><td>' + stage + '</td><td>PLN_{PLN[4:]}</td><td>' + current.toUpperCase() + '</td><td>Fake Company</td>'
      + '<td>Fake Engineer</td><td>2</td><td>Complete</td><td>Certification Passed</td><td>Fake Sales</td>'
      + '<td>01/12/2026</td><td>02/12/2026</td><td>' + by + '</td></tr>').join('');
    const first = FAKE.late ? '' : body;
    byId('tab_content').innerHTML = cell === 'th'
      ? '<table><thead>' + head + '</thead><tbody id="stage_rows">' + first + '</tbody></table>'
      : '<table><tbody id="stage_rows">' + head + first + '</tbody></table>';
    if (FAKE.late) setTimeout(() => byId('stage_rows').insertAdjacentHTML('beforeend', body), FAKE.late);
  }}, 300);
}}
function chosen(value) {{
  if (value !== '-- Select Task --') return;
  current = null;
  byId('heading').textContent = '{PLN} Fake Company Lot 1 Fake Street';
  byId('task_view').hidden = true;
  byId('tab_content').innerHTML = '';
  byId('tabs').hidden = false;
  byId('tasks').hidden = false;
}}
</script>"""


# `browser` is tests/conftest.py's: one headless Chromium per module.


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(10_000)  # a loaded CI box (decisions, 14 Dec 2026)
    yield page
    page.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


def actions(guard: ActionGuard) -> list[str]:
    return [action for action, _ in guard.history]


def read(page: Page, guard: ActionGuard, tasks, stages, **fake):
    page.set_content(fake_project(stages, **fake))
    project = booking.project_window(page, PLN)
    return stage_table.certified_by(guard, page, project, PLN, tasks)


@pytest.mark.parametrize(
    ("rows", "completed_by"),
    [
        (LALJI, "Lalji Valani"),
        # Whitespace collapsed, as every read.
        ([("Certify Analysis", "  Lalji   Valani ")], "Lalji Valani"),
        ([("Certify Analysis", "Fake Engineer")], "Fake Engineer"),
        # No Certify Analysis row: nobody.
        ([("New Project", "Fake Admin"), ("Under Analysis", "Lalji Valani")], ""),
        # Its Completed By blank: nobody.
        ([("Under Analysis", "Fake Engineer"), ("Certify Analysis", "")], ""),
        # The Stage exactly "Certify Analysis": a longer one is another stage.
        ([("Re-Certify Analysis", "Lalji Valani")], ""),
        # The same person twice is one.
        (
            [
                ("Certify Analysis", "Lalji Valani"),
                ("Certify Analysis", "Lalji Valani"),
            ],
            "Lalji Valani",
        ),
    ],
    ids=[
        "lalji-among-other-stages",
        "whitespace",
        "someone-else",
        "no-certify-row",
        "blank",
        "exact-stage",
        "same-twice",
    ],
)
def test_the_certify_analysis_row_s_completed_by_is_read(
    rows, completed_by, page, guard
):
    got = read(page, guard, (RA,), {"tsk_300002": rows})

    assert got == (StageCertifier(task_no="tsk_300002", completed_by=completed_by),)
    # Read only: the task opened, its Stage Table, back to the project.
    assert actions(guard) == READ_ONE
    assert booking.project_window(page, PLN).is_visible()


def test_a_header_row_of_td_cells_is_read_as_well(page, guard):
    got = read(page, guard, (RA,), {"tsk_300002": LALJI}, header_cells="td")

    assert got == (StageCertifier(task_no="tsk_300002", completed_by="Lalji Valani"),)


def test_a_stage_table_showing_its_header_and_no_stage_row_is_not_read(page, guard):
    # Not "no Certify Analysis row": its rows may not have rendered yet
    # (PR review, 14 Dec 2026), so nothing names the person.
    assert read(page, guard, (RA,), {"tsk_300002": []}) == ()


def test_stage_rows_shown_after_the_header_are_waited_for(page, guard, monkeypatch):
    # The rows land 1.8 s after the click: the 2 s short wait left a loaded
    # CI box no room (CI, 14 Dec 2026), so this test waits as live does, for
    # longer than the rows take (decisions, 15 Dec 2026).
    set_load_timeout(monkeypatch, BOOKING_LOAD_MS)
    got = read(page, guard, (RA,), {"tsk_300002": LALJI}, late_ms=1500)

    assert got == (StageCertifier(task_no="tsk_300002", completed_by="Lalji Valani"),)


def test_a_read_that_fails_for_a_moment_is_read_again(page, guard, monkeypatch):
    # A Playwright error inside one read (the table re-rendering on a slow
    # MySys) is "not settled yet", as wait.settled asks of its read, never
    # the task not read (PR 329's CI flake, 15 Dec 2026).
    cells = stage_table._cells
    calls = []

    def fails_once(row):
        calls.append(row)
        if len(calls) == 1:
            raise PlaywrightError("Element is not attached to the DOM")
        return cells(row)

    monkeypatch.setattr(stage_table, "_cells", fails_once)

    got = read(page, guard, (RA,), {"tsk_300002": LALJI})

    assert got == (StageCertifier(task_no="tsk_300002", completed_by="Lalji Valani"),)
    assert actions(guard) == READ_ONE


def test_two_certify_analysis_rows_with_different_people_are_not_read(page, guard):
    rows = [("Certify Analysis", "Lalji Valani"), ("Certify Analysis", "Fake Engineer")]

    assert read(page, guard, (RA,), {"tsk_300002": rows}) == ()


def test_a_stage_table_that_never_shows_is_not_read(page, guard):
    assert read(page, guard, (RA,), {"tsk_300002": None}) == ()
    assert actions(guard)[:2] == ["open_new_task_detail", "open_stage_table"]
    assert set(actions(guard)) <= set(READ_ONE)


def test_two_tasks_are_read_in_order(page, guard):
    stages = {
        "tsk_300003": [("Certify Analysis", "Fake Engineer")],
        "tsk_300002": LALJI,
    }
    names = {"tsk_300003": SITE}

    got = read(page, guard, (SC, RA), stages, names=names)

    assert got == (
        StageCertifier(task_no="tsk_300003", completed_by="Fake Engineer"),
        StageCertifier(task_no="tsk_300002", completed_by="Lalji Valani"),
    )
    assert actions(guard) == READ_ONE * 2
    assert page.locator("body").get_attribute("data-tabs") == "Stage Table;Stage Table;"


def test_a_task_whose_read_fails_stops_the_reads_after_it(page, guard):
    # The first task's Stage Table never shows: neither it nor the next is
    # read, and the next task is never opened.
    stages = {"tsk_300003": None, "tsk_300002": LALJI}

    got = read(page, guard, (SC, RA), stages, names={"tsk_300003": SITE})

    assert got == ()
    assert actions(guard).count("open_new_task_detail") == 1
    assert actions(guard).count("open_stage_table") == 1


def test_a_certifier_s_task_number_is_a_task_s():
    with pytest.raises(ValidationError):
        StageCertifier(task_no="300002", completed_by="Lalji Valani")
