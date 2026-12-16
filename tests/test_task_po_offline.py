# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""The PO Number of each live Compaction Test task at the peek, on a fake page
(decisions, 15 Dec 2026, two or three compaction tasks under one PLN;
`mysys.task_po.task_pos`).

Headless Chromium on local HTML (page.set_content), offline: a project
window whose Tasks table holds a header row and a details row per task
(screen-map row 07). Clicking a details row's Task Creator cell turns the
window into the task's view (row 19): heading `TSK_<n> PLN_<n> ...`, its
section `tsk_<n> [Compaction Test]` with PO Number; choosing "-- Select Task
--" shows the project again, its task rows 200 ms later. Tests never act on
the page themselves (guard_check.py). Every value is fake.

Read only, per task: the Task Creator cell (open_new_task_detail), PO
Number, back to the project (back_to_project). A task that can't be read is
left out, and so is every task after it, so the client counts it as a
duplicate; nothing stops the run.
"""

import html
import json
from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page

from po_agent.core.models import TaskPo
from po_agent.mysys import booking, task_po
from po_agent.mysys.guard import ActionGuard

pytestmark = pytest.mark.usefixtures("short_waits")

PLN = "pln_20001"
FIRST, SECOND = "tsk_300002", "tsk_300003"
READ_ONE = ["open_new_task_detail", "back_to_project"]


def fake_project(
    pos: dict[str, str | None],
    *,
    lodged_by: str = "Fake Admin",
    creator: str = "Compactions",
    variation_under: str | None = None,
    variation_option: str | None = None,
    rows_after_ms: int = 0,
    shows_as: str | None = None,
    opens: bool = True,
    comes_back: bool = True,
    po_after_ms: int = 0,
) -> str:
    """The project window with one live Compaction Test task per item of
    `pos` (task number -> its PO Number; None: its detail has no PO Number
    label). `variation_under`: that task has a Variation sub-row (row 35).
    `variation_option`: the task select lists a Variation of a task of this
    name (row 35). `rows_after_ms`: the first task rows show this late.
    `shows_as`: every detail names this task instead. `opens`,
    `comes_back`: whether the cell's click, and "-- Select Task --", do
    anything. `po_after_ms`: the detail's PO Number line shows this late."""

    def rows_of(no: str) -> str:
        cell = f'<td onclick="openTask(&quot;{no}&quot;)">{html.escape(creator)}</td>'
        rows = (
            f"<tr><td><span>({no}) | Compaction Test</span><div><button>Cancel</button><button>Hold</button></div></td></tr>"
            f"<tr><td>{html.escape(lodged_by)}</td>{cell}<td>New Project</td></tr>"
        )
        if no == variation_under:
            rows += (
                "<tr><td>↳ <span>Variation</span> (tsk_300101 Variation)</td></tr>"
                "<tr><td>Fake Admin</td><td>Compactions</td><td>New Project</td></tr>"
            )
        return rows

    options = "".join(f"<option>({no}) [Compaction Test]</option>" for no in pos)
    if variation_option is not None:
        options += f"<option>↳ (tsk_300101 Variation) [{variation_option}]</option>"
    data = json.dumps(
        {
            "pos": pos,
            "showsAs": shows_as,
            "rows": "".join(rows_of(no) for no in pos),
            "opens": opens,
            "comesBack": comes_back,
            "poAfterMs": po_after_ms,
            "rowsAfterMs": rows_after_ms,
        }
    )
    return f"""
<div id="project"><div>
  <h3 id="heading">{PLN} Fake Company Lot 1 Fake Street</h3>
  <select id="task_select" onchange="chosen(this.value)"><option selected>-- Select Task --</option>{options}</select>
  <div id="tabs"><button>Tasks</button><button>Documents</button><button>Create New Task</button></div>
  <div id="tasks"><table><tbody id="task_rows"></tbody></table></div>
  <div id="task_view" hidden></div>
</div><div><span title="Close">close</span></div></div>
<script>
const FAKE = {data};
const byId = (id) => document.getElementById(id);
if (FAKE.rowsAfterMs) setTimeout(() => {{ byId('task_rows').innerHTML = FAKE.rows; }}, FAKE.rowsAfterMs);
else byId('task_rows').innerHTML = FAKE.rows;
function openTask(clicked) {{
  document.body.dataset.opened = (document.body.dataset.opened || '') + clicked + ';';
  if (!FAKE.opens) return;
  const task = FAKE.showsAs || clicked;
  byId('heading').textContent = 'TSK_' + task.slice(4) + ' PLN_{PLN[4:]} Fake Company Lot 1 Fake Street';
  byId('tabs').hidden = true;
  byId('tasks').hidden = true;
  const po = FAKE.pos[clicked];
  byId('task_view').innerHTML =
    '<div><div><h3>Active Stage</h3></div><div><button>Complete</button></div></div>'
    + '<div><div><h3>' + task + ' [Compaction Test]</h3></div><div><ul>'
    + '<li><strong>Lodged By:</strong> <span>Fake Admin</span></li>'
    + (po === null ? '' : '<li id="po_line"' + (FAKE.poAfterMs ? ' hidden' : '') + '></li>')
    + '</ul></div></div>';
  byId('task_view').hidden = false;
  if (po !== null) setTimeout(() => {{
    byId('po_line').innerHTML = '<strong>PO Number: </strong> <span>' + po + '</span>';
    byId('po_line').hidden = false;
  }}, FAKE.poAfterMs);
}}
function chosen(value) {{
  if (value !== '-- Select Task --' || !FAKE.comesBack) return;
  byId('heading').textContent = '{PLN} Fake Company Lot 1 Fake Street';
  byId('task_view').hidden = true;
  byId('tabs').hidden = false;
  byId('tasks').hidden = false;
  byId('task_rows').innerHTML = '';
  setTimeout(() => {{ byId('task_rows').innerHTML = FAKE.rows; }}, 200);
}}
</script>"""


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(10_000)  # a loaded CI box (decisions, 14 Dec 2026)
    yield page
    page.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


