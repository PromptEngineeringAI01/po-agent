# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""Agent 2's Base Cut Inspection on a fake MySys page (task 9.16; SPEC.md ->
Client 2, Base Cut Inspection; decisions, 17 Dec 2026).

Headless Chromium, offline: a local HTML file that is base_url. Its tasks
live in the tab's sessionStorage, so the reload before each task's form
(W1, C1) shows what was submitted before it, as MySys does. Screens as
tests/test_summit_booking.py (rows 06-10, 19, 26), the Hold dialog as
tests/test_booker_offline.py (rows 11-12), the Active Stage owner and Assign
Stage Owner as tests/test_variation_booker_offline.py (rows 38-39). Every
Proceed is Summit's own decision on the driver's own project read. Values
are fake. Only `driver.search_note` (the assignee check) is faked; the whole
order up to W5 runs on the fake MySys in tests/test_summit_booking.py.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fakes.browser import BOOKING_LOAD_MS, booking_waits
from fakes.config import switched
from fakes.mysys import SUMMIT_AGENT, summit_pdf, summit_row, summit_titled
from playwright.sync_api import Browser, Page

from po_agent.b1 import readers
from po_agent.core import controls
from po_agent.core.config import CONFIG_DIR, load_client
from po_agent.core.errors import (
    AccuracyBreach,
    GuardRefusal,
    PartialWrite,
    TaskFormDiffers,
    WriteNotStarted,
)
from po_agent.core.models import (
    BASE_CUT,
    COMPACTION_TEST,
    NoteSnapshot,
    Skip,
    SkipReason,
)
from po_agent.mysys import booker, booking, driver, wait
from po_agent.mysys.guard import STAGE_OWNER_BINDING, ActionGuard, Refusal, Refused
from po_agent.summit.decision import SummitProjectRule, decide
from po_agent.summit.models import SummitProceed

pytestmark = pytest.mark.usefixtures("short_waits")


@pytest.fixture
def short_waits(monkeypatch) -> None:
    booking_waits(monkeypatch)


AGENT = SUMMIT_AGENT
PERSON = "Fake Staff One"
NOTE_ID = "462001"
PO, OTHER_PO = "123456/020/01", "123456/020/02"
CLIENT_REF, PLN = "123456", "pln_20001"
COMPANY, CREATOR = "Summit Homes Group", "Compactions"
FILE = "PO-123456-020-01-READY.pdf"
BODY = "Fake Builder Header\nPlease book the items on this order."
OWNER_POOL = "Site Works Allocation Pool"
# The first and the second task the page's Submit makes.
FIRST, SECOND = "tsk_200002", "tsk_200003"
BOTH, ONLY = ("COMPACTION TEST", "BASE CUT INSPECTION"), ("BASE CUT INSPECTION",)

REOPEN = [
    "open_project_tab",
    "open_projects_subtab",
    "move_pointer_off_menu",
    "search_project",
    "submit_project_search",
    "open_project",
]
READ_ONE = ["open_new_task_detail", "back_to_project"]


def form_of(tick: str) -> list[str]:
    return [
        "open_create_new_task",
        "set_creator",
        tick,
        "set_po_number",
        "upload_document",
        "set_task_note",
    ]


COMPACTION_FORM = form_of("tick_compaction_test")
BASE_CUT_FORM = form_of("tick_base_cut_inspection")
SUBMIT = [
    "submit_task",
    "open_new_task_detail",
    "back_to_project",
    "open_project_documents",
    "open_project_tasks",
]
HOLD = ["open_hold", "set_hold_note", "confirm_hold"]
SEE_OWNER = ["open_new_task_detail"]
ASSIGN_POOL = ["open_stage_owner", "select_stage_owner_pool", "submit_stage_owner"]
CLOSE = '<div><span title="Close">close</span></div>'


def task(no: str, name: str, po: str, status: str) -> dict[str, object]:
    """A task a person made, as the page's Submit stores one."""
    return {
        "no": no,
        "name": name,
        "po": po,
        "status": status,
        "lodged": PERSON,
        "creator": CREATOR,
        "note": "",
        "file": "older.pdf",
        "owner": OWNER_POOL,
    }


