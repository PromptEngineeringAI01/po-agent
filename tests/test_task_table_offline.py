# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""The settled task table (task 4.1; decisions, 3 Nov 2026, M4 gate), offline.

Headless Chromium on a local fake of the project window (page.set_content),
offline: no site is touched. Row 10 and live S6: the window shows before its
task rows render, so an empty read can't be told from "no tasks". The table
is read until two reads in a row are equal and its Compaction Test numbers
equal the `[Compaction Test]` options of the window's "-- Select Task --"
select (one option per task, cancelled ones too), else UnexpectedScreen.
Step 10 (`project_lookup`) and the W1 reopen use the same read. Values are
fake.
"""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Locator, Page

from po_agent.core.errors import UnexpectedScreen
from po_agent.core.models import CreatorRow, ProjectTask
from po_agent.mysys import booking, driver, tasks, wait

AGENT = "Agent 1 (MySys Only)"
CLOSE = '<div><span title="Close">close</span></div>'
ROWS = f"""
<tr><td><div><span>(tsk_200001) | Compaction Test</span><button>Undo Cancellation</button></div></td></tr>
<tr><td>{AGENT}</td><td>Perth Scheduling</td><td>Cancelled</td></tr>
<tr><td><div><span>(tsk_200002) | Compaction Test</span><div><button>Cancel</button><button>Hold</button></div></div></td></tr>
<tr><td>{AGENT}</td><td>Perth Scheduling</td><td>New Project</td></tr>
"""
BOTH = ("tsk_200001", "tsk_200002")


# `browser` is tests/conftest.py's: one headless Chromium per module.


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(2000)
    yield page
    page.close()


def project_page(*, options: tuple[str, ...], rows: str, late_ms: int | None) -> str:
    """The project window; its rows arrive `late_ms` after it shows (None:
    never)."""
    choices = "".join(
        f"<option>({task}) [Compaction Test]</option>" for task in options
    )
    later = (
        f"setTimeout(() => {{ document.getElementById('tasks').innerHTML = `{rows}`; }}, {late_ms});"
        if late_ms is not None
        else ""
    )
    return f"""
<div><div>
  <h3>pln_10001 B1 Homes Sample Lane, Sampleville WA 6000</h3>
  <select><option selected>-- Select Task --</option>{choices}</select>
  <ul><li><strong>Client Internal No.:</strong> <span>2600001B</span></li></ul>
  <button>Create New Task</button>
  <table><tbody id="tasks"></tbody></table>