def read(page: Page, guard: ActionGuard, pos, **fake) -> tuple[TaskPo, ...]:
    page.set_content(fake_project(pos, **fake))
    project = booking.project_window(page, PLN)
    return task_po.task_pos(guard, page, project, PLN, tuple(pos))


def opened(page: Page) -> str | None:
    return page.locator("body").get_attribute("data-opened")


def test_each_task_s_po_number_is_read_in_order_and_the_project_comes_back(page, guard):
    got = read(page, guard, {FIRST: "123456/020/01", SECOND: " 123456/020/02 "})

    assert got == (
        TaskPo(task_no=FIRST, po_number="123456/020/01"),
        TaskPo(task_no=SECOND, po_number="123456/020/02"),
    )
    assert guard.history == [(action, "done") for action in READ_ONE * 2]
    assert booking.project_window(page, PLN).is_visible()


def test_a_task_lodged_by_its_own_creator_is_read_too(page, guard):
    # Two cells of the details row with the same name: a task a person
    # booked by hand.
    got = read(page, guard, {FIRST: "123456/020/01"}, lodged_by="Compactions")

    assert got == (TaskPo(task_no=FIRST, po_number="123456/020/01"),)


@pytest.mark.parametrize("po_number", ["", None], ids=["blank", "no-label"])
def test_a_task_without_a_po_number_ends_the_reads(po_number, page, guard):
    got = read(page, guard, {FIRST: po_number, SECOND: "123456/020/02"})

    assert got == ()
    assert opened(page) == f"{FIRST};"


def test_a_detail_naming_another_task_is_not_read(page, guard):
    got = read(page, guard, {FIRST: "123456/020/02"}, shows_as="tsk_300009")

    assert got == ()


def test_a_po_number_shown_late_is_read(page, guard):
    got = read(page, guard, {FIRST: "123456/020/01"}, po_after_ms=300)

    assert got == (TaskPo(task_no=FIRST, po_number="123456/020/01"),)


def test_a_task_that_does_not_open_is_not_read(page, guard):
    got = read(page, guard, {FIRST: "123456/020/01"}, opens=False)

    assert got == ()


def test_a_task_after_which_the_project_does_not_come_back_is_not_read(page, guard):
    # The window is then not the project's: neither the next task nor W1 may
    # go on from it.
    pos = {FIRST: "123456/020/01", SECOND: "123456/020/02"}

    got = read(page, guard, pos, comes_back=False)

    assert got == ()
    assert opened(page) == f"{FIRST};"


def test_a_task_with_a_variation_is_not_opened(page, guard):
    # The second compaction could be that Variation, whose PO isn't read.
    pos = {FIRST: "123456/020/01", SECOND: "123456/020/02"}

    got = read(page, guard, pos, variation_under=SECOND)

    assert got == (TaskPo(task_no=FIRST, po_number="123456/020/01"),)
    assert opened(page) == f"{FIRST};"


def test_a_variation_is_seen_when_the_rows_show_late(page, guard):
    # One read of a table still empty would show no Variation at all.
    pos = {FIRST: "123456/020/01"}

    got = read(page, guard, pos, variation_under=FIRST, rows_after_ms=400)

    assert got == ()
    assert opened(page) is None


def test_a_compaction_variation_only_the_select_lists_leaves_every_task_unread(
    page, guard
):
    pos = {FIRST: "123456/020/01"}

    got = read(page, guard, pos, variation_option="Compaction Test")

    assert got == ()
    assert opened(page) is None


def test_another_task_s_variation_in_the_select_does_not_matter(page, guard):
    # Agent 3 books these on the Residential Analysis task.
    pos = {FIRST: "123456/020/01"}

    got = read(page, guard, pos, variation_option="Residential Analysis")

    assert got == (TaskPo(task_no=FIRST, po_number="123456/020/01"),)


@pytest.mark.parametrize("creator", ["", "Completed Layout"], ids=["blank", "denied"])
def test_a_creator_cell_the_guard_would_refuse_is_left_unread_without_an_alert(
    creator, page, guard
):
    # Today such a project skips quietly; a refusal would stop every run.
    got = read(page, guard, {FIRST: "123456/020/01"}, creator=creator)

    assert got == ()
    assert guard.history == []
    assert opened(page) is None