def mysys(
    tasks: tuple[dict[str, object], ...] = (),
    *,
    base_cut_status: str = "Report Analysis",
    owner: str = OWNER_POOL,
    owner_after: str | None = None,
    owner_shown: bool = True,
    pools: tuple[str, ...] = ("Fake Pool", OWNER_POOL),
    stage_user: str | None = None,
    detail_opens: int = 99,
    added_at_hold: dict[str, object] | None = None,
    wrong_tick: bool = False,
    form_without: str | None = None,
    pool_preselected: bool = False,
) -> str:
    """base_url after login, holding `tasks`. A new Base Cut's row shows
    `base_cut_status` and its Active Stage owner `owner` (no owner element
    without `owner_shown`). Assign Stage Owner offers `pools`; its user
    select opens at `stage_user` (None: the placeholder); its Submit makes
    the owner the chosen pool, or `owner_after`. Only the first
    `detail_opens` clicks open a task's screen. `added_at_hold`: a task a
    person adds while the new compaction is put On Hold. `wrong_tick`: the
    Base Cut's checkbox ticks the compaction's too. `form_without`: the id of
    a Create New Task control that isn't there. `pool_preselected`: Assign
    Stage Owner opens with the stage's own pool chosen. The body's
    `data-tasks` holds every task MySys has."""
    data = json.dumps(
        {
            "tasks": tasks,
            "agent": AGENT,
            "status": {COMPACTION_TEST: "New Project", BASE_CUT: base_cut_status},
            "owner": owner,
            "ownerAfter": owner_after,
            "ownerShown": owner_shown,
            "binding": STAGE_OWNER_BINDING,
            "pools": pools,
            "stageUser": stage_user,
            "detailOpens": detail_opens,
            "addedAtHold": added_at_hold,
            "wrongTick": wrong_tick,
            "formWithout": form_without,
            "poolPreselected": pool_preselected,
        }
    )
    return f"""<!doctype html><meta charset="utf-8"><body>
<ul><li><span onclick="byId('sub').hidden = false">Project</span>
  <ul id="sub" hidden><li>Note Pool</li><li onclick="byId('sub').hidden = true; byId('projects').hidden = false">Projects</li></ul></li></ul>
<div id="projects" hidden>
  <button>Reset Filter</button>
  <div><div>Search</div><input aria-label="Search..." onkeydown="if (event.key === 'Enter') search(this.value)"></div>
  <div><div>Status</div><select><option selected>All Projects</option></select></div>
  <div><div>Eng Type</div><select><option selected>All Eng Types</option></select></div>
  <div><div>Sales Type</div><select><option selected>All Sales Types</option></select></div>
  <table><thead><tr><th>Project No.</th><th>Client Ref No.</th><th>Status</th><th>Company</th></tr></thead>
    <tbody id="rows"><tr><td><a href="#">pln_20500</a></td><td>999999</td><td>Draft</td><td>Other Homes</td></tr></tbody></table>
  <div>Page 1 of 1(1 Items)</div>
</div>
<div id="project" hidden><div>
  <h3 id="heading">{PLN} Fake Builder Lot 1 Fake Street</h3>
  <select id="task_select" onchange="if (this.selectedIndex === 0) showProject()"></select>
  <ul><li><strong>Client Internal No.:</strong> <span>{CLIENT_REF}</span></li>
    <li><strong>Address:</strong> <span>Lot 1 Fake Street Fakeville 6000 WA</span></li></ul>
  <h3>Client</h3><ul><li><strong><span>Project Creator:</span></strong> <a href="#">Fake Project Creator</a></li></ul>
  <div id="task_view" hidden></div>
  <div id="project_tabs"><button onclick="tab('tasks')">Tasks</button><button onclick="tab('documents')">Documents</button>
    <button id="create" onclick="openForm()">Create New Task</button></div>
  <div id="tasks"><table><tbody id="task_rows"></tbody></table></div>
  <div id="documents" hidden></div>
</div>{CLOSE}</div>
<div id="form" hidden></div><div id="hold" hidden></div><div id="assign" hidden></div>
<script>
const FAKE = {data};
const byId = (id) => document.getElementById(id);
const TASKS = JSON.parse(sessionStorage.getItem('tasks') || 'null') || FAKE.tasks;
let opens = Number(sessionStorage.getItem('opens') || 0);
function keep() {{
  sessionStorage.setItem('tasks', JSON.stringify(TASKS));
  sessionStorage.setItem('opens', opens);
  document.body.dataset.tasks = JSON.stringify(TASKS);
}}
function render() {{
  byId('task_select').innerHTML = '<option selected>-- Select Task --</option>'
    + TASKS.map((t) => '<option>(' + t.no + ') [' + t.name + ']</option>').join('');
  byId('task_rows').innerHTML = TASKS.map((t) => {{
    const held = t.status.startsWith('On-hold');
    return '<tr><td><div><span>(' + t.no + ') | ' + t.name + '</span><div><button>Cancel</button><button onclick="openHold(\\'' + t.no + '\\')">'
      + (held ? 'Un-Hold' : 'Hold') + '</button></div></div></td></tr><tr><td>' + t.lodged + '</td><td onclick="openTask(\\'' + t.no + '\\')">'
      + t.creator + '</td><td>' + t.status + '</td></tr>';
  }}).join('');
}}
keep();
render();
function search(text) {{
  if (text !== '{CLIENT_REF}') return;
  setTimeout(() => {{
    byId('rows').innerHTML = '<tr><td><a href="#" onclick="byId(\\'project\\').hidden = false; return false">{PLN}</a></td><td>{CLIENT_REF}</td><td>Active</td><td>{COMPANY}</td></tr>';
  }}, 100);
}}
function showProject() {{
  byId('heading').textContent = '{PLN} Fake Builder Lot 1 Fake Street';
  byId('task_view').hidden = true;
  byId('project_tabs').hidden = false;
  tab('tasks');
}}
function tab(view) {{
  byId('tasks').hidden = view !== 'tasks';
  byId('create').hidden = view !== 'tasks';
  byId('documents').hidden = view !== 'documents';
  const section = (no, body) => '<div><div><h3>' + no + '</h3></div>' + body + '</div>';
  byId('documents').innerHTML = section('{PLN}', '<div>No Document Found</div>') + TASKS.map((t) => section(t.no,
    '<table><thead><tr><th></th><th>Type</th><th>File</th></tr></thead><tbody><tr><td></td><td>Client Documents</td><td>' + t.file + '</td></tr></tbody></table>')).join('');
}}
function openForm() {{
  const line = (label, control) => '<div><div>' + label + '</div>' + control + '</div>';
  byId('form').innerHTML = '<div><h3>Create New Task</h3>'
    + line('Creator', '<select id="creator"><option selected>Fake Project Creator</option><option>{CREATOR}</option></select>')
    + ['Compaction Test', 'Base Cut Inspection'].map((name, i) => '<div><input type="checkbox" id="tick_' + i + '" aria-label="- ' + name + '" onchange="ticked(' + i + ')"> - ' + name + '</div>').join('')
    + '<div id="sub_form" hidden>' + line('Task Client', '<div>Same as Project <button>Select Client</button></div>')
    + line('Task Name', '<input aria-label="Task Name">') + line('PO Number', '<input id="po_number">')
    + line('PO Contact', '<select><option selected>Choose...</option></select>')
    + line('PO Documents', '<div><span>Upload <input type="file"></span></div>')
    + line('Documents', '<div id="docs"><span>Upload <input type="file" onchange="addDoc(this)"></span></div>')
    + line('Sale Office', '<select><option selected>Prompt Engineering Pty Ltd</option></select>')
    + line('Delivery Office', '<select><option selected>Choose...</option></select>')
    + line('Note', '<textarea id="note"></textarea>') + '</div><button onclick="submitTask()">Submit</button></div>{CLOSE}';
  if (FAKE.formWithout) byId(FAKE.formWithout).remove();
  byId('form').hidden = false;
}}
function ticked(i) {{
  if (FAKE.wrongTick && i === 1) byId('tick_0').checked = true;
  byId('sub_form').hidden = false;
}}
function addDoc(input) {{
  byId('docs').insertAdjacentHTML('beforeend', '<table><tbody><tr><td>' + input.files[0].name + '</td></tr></tbody></table>');
  byId('docs').dataset.file = input.files[0].name;
}}
function submitTask() {{
  const name = byId('tick_1')?.checked ? 'Base Cut Inspection' : 'Compaction Test';
  const made = TASKS.filter((t) => t.lodged === FAKE.agent).length;
  TASKS.push({{ no: 'tsk_' + (200002 + made), name, po: byId('po_number').value, status: FAKE.status[name], lodged: FAKE.agent,
    creator: byId('creator').value, note: byId('note').value, file: byId('docs').dataset.file, owner: FAKE.owner }});
  keep();
  byId('form').innerHTML = '';
  byId('form').hidden = true;
  setTimeout(render, 200);
}}
function openTask(no) {{
  opens += 1;
  keep();
  if (opens > FAKE.detailOpens) return;
  const t = TASKS.find((t) => t.no === no);
  byId('heading').textContent = 'TSK_' + no.slice(4) + ' PLN_{PLN[4:]} Fake Builder';
  byId('task_select').value = '(' + no + ') [' + t.name + ']';
  byId('task_view').innerHTML = '<div><div><h3>Active Stage</h3></div><div id="stage_line"></div></div>'
    + '<div><div><h3>' + no + ' [' + t.name + ']</h3></div><div><ul><li><strong>Lodged By:</strong> <span>' + t.lodged + '</span></li>'
    + '<li><strong>PO Number:</strong> <span>' + t.po + '</span></li></ul><div><hr><strong>Notes</strong><span id="notes"></span></div></div></div>'
    + '<div><div><h3>Client</h3></div><div><ul><li><strong>Task Creator:</strong> <a href="#">' + t.creator + '</a></li></ul></div></div>'
    + '<div><h4>Client Documents (1)</h4><table><tr><td><a href="#">' + t.file + '</a></td></tr></table></div>';
  byId('notes').innerText = t.note;
  if (t.name === 'Base Cut Inspection' && FAKE.ownerShown) {{
    const owner = document.createElement('span');
    owner.setAttribute('data-bind', FAKE.binding);
    owner.title = owner.textContent = t.owner;
    owner.onclick = () => openAssign(t);
    byId('stage_line').appendChild(owner);
  }}
  byId('stage_line').insertAdjacentHTML('beforeend', ' <button>Complete</button>');
  byId('project_tabs').hidden = true;
  byId('tasks').hidden = true;
  byId('task_view').hidden = false;
}}
function openAssign(t) {{
  const user = FAKE.stageUser ? '<option selected>' + FAKE.stageUser + '</option>' : '';
  byId('assign').innerHTML = '<div><div><h3>Assign Stage Owner for Stage: Report Analysis</h3></div>'
    + '<div><label>Assign Stage to</label><select id="stage_user"><option>--- Select User ---</option>' + user + '</select>'
    + ' <select id="stage_pool"><option>--- Select Pool ---</option>' + FAKE.pools.map((pool) => '<option>' + pool + '</option>').join('') + '</select></div>'
    + '<div><label>Attach client file</label><input type="checkbox" checked aria-label="Attach client file"></div>'
    + '<div><label>Note</label><input aria-label="Note"></div><div><button id="assign_submit">Submit</button></div></div>{CLOSE}';
  if (FAKE.poolPreselected) byId('stage_pool').value = t.owner;
  byId('assign_submit').onclick = () => {{
    document.body.dataset.assigned = byId('stage_user').value + '|' + byId('stage_pool').value;
    t.owner = FAKE.ownerAfter || byId('stage_pool').value;
    keep();
    byId('assign').innerHTML = '';
    byId('assign').hidden = true;
    setTimeout(() => {{
      const owner = byId('stage_line').querySelector('span');
      owner.title = owner.textContent = t.owner;
    }}, 100);
  }};
  byId('assign').hidden = false;
}}
function openHold(no) {{
  byId('hold').innerHTML = '<div><h3>Hold Task</h3><div><div><button onclick="confirmHold(\\'' + no + '\\')">Hold</button><h3>Hold Task: ' + no + '</h3></div>'
    + '<div><input type="checkbox" checked aria-label="Send me a reminder email every days"> every <input type="number" value="0"> days</div>'
    + '<div><div>Note</div><input aria-label="Note" id="hold_note"></div></div></div>{CLOSE}';
  byId('hold').hidden = false;
}}
function confirmHold(no) {{
  TASKS.find((t) => t.no === no).status = 'On-hold Notes: ' + byId('hold_note').value;
  if (FAKE.addedAtHold) TASKS.push(FAKE.addedAtHold);
  keep();
  byId('hold').innerHTML = '';
  byId('hold').hidden = true;
  render();
}}
</script></body>"""