</div>{CLOSE}</div>
<script>{later}</script>"""


def test_rows_that_render_after_the_window_are_waited_for(page):
    page.set_content(project_page(options=BOTH, rows=ROWS, late_ms=600))
    window = booking.project_window(page, "pln_10001")

    tasks = driver.settled_tasks(window)

    assert tasks == {"tsk_200001": "Cancelled", "tsk_200002": "New Project"}


def test_an_empty_table_while_the_select_lists_a_task_is_an_unexpected_screen(
    page, monkeypatch
):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 1500)
    page.set_content(project_page(options=("tsk_200001",), rows="", late_ms=None))
    window = booking.project_window(page, "pln_10001")

    with pytest.raises(UnexpectedScreen):
        driver.settled_tasks(window)


@pytest.mark.usefixtures("short_waits")
def test_a_project_with_no_tasks_reads_as_none(page):
    page.set_content(project_page(options=(), rows="", late_ms=None))
    window = booking.project_window(page, "pln_10001")

    assert driver.settled_tasks(window) == {}


def test_the_table_is_read_in_one_call_with_the_same_cells(page, monkeypatch):
    # Seam 2, 6 Nov 2026: with 25 tasks (74 rows) a read of one call per row
    # took 8-11 s, so the settled read never got two equal reads in its 15 s
    # and W2 stopped with NO_NEW_TASK. One call reads every row's cells
    # (innerText, cells split on tabs); a row of one empty cell stays [""].
    spacer = "<tr><td></td></tr>"
    page.set_content(project_page(options=BOTH, rows=ROWS + spacer, late_ms=0))
    window = booking.project_window(page, "pln_10001")
    page.wait_for_timeout(100)
    calls = []
    real = Locator.all_inner_texts

    def counted(self):
        calls.append(self)
        return real(self)

    monkeypatch.setattr(Locator, "all_inner_texts", counted)

    rows = driver.task_rows(window)

    assert len(calls) == 1
    assert rows[1] == [AGENT, "Perth Scheduling", "Cancelled"]
    assert rows[3] == [AGENT, "Perth Scheduling", "New Project"]
    assert rows[4] == [""]
    assert rows[0][0].startswith("(tsk_200001) | Compaction Test")
    assert tasks.compaction_tasks(rows) == {
        "tsk_200001": "Cancelled",
        "tsk_200002": "New Project",
    }


def test_an_empty_table_counts_as_no_tasks_only_after_the_full_wait(page, monkeypatch):
    # Probe, 4 Nov 2026: the table, its rows and the select's options render
    # together, so two equal empty reads early on prove nothing. Here both
    # arrive 1.5 s after the window shows: they must still be read.
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 3000)
    late = f"""<script>setTimeout(() => {{
      document.getElementById('tasks').innerHTML = `{ROWS}`;
      const select = document.querySelector('select');
      for (const task of {list(BOTH)}) {{
        const option = document.createElement('option');
        option.textContent = '(' + task + ') [Compaction Test]';
        select.appendChild(option);
      }}
    }}, 1500)</script>"""
    page.set_content(project_page(options=(), rows="", late_ms=None) + late)
    window = booking.project_window(page, "pln_10001")

    tasks = driver.settled_tasks(window)

    assert tasks == {"tsk_200001": "Cancelled", "tsk_200002": "New Project"}


# Refactor safety net (task 8.4; decisions, 18 Nov 2026): rows that survived
# hand-written mutants of the settled read.

FIRST_TASK = "\n".join(ROWS.strip().splitlines()[:2])


def test_rows_that_do_not_yet_match_the_select_are_not_settled(page):
    # Only tsk_200001's rows at first, while the select already lists both:
    # two equal reads of half the table must not count.
    late = f"""<script>
      document.getElementById('tasks').innerHTML = `{FIRST_TASK}`;
      setTimeout(() => {{ document.getElementById('tasks').innerHTML = `{ROWS}`; }}, 1200);
    </script>"""
    page.set_content(project_page(options=BOTH, rows="", late_ms=None) + late)
    window = booking.project_window(page, "pln_10001")

    tasks = driver.settled_tasks(window)

    assert tasks == {"tsk_200001": "Cancelled", "tsk_200002": "New Project"}


def test_a_status_that_fills_in_after_the_first_read_is_read_settled(page):
    # Live S6: the Status cell can fill in after the rows show; one whole
    # read is not yet the answer.
    early = ROWS.replace("<td>New Project</td>", "<td>Loading</td>")
    late = """<script>setTimeout(() => {
      const cells = [...document.querySelectorAll('#tasks td')];
      cells.find(cell => cell.textContent === 'Loading').textContent = 'New Project';
    }, 400)</script>"""
    page.set_content(project_page(options=BOTH, rows=early, late_ms=0) + late)
    window = booking.project_window(page, "pln_10001")

    tasks = driver.settled_tasks(window)

    assert tasks == {"tsk_200001": "Cancelled", "tsk_200002": "New Project"}


# Every task (task 9.8): the settled read also gives each task's name,
# status and Task Creator, from the same rows; the settling rule is
# unchanged (Compaction Test numbers equal the select's options).

MIXED = f"""
<tr><td><div><span>(tsk_200003) | Site Classification</span><div><button>Cancel</button><button>Hold</button></div></div></td></tr>
<tr><td>---</td><td>Fake Creator A</td><td>Certification Passed</td></tr>
{ROWS}"""


def test_every_task_is_read_settled_with_its_creator(page):
    page.set_content(project_page(options=BOTH, rows=MIXED, late_ms=600))
    window = booking.project_window(page, "pln_10001")

    assert driver.settled_project_tasks(window) == (
        ProjectTask(
            task_no="tsk_200003",
            name="Site Classification",
            status="Certification Passed",
            task_creator="Fake Creator A",
        ),
        ProjectTask(
            task_no="tsk_200001",
            name="Compaction Test",
            status="Cancelled",
            task_creator="Perth Scheduling",
        ),
        ProjectTask(
            task_no="tsk_200002",
            name="Compaction Test",
            status="New Project",
            task_creator="Perth Scheduling",
        ),
    )


@pytest.mark.usefixtures("short_waits")
def test_a_project_without_compaction_tasks_reads_its_other_tasks(page):
    # The select lists no Compaction Test, so "none" still counts only after
    # the full wait; the other tasks are then read as the table shows them.
    first = "\n".join(MIXED.strip().splitlines()[:2])
    page.set_content(project_page(options=(), rows=first, late_ms=300))
    window = booking.project_window(page, "pln_10001")

    assert driver.settled_project_tasks(window) == (
        ProjectTask(
            task_no="tsk_200003",
            name="Site Classification",
            status="Certification Passed",
            task_creator="Fake Creator A",
        ),
    )
    assert driver.settled_tasks(window) == {}


# Mutant survivors of the 9.8 rewrite (refactor safety net).

OTHER_TASK = "\n".join(MIXED.strip().splitlines()[:2])


@pytest.mark.usefixtures("short_waits")
def test_other_rows_still_changing_at_the_end_of_the_wait_are_an_unexpected_screen(
    page,
):
    # No Compaction Test task, but the other task's Status keeps changing:
    # the last read is not the answer until it equals the one before.
    ticking = """<script>let n = 0; setInterval(() => {
      const cells = [...document.querySelectorAll('#tasks td')];
      cells[cells.length - 1].textContent = 'Loading ' + (n++);
    }, 30)</script>"""
    page.set_content(project_page(options=(), rows=OTHER_TASK, late_ms=0) + ticking)
    window = booking.project_window(page, "pln_10001")

    with pytest.raises(UnexpectedScreen):
        driver.settled_project_tasks(window)


@pytest.mark.usefixtures("short_waits")
def test_a_compaction_task_after_other_tasks_is_still_waited_for(page):
    # Another task shows first, the Compaction Test rows and their option a
    # second later: "no Compaction Test task" counts only after the full
    # wait, whatever else the table shows.
    late = f"""<script>setTimeout(() => {{
      document.getElementById('tasks').innerHTML = `{MIXED}`;
      const select = document.querySelector('select');
      for (const task of {list(BOTH)}) {{
        const option = document.createElement('option');
        option.textContent = '(' + task + ') [Compaction Test]';
        select.appendChild(option);
      }}
    }}, 1000)</script>"""
    page.set_content(project_page(options=(), rows=OTHER_TASK, late_ms=0) + late)
    window = booking.project_window(page, "pln_10001")

    assert driver.settled_tasks(window) == {
        "tsk_200001": "Cancelled",
        "tsk_200002": "New Project",
    }


# --- the creator read (Joey, 23 Dec 2026): the select says it is whole ---------


def creator_page(options: tuple[str, ...], *, status: str = "Certification Passed"):
    def cells(creator: str, shown: str) -> str:
        middle = "<td>x</td>" * 7
        return f"<tr><td>---</td><td>{creator}</td>{middle}<td>{shown}</td></tr>"

    rows = (
        "<tr><td><div><span>(tsk_300001) 123456 FAKE JOB | Letter</span></div></td></tr>"
        + cells("Fake Creator A", "Certification Passed")
        + "<tr><td><div><span>↳</span> <span>Variation</span> <span>(tsk_300002 Variation)</span></div></td></tr>"
        + cells("Fake Creator B", status)
    )
    choices = "".join(f"<option>{text}</option>" for text in options)
    page = project_page(options=(), rows=rows, late_ms=0)
    return page.replace(
        "-- Select Task --</option>", f"-- Select Task --</option>{choices}"
    )


TASK_OPTION = "(tsk_300001) 123456 FAKE JOB [Letter]"
VARIATION_OPTION = "&nbsp;&nbsp;↳ (tsk_300002 Variation) [Letter]"


def read_creators(page, html: str):
    page.set_content(html)
    return driver.creator_rows(booking.project_window(page, "pln_10001"))


def test_the_creator_read_is_every_task_the_select_lists(page):
    found = read_creators(page, creator_page((TASK_OPTION, VARIATION_OPTION)))

    assert found is not None
    assert [(row.task_no, row.task_creator) for row in found] == [
        ("tsk_300001", "Fake Creator A"),
        ("tsk_300002", "Fake Creator B"),
    ]
    assert found[1] == CreatorRow(
        task_no="tsk_300002",
        lodged_by="---",
        task_creator="Fake Creator B",
        status="Certification Passed",
    )


@pytest.mark.usefixtures("short_waits")
@pytest.mark.parametrize(
    "options",
    [
        (TASK_OPTION, VARIATION_OPTION, "(tsk_300003) FAKE [Letter]"),
        (TASK_OPTION,),
    ],
    ids=["a-task-the-table-did-not-give", "a-task-the-select-does-not-list"],
)
def test_the_creator_read_is_none_when_the_select_and_table_differ(options, page):
    assert read_creators(page, creator_page(options)) is None


def test_a_variation_status_that_fills_in_late_is_read_settled(page):
    late = """<script>setTimeout(() => {
      const cells = [...document.querySelectorAll('#tasks td')];
      cells.find(cell => cell.textContent === 'Loading').textContent = 'Cancelled';
    }, 150)</script>"""
    html = creator_page((TASK_OPTION, VARIATION_OPTION), status="Loading") + late

    found = read_creators(page, html)

    assert found is not None
    assert found[1].status == "Cancelled"


# A project with no task (Joey, 23 Dec 2026: the Project Creator) against a
# list not loaded. MySys sends the table's header, its body holding the row
# template, and the tasks in one answer; reading them in replaces the
# template, so a loaded, empty list is a body with no row (row 10).

HEAD = """<thead><tr><th>Lodged By</th><th>Task Creator</th><th>Create</th>
  <th>Office</th><th>Stage</th><th>Owner</th><th>Turn Around Time</th>
  <th>Days to Complete</th><th>Due Date</th><th>Status</th></tr></thead>"""
TEMPLATE = "<tr><td></td></tr><tr><td></td><td></td><td></td></tr>"
NOTES = """<h4>Notes:</h4><table><thead><tr><th>Poster</th><th>Note</th>
  <th>Date</th><th>Status</th><th>Control</th></tr></thead>
  <tbody><tr><td>Fake Poster</td><td>Fake</td><td>x</td><td>Resolved</td>
  <td></td></tr></tbody></table>"""


def empty_page(*, head: str = HEAD, body: str = "", option: str = "", more: str = ""):
    page = project_page(options=(), rows="", late_ms=None)
    page = page.replace("</option>", f"</option>{option}", 1)
    return page.replace(
        '<table><tbody id="tasks"></tbody></table>',
        f'<table>{head}<tbody id="tasks">{body}</tbody></table>{more}',
    )


@pytest.mark.parametrize("more", ["", NOTES], ids=["alone", "with-the-notes-table"])
def test_a_loaded_list_with_no_task_reads_as_no_creator_row(more, page):
    assert read_creators(page, empty_page(more=more)) == ()


@pytest.mark.usefixtures("short_waits")
@pytest.mark.parametrize(
    "shown",
    [
        {"body": TEMPLATE},
        {"head": ""},
        {"head": HEAD.replace("Task Creator", "Other")},
        {"option": "<option>Loading...</option>"},
        {"more": f"<table>{HEAD}<tbody></tbody></table>"},
    ],
    ids=["template", "no-header", "other-header", "other-option", "two-tables"],
)
def test_an_empty_list_not_known_to_have_loaded_is_none(shown, page):
    assert read_creators(page, empty_page(**shown)) is None


@pytest.mark.usefixtures("short_waits")
def test_an_empty_list_with_no_task_select_is_none(page):
    html = empty_page().replace("-- Select Task --", "Other")

    assert read_creators(page, html) is None