@pytest.fixture
def folder(tmp_path) -> Path:
    """The committed live profile and Summit client file, `enabled` on."""
    folder = tmp_path / "config"
    (folder / "clients").mkdir(parents=True)
    (folder / "live.toml").write_text(
        (CONFIG_DIR / "live.toml").read_text("utf-8"), "utf-8"
    )
    text = (CONFIG_DIR / "clients" / "summit.toml").read_text("utf-8")
    (folder / "clients" / "summit.toml").write_text(switched(text, True), "utf-8")
    return folder


@pytest.fixture
def switch_off(folder) -> Callable[[], None]:
    """Turns the client's kill switch off in the middle of a booking."""
    client = folder / "clients" / "summit.toml"

    def off() -> None:
        client.write_text(switched(client.read_text("utf-8"), False), "utf-8")

    return off


@pytest.fixture
def serve(browser: Browser, tmp_path: Path) -> Iterator:
    """`serve(*tasks, **fake)`: `mysys` in a file that is base_url, in a
    fresh browser context; returns its page and the login. Without `tasks`
    the project holds one Cancelled compaction, so each Tasks read settles
    at once: "no such task" takes the whole load wait, which
    `empty=True` (no task at all) tests once."""
    contexts = []

    def open_page(
        *tasks, empty: bool = False, **fake
    ) -> tuple[Page, tuple[str, str, str]]:
        if not tasks and not empty:
            tasks = (task("tsk_100001", COMPACTION_TEST, OTHER_PO, "Cancelled"),)
        home = tmp_path / "mysys.html"
        home.write_text(mysys(tasks, **fake), encoding="utf-8")
        context = browser.new_context()
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(BOOKING_LOAD_MS)
        page.set_default_navigation_timeout(15_000)
        return page, (home.as_uri(), "fake-user", "fake-password")

    yield open_page
    for context in contexts:
        context.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


class FakeSearch:
    """`driver.search_note` for the assignee checks: the Note with Agent 2,
    with a person from the call `person_at` on; `at` runs something at one
    call."""

    def __init__(self) -> None:
        self.calls = 0
        self.person_at = 99
        self.at: dict[int, Callable[[], None]] = {}

    def __call__(self, guard, page, base_url, username, password, note_id):
        self.calls += 1
        if self.calls in self.at:
            self.at[self.calls]()
        with_agent = self.calls < self.person_at
        row = summit_row(note_id, assignee=AGENT if with_agent else PERSON)
        return "panel", driver.NotePoolList(rows=(row,), total=1, pages=1)


@pytest.fixture(autouse=True)
def search(monkeypatch) -> FakeSearch:
    fake = FakeSearch()
    monkeypatch.setattr(driver, "search_note", fake)
    return fake


def rule() -> SummitProjectRule:
    return SummitProjectRule.agent_2(load_client("summit", "live", CONFIG_DIR).company)


def peek(served, guard, items=BOTH) -> Skip | SummitProceed:
    """The project read by the driver for the tasks the PO orders, judged by
    Summit's decision."""
    page, login = served
    return decide(
        NoteSnapshot(
            note_id=NOTE_ID,
            title=summit_titled(PO, COMPANY),
            body=BODY,
            attachment_names=(FILE,),
            project_linked=False,
            assignee="---",
        ),
        "---",
        readers.read(summit_pdf(PO, COMPANY, items=items)),
        lambda task_names=(COMPACTION_TEST,): driver.project_lookup(
            guard, page, *login, CLIENT_REF, rule(), task_names=task_names
        ),
        companies=load_client("summit", "live", CONFIG_DIR).company,
    )


def book(served, guard, folder, items=BOTH, *, stop_after="C3", **kwargs) -> str | None:
    """The peek, then the booker up to `stop_after`; the guard's history
    holds the booker's actions only."""
    proceed = peek(served, guard, items)
    assert isinstance(proceed, SummitProceed)
    guard.history = []
    page, login = served
    gate = controls.Controls(
        "live",
        folder,
        controls.assignee_check(guard, page, login, AGENT),
        client="summit",
    )
    return booker.book(
        proceed,
        note_id=NOTE_ID,
        guard=guard,
        page=page,
        login=login,
        controls=gate,
        agent=AGENT,
        project_rule=rule(),
        document_type="Client Documents",
        stop_after=stop_after,
        base_cut_owner_pool=OWNER_POOL,
        **kwargs,
    )


def actions(guard: ActionGuard) -> list[str]:
    return [action for action, _ in guard.history]


def stored(page: Page) -> dict[str, dict[str, str]]:
    """The tasks MySys holds, by number."""
    text = page.locator("body").get_attribute("data-tasks")
    return {task["no"]: task for task in json.loads(text or "[]")}


# --- the lookup reads the ordered types, each with its PO Numbers --------------


def test_a_base_cut_order_reads_both_types_and_their_pos(serve, guard):
    served = serve(
        task("tsk_300001", COMPACTION_TEST, PO, "On-hold Notes: fake"),
        task("tsk_300002", BASE_CUT, OTHER_PO, "Report Analysis"),
        task("tsk_300003", BASE_CUT, "", "Cancelled"),
    )

    decision = peek(served, guard)

    assert actions(guard) == REOPEN + READ_ONE * 2  # never the Cancelled one
    assert isinstance(decision, SummitProceed)
    assert [t.name for t in decision.new_tasks] == [BASE_CUT]
    assert decision.base_cut is not None
    assert decision.base_cut.existing_task_nos == ("tsk_300002", "tsk_300003")


def test_both_tasks_already_made_is_a_duplicate(serve, guard):
    served = serve(
        task("tsk_300001", COMPACTION_TEST, PO, "On-hold Notes: fake"),
        task("tsk_300002", BASE_CUT, PO, "Report Analysis"),
    )

    assert peek(served, guard) == Skip(reason=SkipReason.DUPLICATE_TASK)


def test_a_compaction_only_order_never_opens_a_base_cut(serve, guard, monkeypatch):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 2000)  # no compaction: the full wait
    served = serve(task("tsk_300002", BASE_CUT, PO, "Report Analysis"))

    decision = peek(served, guard, ("COMPACTION TEST",))

    assert actions(guard) == REOPEN
    assert isinstance(decision, SummitProceed)
    assert [t.name for t in decision.new_tasks] == [COMPACTION_TEST]


def test_a_type_not_read_in_full_leaves_the_next_unread(serve, guard, monkeypatch):
    # The first task never opens: the window is not known to be the project's.
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 2000)
    served = serve(
        task("tsk_300001", COMPACTION_TEST, PO, "On-hold Notes: fake"),
        task("tsk_300002", BASE_CUT, PO, "Report Analysis"),
        detail_opens=0,
    )

    assert peek(served, guard) == Skip(reason=SkipReason.DUPLICATE_TASK)
    assert actions(guard) == REOPEN + ["open_new_task_detail"]


# --- both tasks: the compaction first, then the base cut ------------------------


def test_both_tasks_are_made_the_compaction_held_the_base_cut_not(
    serve, guard, folder, search
):
    served = serve()
    held: list[str] = []
    mismatches: list[bool] = []

    made = book(
        served,
        guard,
        folder,
        on_held=held.append,
        on_owner_mismatch=lambda: mismatches.append(True),
    )

    assert made == f"{FIRST}/{SECOND}"
    assert actions(guard) == (
        REOPEN
        + COMPACTION_FORM
        + SUBMIT
        + HOLD
        + REOPEN
        + BASE_CUT_FORM
        + SUBMIT
        + SEE_OWNER
    )
    assert (held, mismatches) == ([FIRST], [])
    assert search.calls == 2  # W1's and C1's assignee checks
    tasks = stored(served[0])
    assert tasks[FIRST]["name"] == COMPACTION_TEST
    assert tasks[FIRST]["status"] == "On-hold Notes: ON HOLD UNTIL CALL UP"
    assert tasks[SECOND]["name"] == BASE_CUT
    assert tasks[SECOND]["status"] == "Report Analysis"
    for made_task in (tasks[FIRST], tasks[SECOND]):
        assert made_task["po"] == PO
        assert made_task["creator"] == CREATOR
        assert made_task["note"] == BODY
        assert made_task["file"] == FILE


def test_only_a_base_cut_is_made_in_w1_and_w2_and_never_held(
    serve, guard, folder, monkeypatch
):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 3000)  # read empty to the end
    served = serve(empty=True)
    held: list[str] = []

    made = book(served, guard, folder, ONLY, on_held=held.append)

    assert made == FIRST
    assert actions(guard) == REOPEN + BASE_CUT_FORM + SUBMIT + SEE_OWNER
    assert held == []
    assert stored(served[0])[FIRST]["name"] == BASE_CUT


def test_the_compaction_already_made_only_the_base_cut_is_added(serve, guard, folder):
    served = serve(task("tsk_300001", COMPACTION_TEST, PO, "On-hold Notes: fake"))

    assert book(served, guard, folder) == FIRST

    # W1 rechecks the Base Cut tasks (none), not the compaction's.
    assert actions(guard) == REOPEN + BASE_CUT_FORM + SUBMIT + SEE_OWNER
    assert stored(served[0])["tsk_300001"]["status"] == "On-hold Notes: fake"


def test_the_base_cut_already_made_only_the_compaction_is_added(serve, guard, folder):
    served = serve(task("tsk_300001", BASE_CUT, PO, "Report Analysis"))

    assert book(served, guard, folder) == FIRST

    assert actions(guard) == REOPEN + COMPACTION_FORM + SUBMIT + HOLD


def test_c1_reads_another_pos_base_cut_again(serve, guard, folder):
    served = serve(task("tsk_300001", BASE_CUT, OTHER_PO, "Report Analysis"))

    assert book(served, guard, folder, stop_after="C1") == FIRST

    assert actions(guard) == (
        REOPEN + COMPACTION_FORM + SUBMIT + HOLD + REOPEN + READ_ONE + BASE_CUT_FORM
    )


@pytest.mark.parametrize("status", ["Report Analysis", "New Project"])
def test_a_new_base_cut_s_status_is_report_analysis_or_new_project(
    status, serve, guard, folder
):
    served = serve(base_cut_status=status)

    assert book(served, guard, folder, ONLY, stop_after="W2") == FIRST


@pytest.mark.parametrize("status", ["Inspection Analysis", "On-hold Notes: fake"])
def test_any_other_status_is_a_partial_write(status, serve, guard, folder, monkeypatch):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 3000)

    with pytest.raises(PartialWrite) as caught:
        book(serve(base_cut_status=status), guard, folder, ONLY)

    assert (caught.value.step, caught.value.reason) == ("W2", "TASK_STATUS")


# --- a stop after the compaction's Submit is a partial write --------------------


def stops(served, guard, folder, error=PartialWrite):
    with pytest.raises(error) as caught:
        book(served, guard, folder)
    assert served[0].is_closed()  # whatever was open is abandoned
    return caught.value


def test_a_person_taking_the_note_before_c1_is_a_partial_write(
    serve, guard, folder, search
):
    search.person_at = 2

    error = stops(serve(), guard, folder)

    assert (error.step, error.note_id) == ("C1", NOTE_ID)
    assert "tick_base_cut_inspection" not in actions(guard)


def test_a_base_cut_added_by_a_person_since_the_peek_stops_c1(serve, guard, folder):
    added = task("tsk_300009", BASE_CUT, PO, "Report Analysis")

    error = stops(serve(added_at_hold=added), guard, folder)

    assert error.step == "C1"
    assert actions(guard).count("submit_task") == 1
    assert actions(guard)[-len(REOPEN) :] == REOPEN  # the form never opened


def test_a_form_not_read_back_stops_c1_with_nothing_more_submitted(
    serve, guard, folder
):
    error = stops(serve(wrong_tick=True), guard, folder)

    assert (error.step, error.field) == ("C1", "ticked")
    assert actions(guard).count("submit_task") == 1


# Joey, 17 Dec 2026, the added rule: a form that differs before anything is
# submitted skips only its Note. The booker names it with its own error.


@pytest.mark.parametrize(
    ("items", "fake", "field"),
    [
        (ONLY, {"wrong_tick": True}, "ticked"),
        # Gone or renamed: found before the guard is asked, so no refusal.
        (ONLY, {"form_without": "tick_1"}, "task"),
        (BOTH, {"form_without": "tick_0"}, "task"),
        (ONLY, {"form_without": "creator"}, "creator"),
        (ONLY, {"form_without": "po_number"}, "po_number"),
        (ONLY, {"form_without": "docs"}, "documents"),
        (ONLY, {"form_without": "note"}, "note"),
        (BOTH, {"form_without": "note"}, "note"),
    ],
)
def test_a_form_that_differs_before_any_submit_is_task_form_differs(
    items, fake, field, serve, guard, folder, monkeypatch
):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 3000)
    served = serve(**fake)

    with pytest.raises(TaskFormDiffers) as caught:
        book(served, guard, folder, items)

    assert (caught.value.step, caught.value.field) == ("W1", field)
    assert "submit_task" not in actions(guard)
    assert all(outcome == "done" for _, outcome in guard.history)
    assert served[0].is_closed()  # the form is abandoned


def test_a_form_that_differs_at_c1_is_still_a_partial_write(
    serve, guard, folder, monkeypatch
):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 3000)

    error = stops(serve(form_without="tick_1"), guard, folder)

    assert error.step == "C1"
    assert actions(guard).count("submit_task") == 1


def test_a_guard_refusal_on_the_form_still_stops_the_run(
    serve, guard, folder, monkeypatch
):
    real = guard.vet

    def vet(action, *args):
        if action == "set_task_note":
            return Refused(Refusal.TARGET_AMBIGUOUS)
        return real(action, *args)

    monkeypatch.setattr(guard, "vet", vet)

    with pytest.raises(GuardRefusal):
        book(serve(), guard, folder, ONLY)

    assert "submit_task" not in actions(guard)


def test_the_kill_switch_before_c2_is_a_partial_write(
    serve, guard, folder, search, switch_off
):
    # C1's assignee check is its last control: C2 re-reads the switch.
    search.at[2] = switch_off

    error = stops(serve(), guard, folder)

    assert error.step == "C2"
    assert actions(guard).count("submit_task") == 1


def test_a_wrong_value_read_back_at_c2_is_an_accuracy_breach(
    serve, guard, folder, monkeypatch
):
    real = booking.check_task_detail

    def wrong(page, task_no, po_number, *args, **kwargs):
        po = po_number if task_no == FIRST else OTHER_PO
        return real(page, task_no, po, *args, **kwargs)

    monkeypatch.setattr(booking, "check_task_detail", wrong)

    error = stops(serve(), guard, folder, AccuracyBreach)

    assert (error.step, error.field) == ("C2", "po_number")


# --- C3: the owner is the pool, or the agent assigns it -------------------------


def owner_run(served, guard, folder) -> int:
    """Books a Base Cut up to C3; how many owner mismatches it reported."""
    mismatches: list[bool] = []
    made = book(
        served,
        guard,
        folder,
        ONLY,
        on_owner_mismatch=lambda: mismatches.append(True),
    )
    assert made == FIRST  # a wrong owner never stops the booking
    return len(mismatches)


@pytest.fixture
def short_owner_wait(short_waits, monkeypatch) -> None:
    """An owner that isn't the pool is read for the whole load wait. After
    `short_waits`, which would set it back to 10 s."""
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 3000)


@pytest.mark.usefixtures("short_owner_wait")
@pytest.mark.parametrize("preselected", [False, True])
def test_another_pool_is_replaced_however_the_window_opens(
    preselected, serve, guard, folder
):
    # The window may open with the stage's own pool chosen (row 39).
    served = serve(owner="Fake Pool", pool_preselected=preselected)

    assert owner_run(served, guard, folder) == 0
    assert stored(served[0])[FIRST]["owner"] == OWNER_POOL


@pytest.mark.usefixtures("short_owner_wait")
def test_a_pool_option_with_spaces_around_it_is_chosen(serve, guard, folder):
    served = serve(owner="Unassigned", pools=("Fake Pool", f"\u00a0{OWNER_POOL} "))

    assert owner_run(served, guard, folder) == 0
    assert all(outcome == "done" for _, outcome in guard.history)


@pytest.mark.usefixtures("short_owner_wait")
@pytest.mark.parametrize("owner", ["Unassigned", "Completed Layout", "Fake Pool"])
def test_an_owner_that_is_not_the_pool_is_set_to_it(owner, serve, guard, folder):
    served = serve(owner=owner)

    assert owner_run(served, guard, folder) == 0

    assert actions(guard)[-3:] == ASSIGN_POOL
    assert stored(served[0])[FIRST]["owner"] == OWNER_POOL
    # The user list stays at its placeholder.
    assert served[0].locator("body").get_attribute("data-assigned") == (
        f"--- Select User ---|{OWNER_POOL}"
    )


@pytest.mark.usefixtures("short_owner_wait")
@pytest.mark.parametrize(
    ("fake", "last"),
    [
        # A person is chosen in the user list: nothing is submitted.
        ({"stage_user": "Fake Staff Two (Admin)"}, "open_stage_owner"),
        ({"pools": ("Fake Pool",)}, "open_stage_owner"),
        ({"pools": (OWNER_POOL, OWNER_POOL)}, "open_stage_owner"),
        ({"owner_after": "Fake Pool"}, "submit_stage_owner"),
    ],
    ids=["user-chosen", "pool-missing", "pool-twice", "still-another-owner"],
)
def test_a_pool_that_cannot_be_set_is_one_mismatch_and_the_booking_goes_on(
    fake, last, serve, guard, folder
):
    served = serve(owner="Unassigned", **fake)

    assert owner_run(served, guard, folder) == 1
    assert actions(guard)[-1] == last


@pytest.mark.usefixtures("short_owner_wait")
@pytest.mark.parametrize(
    "fake",
    [
        {"owner_shown": False},
        # A denylisted word: the guard is asked first, so no refusal stops it.
        {"owner": "Cancelled Jobs Pool"},
        {"owner": ""},
        {"detail_opens": 1},  # W2's read-back only: C3 can't open the task
    ],
    ids=["no-owner", "denylisted-owner", "blank-owner", "detail-not-opened"],
)
def test_an_owner_that_cannot_be_read_or_opened_is_one_mismatch(
    fake, serve, guard, folder
):
    assert owner_run(serve(**{"owner": "Unassigned", **fake}), guard, folder) == 1
    assert "open_stage_owner" not in actions(guard)
    assert all(outcome == "done" for _, outcome in guard.history)


@pytest.mark.usefixtures("short_owner_wait")
def test_a_guard_refusal_while_assigning_stops_the_run(
    serve, guard, folder, monkeypatch
):
    real = guard.vet

    def vet(action, *args):
        if action == "submit_stage_owner":
            return Refused(Refusal.TARGET_AMBIGUOUS)
        return real(action, *args)

    monkeypatch.setattr(guard, "vet", vet)

    with pytest.raises(GuardRefusal) as caught:
        owner_run(serve(owner="Unassigned"), guard, folder)

    assert caught.value.step == "C3"


def test_the_kill_switch_before_c3_is_a_partial_write(
    serve, guard, folder, monkeypatch, switch_off
):
    real = booking.check_project_document

    def then_off(*args, **kwargs):
        switch_off()
        return real(*args, **kwargs)

    monkeypatch.setattr(booking, "check_project_document", then_off)

    with pytest.raises(PartialWrite) as caught:
        book(serve(), guard, folder, ONLY)

    assert caught.value.step == "C3"


def test_a_base_cut_without_its_pool_given_writes_nothing(serve, guard, folder):
    served = serve()
    proceed = peek(served, guard, ONLY)
    guard.history = []
    page, login = served
    gate = controls.Controls("live", folder, lambda *_: None, client="summit")

    with pytest.raises(WriteNotStarted):
        booker.book(
            proceed,
            note_id=NOTE_ID,
            guard=guard,
            page=page,
            login=login,
            controls=gate,
            agent=AGENT,
            project_rule=rule(),
            document_type="Client Documents",
            stop_after="C3",
        )

    assert actions(guard) == []
