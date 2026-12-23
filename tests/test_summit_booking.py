# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""Summit's booking, W1-W5 (task 9.14; SPEC.md -> Client 2: The take and
the booking; tasks/plan.md 9.14; decisions, 26 Nov 2026, Summit booking).

Two layers, values fake, expected values written out from SPEC.md, the plan
and the advisor's 26 Nov 2026 decisions:

- The shared booker on a fake MySys page (headless Chromium, offline, a
  local HTML file that is base_url, as tests/test_booker_offline.py): W1's
  reopen and Create New Task, W2's Submit and read-backs, with a Summit
  Proceed from Summit's own decision engine (never built by hand). The
  decided creator, from the table or the previous task, reaches the
  form and every read-back; the Creator options are read before anything
  is selected and the creator must be exactly one of them, surrounding
  whitespace stripped, case-sensitive, else WRITE_NOT_STARTED /
  CREATOR_UNKNOWN with nothing selected; W1's reopen reads the Project
  Creator again and needs the same value (decisions, 4 Dec 2026); the
  Documents name is the PDF's or that name with every "-" filed as "_",
  nothing else; the long body is read back whitespace-collapsed on the task
  detail. Only `driver.search_note` (W1's assignee check) is faked.
- The command on the offline fake MySys (tests/fakes/mysys.py):
  `run --client summit` books up to the client file's `max_notes_per_run`
  (bookings; each test sets its own cap), and a creator not in the select
  stops before Submit with the Note returned under 9.13's rules (`---` by
  the Assignee Unlink, decisions 27 Nov 2026; an Unlink that fails leaves
  it with Agent 2 with the ALERT).

B1's booking stays pinned by tests/test_booker_offline.py and B1's seam 2
booking cases.
"""

import json
import re
import tempfile
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import keyring
import pytest
from fakes.browser import BOOKING_LOAD_MS, booking_waits
from fakes.config import switched
from fakes.mysys import (
    SUMMIT_ADDRESS,
    SUMMIT_AGENT,
    SUMMIT_MAILBOX,
    SUMMIT_SENDER,
    UNASSIGNED,
    FakeMySys,
    install,
    summit_lookup,
    summit_note,
    summit_pdf,
    summit_row,
    summit_titled,
)
from keyring.backends.null import Keyring as NullKeyring
from playwright.sync_api import Browser, Page

from po_agent import cli
from po_agent.b1 import readers
from po_agent.core import controls, run, secrets, trace
from po_agent.core.config import CONFIG_DIR, load_client
from po_agent.core.errors import (
    AccuracyBreach,
    GuardRefusal,
    TaskFormDiffers,
    WriteNotStarted,
)
from po_agent.core.models import (
    CreatorRow,
    MySysLookup,
    NoteSnapshot,
    ProjectTask,
    SearchRow,
    Skip,
    SkipReason,
)
from po_agent.mysys import booker, driver, wait
from po_agent.mysys.guard import ActionGuard
from po_agent.summit.decision import SummitProjectRule, decide
from po_agent.summit.models import SummitProceed

# Local fakes: every MySys wait short, the page waits BOOKING_LOAD_MS
# (tests/fakes/browser.py).
pytestmark = pytest.mark.usefixtures("short_waits")


@pytest.fixture
def short_waits(monkeypatch) -> None:
    """conftest's `short_waits` with this file's longer page waits
    (tests/fakes/browser.py, `booking_waits`)."""
    booking_waits(monkeypatch)


AGENT = SUMMIT_AGENT  # Agent 2 (Summit Homes), config/clients/summit.toml
NOTE_ID = "462001"
PO = "123456/020/01"  # a fake Summit PO (SPEC: three digit groups)
CLIENT_REF = "123456"  # the PO before its first "/"
PLN = "pln_20001"
NEW_TASK = "tsk_200002"
# A fake PDF name holding "-": S.0 saw MySys file a staff upload's "-" as "_".
FILE = "PO-123456-020-01-READY.pdf"
FILED = "PO_123456_020_01_READY.pdf"  # every "-" as "_"
# SPEC -> Creator table: Summit Homes Group's creator is Compactions.
TABLE_COMPANY, TABLE_CREATOR = "Summit Homes Group", "Compactions"
# The project's tasks: a Cancelled Compaction Test (it doesn't block a
# Summit booking, decisions 25 Nov 2026) and two other tasks.
CANCELLED = ("tsk_200001", "Compaction Test", "Fake Staff One", "Cancelled")
SITE_START = ("tsk_300001", "Site Start", "Fake Staff One", "Complete")
ENGINEERING = ("tsk_300002", "Engineering", "Fake Staff Two", "Active")
TASKS = [CANCELLED, SITE_START, ENGINEERING]
# The Creator options a Summit project offers (fake staff, the two
# creators); the select opens at the Project Creator (S.0).
CREATORS = ("Compactions", "NH Sub Floor", "Fake Staff One", "Fake Staff Two")
# A long Summit email body: tables (tab-separated cells), several lots
# carried as they are, a line of text and a Disclaimer (shapes only).
LONG_BODY = "\n".join(
    [
        "Fake Builder Header",
        "Purchase Order\t123456/020/01",
        "Summit:123456 Lot 1 Fake Street",
        "Summit:123456 Lot 2 Fake Street",
        "Item\tQuantity\tUnit",
        "COMPACTION TEST\t1\tEA",
        "Please book the compaction test.",
        "Disclaimer: fake disclaimer text " + "that runs on " * 20,
    ]
)

REOPEN = [
    "open_project_tab",
    "open_projects_subtab",
    "move_pointer_off_menu",
    "search_project",
    "submit_project_search",
    "open_project",
]
FILL = [
    "open_create_new_task",
    "set_creator",
    "tick_compaction_test",
    "set_po_number",
    "upload_document",
    "set_task_note",
]
W2 = [
    "submit_task",
    "open_new_task_detail",
    "back_to_project",
    "open_project_documents",
    "open_project_tasks",
]
CLOSE = '<div><span title="Close">close</span></div>'


def header_of(task_no: str, name: str) -> str:
    if name == "Variation":
        return f"↳ Variation ({task_no} Variation)"
    return f"({task_no}) {name}" if " | " in name else f"({task_no}) | {name}"


def option_of(task_no: str, name: str) -> str:
    """The task select's option (rows 10, 35)."""
    if name == "Variation":
        return f"<option>&nbsp;&nbsp;↳ ({task_no} Variation) [Letter]</option>"
    title, _, kind = name.rpartition(" | ")
    return f"<option>({task_no}) {title + ' ' if title else ''}[{kind}]</option>"


# The task table's header row, there before its rows (row 10).
TASK_COLUMNS = (
    "Lodged By",
    "Task Creator",
    "Create",
    "Office",
    "Stage",
    "Owner",
    "Turn Around Time",
    "Days to Complete",
    "Due Date",
    "Status",
)
TASK_HEAD = (
    f"<thead><tr>{''.join(f'<th>{name}</th>' for name in TASK_COLUMNS)}</tr></thead>"
)


def task_rows(tasks) -> str:
    """Each task's header and details row, the ten cells live shows (row 35).
    `name` may hold a Task Name before a bar ("FAKE JOB | Letter"), and
    "Variation" is a Variation sub-row; a fifth value is its Lodged By."""
    rows = ""
    for task_no, name, creator, status, *lodged in tasks:
        buttons = "<button>Undo Cancellation</button>" if status == "Cancelled" else ""
        rows += (
            f"<tr><td><div><span>{header_of(task_no, name)}</span>{buttons}</div></td></tr>"
            f"<tr><td>{lodged[0] if lodged else 'Fake Lodger'}</td><td onclick=\"openTask('{task_no}')\">{creator}</td>"
            f"{'<td>x</td>' * 7}<td>{status}</td></tr>"
        )
    return rows


def summit_mysys(
    *,
    company: str,
    tasks,
    creators: tuple[str, ...] = CREATORS,
    filed: str | None = None,
    doc_file: str | None = None,
    doc_late: str | None = None,
    toggle_heading: bool = False,
    project_creator: str = "Fake Project Creator",
    cancelled_twin: bool = False,
    tab_error: str | None = None,
    task_docs: tuple[str, ...] | None = None,
    older_pos: dict[str, str] | None = None,
    tasks_late_ms: int | None = None,
) -> str:
    """base_url after login: the Project menu, the Projects panel, the
    project window (rows 06-07, 26) and Create New Task (rows 08-09), laid
    out as tests/test_booker_offline.py maps them, with a Summit project:
    one search row under `company`, its Client Internal No. and `tasks`.

    The Creator select holds "Choose...", the Project Creator (chosen when
    it opens, S.0) and `creators` as their option texts. The Documents
    block shows the upload as `filed` (None: its own name). After Submit
    the new task's rows show the agent and the chosen creator; its detail
    screen shows the form's PO Number, the agent, the Note as MySys renders
    it (line breaks as <br>) and the chosen creator; the Documents tab's
    section for it has one Client Documents row whose File starts with
    `doc_file` (None: what the Documents block showed). `doc_late` renders
    that section in two steps, the row 400 ms after the tab opens: "heading"
    shows its heading first with nothing under it, "header" its table's
    header row first (live 3 Dec 2026: W2 read the tab before the row
    showed). `toggle_heading` marks each section's Document Actions as a
    heading too (not mapped; PR 259 review). The project window's Client
    block shows `project_creator` as its Project Creator (row 07). With
    `cancelled_twin` the search also lists a Cancelled project with the same
    Client Ref No. and company before it (decisions, 4 Dec 2026).

    The task detail screen also shows its own Client Documents block, as
    the live look saw it (issue 268, 4 Dec 2026): heading "Client Documents
    (<n>)" over a table with one row per file (a nameless download link and
    a link named by the file); `task_docs` are its files (None: the one the
    Documents tab shows). `tab_error` is the project Documents tab of issue
    268: "no_document" shows "No Document Found" in every section, the new
    task's too; "empty_table" shows the new task's table header with no row
    (not seen live); "rows_then_none" shows two rows under the new task for
    2 s, then "No Document Found" everywhere.

    An older task's detail screen shows its PO Number from `older_pos`.
    With `tasks_late_ms` the task list loads that long after the project
    window shows: until then the table's body holds MySys's row template
    (screen-map row 10) and the select its placeholder only."""
    options = "".join(option_of(task_no, name) for task_no, name, *_ in tasks)
    creator_options = "".join(f"<option>{text}</option>" for text in creators)
    data = json.dumps(
        {
            "newTask": NEW_TASK,
            "agent": AGENT,
            "filed": filed,
            "docFile": doc_file,
            "docLate": doc_late,
            "toggleHeading": toggle_heading,
            "company": company,
            "cancelledTwin": cancelled_twin,
            "tabError": tab_error,
            "taskDocs": task_docs,
            "olderPos": older_pos or {},
            "tasksLateMs": tasks_late_ms,
        }
    )
    return f"""
<ul><li><span onclick="document.getElementById('sub').hidden = false">Project</span>
  <ul id="sub" hidden><li>Note Pool</li><li onclick="showProjects()">Projects</li></ul></li></ul>
<div id="projects" hidden>
  <button>Reset Filter</button>
  <div><div>Search</div><input aria-label="Search..."
    onkeydown="if (event.key === 'Enter') search(this.value)"></div>
  <div><div>Status</div><select><option selected>All Projects</option><option>Cancelled</option></select></div>
  <div><div>Eng Type</div><select><option selected>All Eng Types</option></select></div>
  <div><div>Sales Type</div><select><option selected>All Sales Types</option></select></div>
  <table><thead><tr><th>Project No.</th><th>Client Ref No.</th><th>Status</th>
    <th>Company</th></tr></thead><tbody id="rows"><tr><td><a href="#">pln_20500</a></td>
    <td>999999</td><td>Draft</td><td>Other Homes</td></tr></tbody></table>
  <div id="none" hidden>No record found.</div>
  <div id="footer">Page 1 of 1(1 Items)</div>
</div>
<div id="project" hidden><div>
  <h3 id="heading">{PLN} Fake Builder Lot 1 Fake Street</h3>
  <select id="task_select" onchange="choose(this.value)"><option selected>-- Select Task --</option>{options}</select>
  <ul><li><strong>Lodged By:</strong> <span>&lt;project lodger&gt;</span></li>
    <li><strong>Client Internal No.:</strong> <span>{CLIENT_REF}</span></li>
    <li><strong>Address:</strong> <span>Lot 1 Fake Street Fakeville 6000 WA</span></li></ul>
  <h3>Client</h3>
  <ul><li><strong>Project Company:</strong> <a href="#">{company}</a></li></ul>
  <ul><li><strong><span>Project Creator:</span></strong> <a href="#">{project_creator}</a></li></ul>
  <div id="task_view" hidden></div>
  <div id="project_tabs">
    <button onclick="show('tasks')">Tasks</button><button onclick="show('documents')">Documents</button><button>Notes</button>
    <button id="create" onclick="document.getElementById('form').hidden = false">Create New Task</button>
  </div>
  <div id="tasks"><table>{TASK_HEAD}<tbody id="task_rows">{task_rows(tasks)}</tbody></table></div>
  <div id="documents" hidden></div>
</div>{CLOSE}</div>
<div id="form" hidden><div>
  <h3>Create New Task</h3>
  <div><div>Multiple Units</div><input type="checkbox" aria-label="multiple"></div>
  <div><div>Creator</div><select id="creator"><option>Choose...</option><option selected>Fake Project Creator</option>{creator_options}</select></div>
  <div><input type="checkbox" aria-label="- 1.Single Storey Engineering Bundle"> - 1.Single Storey Engineering Bundle</div>
  <div><input type="checkbox" aria-label="- Compaction Test"
    onchange="document.getElementById('sub_form').hidden = !this.checked"> - Compaction Test</div>
  <div id="sub_form" hidden>
    <div><div>Task Client</div><div>Same as Project <button>Select Client</button> <span>close</span></div></div>
    <div><div>Task Name</div><input aria-label="Task Name"></div>
    <div><div>PO Number</div><input id="po_number"></div>
    <div><div>PO Contact</div><select><option selected>Choose...</option><option>&lt;user&gt;</option></select></div>
    <div><div>PO Documents</div><div id="po_docs"><span>Upload <input type="file"></span></div></div>
    <div><div>Documents</div><div id="docs"><span>Upload <input type="file" onchange="addDoc(this)"></span></div></div>
    <div><div>Sale Office</div><select><option>... Use Default Office ...</option><option selected>Prompt Engineering Pty Ltd</option></select></div>
    <div><div>Delivery Office</div><select><option selected>Choose...</option><option>Prompt Engineering Pty Ltd</option></select></div>
    <div><div>Note</div><textarea id="note"></textarea></div>
  </div>
  <button onclick="submitTask()">Submit</button>
</div>{CLOSE}</div>
<script>
const FAKE = {data};
const byId = (id) => document.getElementById(id);
const PROJECT_HEADING = '{PLN} Fake Builder Lot 1 Fake Street';
if (FAKE.tasksLateMs !== null) {{
  const parts = ['task_rows', 'task_select'].map((id) => [byId(id), byId(id).innerHTML]);
  byId('task_rows').innerHTML = '<tr><td></td></tr><tr>' + '<td></td>'.repeat(10) + '</tr>';
  byId('task_select').length = 1;  // "-- Select Task --"
  new MutationObserver((_, seen) => {{
    seen.disconnect();
    setTimeout(() => parts.forEach(([part, html]) => {{ part.innerHTML = html; }}), FAKE.tasksLateMs);
  }}).observe(byId('project'), {{attributes: true, attributeFilter: ['hidden']}});
}}
let shownName = null;
function showProjects() {{
  byId('sub').hidden = true;
  byId('projects').hidden = false;
}}
function search(text) {{
  if (text !== '{CLIENT_REF}') return;
  setTimeout(() => {{
    byId('none').hidden = true;
    const twin = FAKE.cancelledTwin
      ? '<tr><td><a href="#">pln_20009</a></td><td>{CLIENT_REF}</td><td>Cancelled</td><td>' + FAKE.company + '</td></tr>'
      : '';
    byId('rows').innerHTML = twin +
      '<tr><td><a href="#" onclick="document.getElementById(\\'project\\').hidden = false; return false">{PLN}</a></td>'
      + '<td>{CLIENT_REF}</td><td>Active</td><td>' + FAKE.company + '</td></tr>';
    byId('footer').textContent = 'Page 1 of 1(1 Items)';
  }}, 200);
}}
function addDoc(input) {{
  shownName = FAKE.filed || input.files[0].name;
  byId('docs').insertAdjacentHTML('beforeend',
    '<table><tbody><tr><td>' + shownName + '</td><td>close</td></tr></tbody></table>');
}}
function submitTask() {{
  document.body.dataset.submitted = 'yes';
  const select = byId('creator');
  FAKE.booked = {{
    creator: select.options[select.selectedIndex].textContent.trim(),
    po: byId('po_number').value,
    note: byId('note').value,
  }};
  // What the form held at Submit, for the test to read.
  document.body.dataset.creator = FAKE.booked.creator;
  document.body.dataset.po = FAKE.booked.po;
  document.body.dataset.note = FAKE.booked.note;
  byId('form').hidden = true;
  setTimeout(() => {{
    const task = FAKE.newTask;
    byId('task_rows').insertAdjacentHTML('beforeend',
      '<tr><td><div><span>(' + task + ') | Compaction Test</span><div><button>Cancel</button>'
      + '<button>Hold</button></div></div></td></tr>'
      + '<tr><td>' + FAKE.agent + '</td><td onclick="openTask(\\'' + task + '\\')">'
      + FAKE.booked.creator + '</td><td>New Project</td></tr>');
    const option = document.createElement('option');
    option.textContent = '(' + task + ') [Compaction Test]';
    byId('task_select').appendChild(option);
  }}, 300);
}}
function projectView(on) {{
  for (const id of ['project_tabs', 'tasks']) byId(id).hidden = !on;
  byId('documents').hidden = true;
  byId('task_view').hidden = on;
}}
function openTask(task) {{
  document.body.dataset.opened = task;
  const b = task in FAKE.olderPos ? {{creator: 'Compactions', po: FAKE.olderPos[task], note: ''}} : FAKE.booked;
  byId('heading').textContent = 'TSK_' + task.slice(4) + ' PLN_' + '{PLN}'.slice(4) + ' Fake Builder';
  byId('task_select').value = '(' + task + ') [Compaction Test]';
  byId('task_view').innerHTML =
    '<div><div><h3>' + task + ' [Compaction Test]</h3></div><div><ul>'
    + '<li><strong>Lodged By:</strong> <span>' + FAKE.agent + '</span></li>'
    + '<li><strong>PO Number:</strong> <span>' + b.po + '</span></li></ul>'
    + '<div><hr><strong>Notes</strong><span id="notes"></span></div></div></div>'
    + '<div><div><h3>Client</h3></div><div><hr><ul><li><strong><span>Task Creator:</span></strong> <a href="#">'
    + b.creator + '</a></li></ul></div></div>'
    + taskDocs(FAKE.taskDocs || [FAKE.docFile || shownName]);
  byId('notes').innerText = b.note;  // MySys renders the Note's line breaks
  projectView(false);
}}
function taskBlock(heading, files) {{
  return '<div><button>Download All</button><span>Upload</span><input type="file"></div>'
    + '<div><h4>' + heading + ' (' + files.length + ')</h4><table><tr><td>Date</td><td>Document</td><td>Remove</td></tr>'
    + files.map((file) => '<tr><td>04 Dec 2026 10:34</td><td><a href="#"><i></i></a> <a href="#">' + file
      + '</a></td><td><span aria-label="close">Remove</span></td></tr>').join('')
    + '</table></div>';
}}
function taskDocs(files) {{
  return '<div>' + taskBlock('Client Documents', files) + '</div>'
    + '<div>' + taskBlock('Certified Documents', []) + '</div>';
}}
function choose(value) {{
  if (value !== '-- Select Task --') return;
  byId('heading').textContent = PROJECT_HEADING;
  projectView(true);
}}
function toggle() {{
  return FAKE.toggleHeading ? '<h4>Document Actions</h4>' : '<div>Document Actions</div>';
}}
function docSection(task, rows) {{
  const body = rows.length === 0 ? '<div>No Document Found</div>'
    : '<table><thead><tr><th></th><th>Type</th><th>File</th><th>Document</th></tr></thead><tbody>'
      + rows.map(([type, file]) => '<tr><td><input type="checkbox"></td><td>' + type + '</td><td>' + file
        + ' <a href="#">file_download 1 KB</a></td><td>' + type + '</td></tr>').join('')
      + '</tbody></table>';
  return '<div><div><h3>' + task + '</h3>' + toggle() + '</div>' + body + '</div>';
}}
function show(view) {{
  byId('tasks').hidden = view !== 'tasks';
  byId('create').hidden = view !== 'tasks';
  const docs = byId('documents');
  docs.hidden = view !== 'documents';
  if (view !== 'documents') return;
  if (FAKE.tabError === 'rows_then_none') {{
    const file = FAKE.docFile || shownName;
    docs.innerHTML = docSection('{PLN}', [])
      + docSection(FAKE.newTask, [['Client Documents', file], ['Client Documents', file]]);
    setTimeout(() => {{
      docs.innerHTML = docSection('{PLN}', []) + docSection(FAKE.newTask, []);
    }}, 2000);  // 2 s: a loaded laptop's first read still sees the rows
    return;
  }}
  if (FAKE.tabError === 'no_document') {{
    docs.innerHTML = docSection('{PLN}', []) + docSection(FAKE.newTask, []);
    return;
  }}
  if (FAKE.tabError === 'empty_table') {{
    const head = '<div><h3>' + FAKE.newTask + '</h3>' + toggle() + '</div>';
    docs.innerHTML = docSection('{PLN}', []) + '<div>' + head
      + '<table><thead><tr><th></th><th>Type</th><th>File</th><th>Document</th></tr></thead><tbody></tbody></table></div>';
    return;
  }}
  const whole = docSection('{PLN}', [])
    + docSection(FAKE.newTask, [['Client Documents', FAKE.docFile || shownName]]);
  if (!FAKE.docLate) {{ docs.innerHTML = whole; return; }}
  const head = '<div><h3>' + FAKE.newTask + '</h3>' + toggle() + '</div>';
  const early = FAKE.docLate === 'heading' ? ''
    : '<table><thead><tr><th></th><th>Type</th><th>File</th><th>Document</th></tr></thead><tbody></tbody></table>';
  docs.innerHTML = docSection('{PLN}', []) + '<div>' + head + early + '</div>';
  setTimeout(() => {{ docs.innerHTML = whole; }}, 400);
}}
</script>"""


# `browser` is tests/conftest.py's: one headless Chromium per module.


@pytest.fixture
def folder(tmp_path) -> Path:
    """A config folder: the committed live profile and Summit client file,
    `enabled` on, so the booker's kill-switch re-reads pass."""
    folder = tmp_path / "config"
    (folder / "clients").mkdir(parents=True)
    (folder / "live.toml").write_text(
        (CONFIG_DIR / "live.toml").read_text("utf-8"), "utf-8"
    )
    text = (CONFIG_DIR / "clients" / "summit.toml").read_text("utf-8")
    (folder / "clients" / "summit.toml").write_text(switched(text, True), "utf-8")
    return folder


@pytest.fixture
def serve(browser: Browser, tmp_path: Path) -> Iterator:
    """`serve(**fake)` writes `summit_mysys` to a file, which is base_url,
    and opens a fresh browser context; returns its page and the login."""
    contexts = []

    def open_page(**fake: object) -> tuple[Page, tuple[str, str, str]]:
        home = tmp_path / "mysys.html"
        home.write_text(summit_mysys(**fake), encoding="utf-8")  # type: ignore[arg-type]
        context = browser.new_context()
        contexts.append(context)
        page = context.new_page()
        # As the booker's `serve` (decisions, 14 Dec 2026, booking page
        # tests' waits): under load a click or read took over 2 s.
        page.set_default_timeout(BOOKING_LOAD_MS)
        # As the booker's `serve` (decisions, 11 Dec 2026, flaky booker
        # test): under load a fresh context's first goto of the local fake
        # can take over 2 s, so navigation gets the real 15 s load wait.
        page.set_default_navigation_timeout(15_000)
        return page, (home.as_uri(), "fake-user", "fake-password")

    yield open_page
    for context in contexts:
        context.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


@pytest.fixture(autouse=True)
def search(monkeypatch):
    """`driver.search_note` for W1's assignee check: the Note with Agent 2."""

    def fake(guard, page, base_url, username, password, note_id):
        row = summit_row(note_id, assignee=AGENT)
        return "panel", driver.NotePoolList(rows=(row,), total=1, pages=1)

    monkeypatch.setattr(driver, "search_note", fake)


def lookup_of(company: str, tasks) -> MySysLookup:
    return MySysLookup(
        search_rows=(SearchRow(pln=PLN, client_ref_no=CLIENT_REF, company=company),),
        more_pages=False,
        project_internal_no=CLIENT_REF,
        address=SUMMIT_ADDRESS,  # summit_pdf's site address (10 Dec 2026)
        project_tasks=tuple(
            ProjectTask(task_no=n, name=name, task_creator=c, status=s)
            for n, name, c, s, *_ in tasks
            if name != "Variation" and " | " not in name
        ),
        creator_rows=tuple(
            CreatorRow(
                task_no=n,
                lodged_by=lodged[0] if lodged else "Fake Lodger",
                task_creator=c,
                status=s,
            )
            for n, _, c, s, *lodged in tasks
        ),
    )


def proceed_for(company: str, tasks=TASKS) -> SummitProceed:
    """Summit's decision engine on a fake Note, PDF and project lookup (the
    peek's reads), with the committed creator table."""
    snapshot = NoteSnapshot(
        note_id=NOTE_ID,
        title=summit_titled(PO, company),
        body=LONG_BODY,
        attachment_names=(FILE,),
        project_linked=False,
        assignee="---",
    )
    decision = decide(
        snapshot,
        "---",
        readers.read(summit_pdf(PO, company)),
        lambda: lookup_of(company, tasks),
        companies=load_client("summit", "live", CONFIG_DIR).company,
        agent=AGENT,
    )
    assert isinstance(decision, SummitProceed)
    return decision


def run_book(served, guard, proceed, folder, stop_after="W2") -> str | None:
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
        project_rule=SummitProjectRule.agent_2(
            load_client("summit", "live", CONFIG_DIR).company, AGENT
        ),
        document_type="Client Documents",
        stop_after=stop_after,
    )


def actions(guard: ActionGuard) -> list[str]:
    return [action for action, _ in guard.history]


def booked(page: Page) -> dict:
    """What the form held at Submit."""
    body = page.locator("body")
    return {key: body.get_attribute(f"data-{key}") for key in ("creator", "po", "note")}


# --- the decided creator reaches the form and every read-back -----------------


def test_the_decided_creator_reaches_the_w1_form_and_every_read_back(
    serve, guard, folder
):
    # The previous-task rows: test_the_previous_task_s_creator_reaches_the_w1_form_and_every_read_back.
    company, creator = TABLE_COMPANY, TABLE_CREATOR
    served = serve(company=company, tasks=TASKS)
    page = served[0]
    proceed = proceed_for(company)
    assert proceed.creator == creator

    task_no = run_book(served, guard, proceed, folder)

    # W1's form and W2's new task row, detail and Documents tab read it back.
    assert task_no == NEW_TASK
    assert actions(guard) == REOPEN + FILL + W2
    assert booked(page) == {"creator": creator, "po": PO, "note": LONG_BODY}
    assert page.locator("body").get_attribute("data-opened") == NEW_TASK


def test_the_long_body_is_read_back_whitespace_collapsed_on_the_task_detail(
    serve, guard, folder
):
    # MySys shows the Note with its line breaks as <br>; the detail's Notes
    # read back with whitespace collapsed (SPEC -> Email body: as B1).
    served = serve(company=TABLE_COMPANY, tasks=TASKS)
    page = served[0]

    run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert page.locator("#notes br").count() == len(LONG_BODY.splitlines()) - 1


# --- the Creator select: read first, exact after stripping, else CREATOR_UNKNOWN


@pytest.mark.parametrize(
    "creators",
    [
        (" Compactions ", "NH Sub Floor"),  # surrounding whitespace on the option
        (" Compactions ", "NH Sub Floor"),  # non-breaking spaces
    ],
    ids=["spaces", "nbsp"],
)
def test_an_option_matching_after_stripping_whitespace_is_selected(
    creators, serve, guard, folder
):
    served = serve(company=TABLE_COMPANY, tasks=TASKS, creators=creators)
    page = served[0]

    run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert booked(page)["creator"] == TABLE_CREATOR


@pytest.mark.parametrize(
    "creators",
    [
        ("NH Sub Floor", "Fake Staff Two"),  # not offered
        ("compactions", "NH Sub Floor"),  # another case
        ("Compactions (left) Compactions (left)",),  # a repeated label
        ("Compaction", "Compactions Team"),  # near names
        ("Compactions", "Compactions"),  # offered twice
    ],
    ids=["absent", "case", "repeated-label", "near", "twice"],
)
def test_a_creator_not_exactly_one_option_is_write_not_started_with_nothing_selected(
    creators, serve, guard, folder
):
    served = serve(company=TABLE_COMPANY, tasks=TASKS, creators=creators)
    page = served[0]

    with pytest.raises(WriteNotStarted) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert (stopped.value.reason, stopped.value.step) == ("CREATOR_UNKNOWN", "W1")
    # The form was opened, nothing was selected or filled, nothing submitted.
    assert actions(guard) == [*REOPEN, "open_create_new_task"]
    assert page.is_closed()


# --- the previous task's creator (Joey, 23 Dec 2026) --------------------------

# Summit Renovations: the Task Creator of the highest task number.
PROJECT_COMPANY, PROJECT_CREATOR = "Summit Renovations", "Fake Project Creator"
# As live shows such a project (23 Dec 2026): a Task Name in the header, a
# Variation, and a compaction Agent 2 booked under the old rule.
NAMED = ("tsk_300003", "123456 FAKE JOB | Letter", "Fake Staff One", "Complete")
VARIATION = ("tsk_300009", "Variation", "Fake Staff Two", "Certification Passed")
OWN = ("tsk_300010", "Compaction Test", "Compactions", "Cancelled", AGENT)


def test_the_previous_task_s_creator_reaches_the_w1_form_and_every_read_back(
    serve, guard, folder
):
    served = serve(company=PROJECT_COMPANY, tasks=[NAMED, VARIATION, SITE_START, OWN])
    page = served[0]
    proceed = peek(served, guard, PROJECT_COMPANY)
    assert isinstance(proceed, SummitProceed)
    assert (proceed.creator, proceed.creator_from_project) == ("Fake Staff Two", True)
    guard.history = []

    task_no = run_book(served, guard, proceed, folder)

    assert task_no == NEW_TASK
    assert actions(guard) == REOPEN + FILL + W2
    assert booked(page)["creator"] == "Fake Staff Two"


def test_a_project_whose_only_task_has_a_task_name_is_not_skipped(serve, guard):
    # The Summit Renovations PO of 30 Nov 2026: CREATOR_UNKNOWN every run,
    # as no header with a Task Name was read.
    served = serve(company=PROJECT_COMPANY, tasks=[NAMED])

    proceed = peek(served, guard, PROJECT_COMPANY)

    assert isinstance(proceed, SummitProceed)
    assert proceed.creator == "Fake Staff One"


@pytest.mark.parametrize("tasks", [[CANCELLED, OWN], []], ids=["left-out", "no-task"])
def test_a_project_with_no_previous_task_takes_the_project_creator(
    tasks, serve, guard, folder
):
    # No task at all, its list loaded and empty, takes it too (Joey, 23 Dec 2026).
    served = serve(company=PROJECT_COMPANY, tasks=tasks)
    proceed = peek(served, guard, PROJECT_COMPANY)
    assert isinstance(proceed, SummitProceed)

    run_book(served, guard, proceed, folder)

    assert booked(served[0])["creator"] == PROJECT_CREATOR


def test_a_task_list_slow_to_load_still_gives_the_previous_task_s_creator(serve, guard):
    served = serve(company=PROJECT_COMPANY, tasks=TASKS, tasks_late_ms=1000)

    proceed = peek(served, guard, PROJECT_COMPANY)

    assert isinstance(proceed, SummitProceed)
    assert proceed.creator == "Fake Staff Two"


@pytest.mark.parametrize(
    "tasks", [[SITE_START, ENGINEERING], []], ids=["tasks", "none"]
)
def test_a_task_list_not_loaded_in_the_wait_is_creator_unknown(
    tasks, serve, guard, monkeypatch
):
    # Never the Project Creator on a list not known to have loaded: it could
    # be the wrong name (decisions, 23 Dec 2026).
    served = serve(company=PROJECT_COMPANY, tasks=tasks, tasks_late_ms=8000)
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 1500)

    assert peek(served, guard, PROJECT_COMPANY) == Skip(
        reason=SkipReason.CREATOR_UNKNOWN
    )
    if tasks:  # they were there, only late
        served[0].get_by_text("(tsk_300002) | Engineering").wait_for()


# A previous task's creator may have left the company: not in the Creator
# select, on a compaction-only PO (decisions, 23 Dec 2026).


def test_a_previous_task_s_creator_not_in_the_select_is_task_form_differs(
    serve, guard, folder
):
    served = serve(company=PROJECT_COMPANY, tasks=TASKS, creators=("Fake Staff One",))

    with pytest.raises(TaskFormDiffers) as stopped:
        run_book(served, guard, proceed_for(PROJECT_COMPANY), folder)

    assert (stopped.value.reason, stopped.value.step) == ("CREATOR_UNKNOWN", "W1")
    assert actions(guard) == [*REOPEN, "open_create_new_task"]  # nothing selected
    assert served[0].is_closed()  # the form is abandoned


def test_a_fixed_creator_not_in_the_select_still_stops_the_run(serve, guard, folder):
    served = serve(company=TABLE_COMPANY, tasks=TASKS, creators=("Fake Staff One",))

    with pytest.raises(WriteNotStarted) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert type(stopped.value) is WriteNotStarted


def test_any_other_form_difference_on_a_previous_task_row_still_stops_the_run(
    serve, guard, folder
):
    served = serve(company=PROJECT_COMPANY, tasks=TASKS, filed="Other.pdf")

    with pytest.raises(WriteNotStarted) as stopped:
        run_book(served, guard, proceed_for(PROJECT_COMPANY), folder)

    assert type(stopped.value) is WriteNotStarted
    assert stopped.value.field == "documents"
    assert "submit_task" not in actions(guard)


@pytest.mark.parametrize(
    "later",
    [
        ("tsk_300011", "Retaining Wall", "Fake Staff Three", "Active"),
        ("tsk_300011", "Variation", "Fake Staff Three", "Active"),
    ],
    ids=["task", "variation"],
)
def test_a_newer_task_by_someone_else_since_the_peek_is_write_not_started(
    later, serve, guard, folder
):
    served = serve(company=PROJECT_COMPANY, tasks=[*TASKS, later])
    proceed = proceed_for(PROJECT_COMPANY)

    with pytest.raises(WriteNotStarted) as stopped:
        run_book(served, guard, proceed, folder)

    assert stopped.value.step == "W1"
    assert stopped.value.detail == "project changed since the decision"
    assert actions(guard) == REOPEN  # Create New Task never opened


def test_a_newer_task_by_the_same_creator_does_not_stop_w1(serve, guard, folder):
    later = ("tsk_300011", "Retaining Wall", "Fake Staff Two", "Active")
    served = serve(company=PROJECT_COMPANY, tasks=[*TASKS, later])

    run_book(served, guard, proceed_for(PROJECT_COMPANY), folder)

    assert booked(served[0])["creator"] == "Fake Staff Two"


# --- a second compaction on one project (decisions, 15 Dec 2026) --------------
# Summit's own rule and decision on the driver's reads of the page. More of
# W1's checks on the older tasks: tests/test_booker_offline.py.

# Live Compaction Test tasks already on the project, and one task's reads.
OLDEST = ("tsk_199999", "Compaction Test", "Compactions", "On-hold Notes: fake")
OLDER = ("tsk_200000", "Compaction Test", "Compactions", "Certification Passed")
READ_ONE = ["open_new_task_detail", "back_to_project"]


def peek(
    served, guard: ActionGuard, company: str = TABLE_COMPANY
) -> Skip | SummitProceed:
    """The project read by the driver under Summit's rule, judged by
    Summit's decision engine."""
    page, login = served
    companies = load_client("summit", "live", CONFIG_DIR).company
    lookup = driver.project_lookup(
        guard, page, *login, CLIENT_REF, SummitProjectRule.agent_2(companies, AGENT)
    )
    return decide(
        NoteSnapshot(
            note_id=NOTE_ID,
            title=summit_titled(PO, company),
            body=LONG_BODY,
            attachment_names=(FILE,),
            project_linked=False,
            assignee="---",
        ),
        "---",
        readers.read(summit_pdf(PO, company)),
        lambda: lookup,
        companies=companies,
        agent=AGENT,
    )


def test_a_second_compaction_is_booked_beside_the_older_ones(serve, guard, folder):
    pos = {OLDEST[0]: "123456/020/03", OLDER[0]: "123456/020/02"}
    served = serve(company=TABLE_COMPANY, tasks=[OLDEST, *TASKS, OLDER], older_pos=pos)

    proceed = peek(served, guard)

    # Each live task opened and read, the Cancelled one never.
    assert actions(guard) == REOPEN + READ_ONE * 2
    assert isinstance(proceed, SummitProceed)
    assert proceed.other_po_task_nos == (OLDEST[0], OLDER[0])
    guard.history = []

    task_no = run_book(served, guard, proceed, folder)

    # W1 reads the older tasks' PO again; W2 opens the new task only.
    assert task_no == NEW_TASK
    assert actions(guard) == REOPEN + READ_ONE * 2 + FILL + W2
    assert booked(served[0])["po"] == PO
    assert served[0].locator("body").get_attribute("data-opened") == NEW_TASK


@pytest.mark.parametrize(
    "older_pos",
    [
        {OLDEST[0]: "123456/020/02", OLDER[0]: PO},
        {OLDEST[0]: PO, OLDER[0]: "123456/020/02"},
        {OLDEST[0]: "---", OLDER[0]: "123456/020/02"},
        {OLDEST[0]: "123456/020/02", OLDER[0]: ""},
    ],
    ids=["same-po-last", "same-po-first", "dashes", "blank"],
)
def test_a_live_task_with_this_po_or_none_is_a_duplicate(older_pos, serve, guard):
    served = serve(company=TABLE_COMPANY, tasks=[OLDEST, OLDER], older_pos=older_pos)

    assert peek(served, guard) == Skip(reason=SkipReason.DUPLICATE_TASK)


def test_summit_s_w1_stops_when_an_older_task_now_shows_this_po(serve, guard, folder):
    before = {OLDER[0]: "123456/020/02"}
    proceed = peek(serve(company=TABLE_COMPANY, tasks=[OLDER], older_pos=before), guard)
    guard.history = []
    served = serve(company=TABLE_COMPANY, tasks=[OLDER], older_pos={OLDER[0]: PO})

    with pytest.raises(WriteNotStarted):
        run_book(served, guard, proceed, folder)

    assert actions(guard) == REOPEN + READ_ONE  # read again, the form never opened


def test_w1_s_reopen_drops_a_cancelled_twin_project_from_the_search(
    serve, guard, folder
):
    # The search row's Status cell is read: the Cancelled project with the
    # same Client Ref No. doesn't make the match ambiguous at W1.
    served = serve(company=TABLE_COMPANY, tasks=TASKS, cancelled_twin=True)

    task_no = run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert task_no == NEW_TASK


# --- the Documents file name: the PDF's, or with every "-" filed as "_" --------


@pytest.mark.parametrize(
    ("filed", "doc_file"),
    [(None, None), (FILED, FILED), (None, FILED), (FILED, FILE)],
    ids=["as-is", "underscored", "underscored-at-w2", "underscored-at-w1"],
)
def test_the_documents_name_is_the_pdfs_or_every_dash_filed_as_underscore(
    filed, doc_file, serve, guard, folder
):
    served = serve(company=TABLE_COMPANY, tasks=TASKS, filed=filed, doc_file=doc_file)

    task_no = run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert task_no == NEW_TASK


@pytest.mark.parametrize(
    "filed",
    [
        "PO_123456-020-01-READY.pdf",  # only some "-" filed as "_"
        "PO-123456-020-01-READY (1).pdf",  # a near match
        "PO 123456 020 01 READY.pdf",  # "-" as a space
    ],
    ids=["partly-underscored", "near", "spaces"],
)
def test_any_other_documents_name_at_w1_is_write_not_started(
    filed, serve, guard, folder
):
    served = serve(company=TABLE_COMPANY, tasks=TASKS, filed=filed)
    page = served[0]

    with pytest.raises(WriteNotStarted) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert stopped.value.field == "documents"
    assert "submit_task" not in actions(guard)
    assert page.is_closed()


def test_any_other_documents_name_at_w2_is_an_accuracy_breach(serve, guard, folder):
    served = serve(
        company=TABLE_COMPANY, tasks=TASKS, doc_file="PO_123456-020-01-READY.pdf"
    )

    with pytest.raises(AccuracyBreach) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert (stopped.value.field, stopped.value.step) == ("document_file", "W2")


@pytest.mark.parametrize("doc_late", ["heading", "header"])
def test_w2_waits_for_the_new_tasks_document_row(doc_late, serve, guard, folder):
    # Live 3 Dec 2026 (issue 256): the Documents tab was read before the new
    # task's row showed; MySys had exactly the one row.
    served = serve(company=TABLE_COMPANY, tasks=TASKS, doc_late=doc_late)

    task_no = run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert task_no == NEW_TASK


def test_w2_counts_only_section_headings(serve, guard, folder):
    # A heading inside a task's section that names no task or project (here
    # Document Actions) does not hide the task's own section.
    served = serve(
        company=TABLE_COMPANY, tasks=TASKS, doc_late="header", toggle_heading=True
    )

    task_no = run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert task_no == NEW_TASK


# --- W2's fallback: the task's own Client Documents block (issue 268) ---------


def test_w2_books_on_the_tasks_own_block_when_the_documents_tab_shows_nothing(
    serve, guard, folder
):
    # Live 4 Dec 2026 (issue 268): the project's Documents tab hit a server
    # error and showed "No Document Found" in every section; the task's own
    # detail screen showed "Client Documents (1)" with the PDF. Joey
    # approved this pass path on 4 Dec 2026.
    served = serve(company=TABLE_COMPANY, tasks=TASKS, tab_error="no_document")

    task_no = run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert task_no == NEW_TASK
    assert actions(guard) == REOPEN + FILL + W2


# The one run-output line for a fallback pass (PR 277 review, Nit 3;
# decisions, 7 Dec 2026, SPEC.md W2 "Back and the document").
FALLBACK_LINE = (
    "INFO  W2: document read on the task's own block (Documents tab empty)\n"
)


def test_a_w2_fallback_pass_prints_one_info_line(serve, guard, folder, capsys):
    served = serve(company=TABLE_COMPANY, tasks=TASKS, tab_error="no_document")

    assert run_book(served, guard, proceed_for(TABLE_COMPANY), folder) == NEW_TASK
    assert capsys.readouterr().out == FALLBACK_LINE


def test_a_normal_w2_pass_prints_nothing(serve, guard, folder, capsys):
    served = serve(company=TABLE_COMPANY, tasks=TASKS)

    assert run_book(served, guard, proceed_for(TABLE_COMPANY), folder) == NEW_TASK
    assert capsys.readouterr().out == ""


def test_w2_s_fallback_takes_the_filed_as_name(serve, guard, folder):
    served = serve(
        company=TABLE_COMPANY, tasks=TASKS, filed=FILED, tab_error="no_document"
    )

    assert run_book(served, guard, proceed_for(TABLE_COMPANY), folder) == NEW_TASK


@pytest.mark.parametrize(
    "task_docs",
    [(), (FILE, FILE), ("PO_123456-020-01-READY.pdf",)],
    ids=["no-row", "two-rows", "wrong-file"],
)
def test_w2_s_fallback_is_an_accuracy_breach_unless_one_row_has_the_pdf(
    task_docs, serve, guard, folder
):
    served = serve(
        company=TABLE_COMPANY,
        tasks=TASKS,
        tab_error="no_document",
        task_docs=task_docs,
    )

    with pytest.raises(AccuracyBreach) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert (stopped.value.field, stopped.value.step) == ("documents", "W2")
    assert "open_project_tasks" not in actions(guard)


def test_w2_s_fallback_needs_no_document_found_on_the_tab(serve, guard, folder):
    # The tab's section with an empty table and no "No Document Found" is
    # not the shape issue 268 saw: the task's block does not pass it.
    served = serve(company=TABLE_COMPANY, tasks=TASKS, tab_error="empty_table")

    with pytest.raises(AccuracyBreach) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert (stopped.value.field, stopped.value.step) == ("documents", "W2")


def test_w2_s_fallback_needs_every_read_of_the_tab_empty(serve, guard, folder):
    # Two rows on an early read, "No Document Found" after: one read that
    # counted had rows, so the task's block does not pass it (PR review).
    served = serve(company=TABLE_COMPANY, tasks=TASKS, tab_error="rows_then_none")

    with pytest.raises(AccuracyBreach) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert (stopped.value.field, stopped.value.step) == ("documents", "W2")


def test_a_tab_row_with_another_file_is_a_breach_whatever_the_task_block_shows(
    serve, guard, folder
):
    # One row on the tab is read as now: the task's block never overrides it.
    served = serve(
        company=TABLE_COMPANY,
        tasks=TASKS,
        doc_file="PO_123456-020-01-READY.pdf",
        task_docs=(FILE,),
    )

    with pytest.raises(AccuracyBreach) as stopped:
        run_book(served, guard, proceed_for(TABLE_COMPANY), folder)

    assert (stopped.value.field, stopped.value.step) == ("document_file", "W2")


# --- the command: `run --client summit` books up to its cap -------------------

RUN = ["run", "--site", "live", "--client", "summit"]
STAFF = "Fake Admin"  # a staff user as the original assignee
POOL = "PO Allocation Pool"
AT_0759_PERTH = datetime(2026, 11, 24, 23, 59, tzinfo=UTC)  # any assignee
AT_1000_PERTH = datetime(2026, 11, 25, 2, 0, tzinfo=UTC)  # only `---`


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Fake Summit secrets, temp, logs and a config folder with the
    committed live profile (its trace off) and Summit client file (fake
    mailbox and sender, `enabled` on)."""
    for name in secrets.SECRET_NAMES:
        monkeypatch.delenv(f"PO_AGENT_{name.upper()}", raising=False)
    monkeypatch.setenv("PO_AGENT_MYSYS_LIVE_SUMMIT_USERNAME", "fake-summit-user")
    monkeypatch.setenv("PO_AGENT_MYSYS_LIVE_SUMMIT_PASSWORD", "fake-summit-pass")
    previous = keyring.get_keyring()
    keyring.set_keyring(NullKeyring())
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(cli, "LOGS_DIR", tmp_path / "logs")
    folder = tmp_path / "config"
    (folder / "clients").mkdir(parents=True)
    live = (CONFIG_DIR / "live.toml").read_text("utf-8").splitlines()
    live = [line for line in live if not line.startswith("trace_dir")]
    live.append(f'trace_dir = "{(tmp_path / "trace").as_posix()}"')
    (folder / "live.toml").write_text("\n".join(live) + "\n", "utf-8")
    text = switched((CONFIG_DIR / "clients" / "summit.toml").read_text("utf-8"), True)
    for old, new in (
        (
            'source_filter = "support@prompteng.com.au"',
            f'source_filter = "{SUMMIT_MAILBOX}"',
        ),
        ('sender = "noreply@summithomesgroup.com.au"', f'sender = "{SUMMIT_SENDER}"'),
    ):
        assert text.count(old) == 1
        text = text.replace(old, new)
    (folder / "clients" / "summit.toml").write_text(text, "utf-8")
    monkeypatch.setattr(cli, "CONFIG_DIR", folder)
    yield monkeypatch
    keyring.set_keyring(previous)


def fake_mysys(env, tmp_path, notes, **kwargs) -> FakeMySys:
    rows = tuple(
        summit_row(
            note_id,
            title=summit_titled(f"{note.internal_no}/020/01"),
            assignee=note.assignee,
        )
        for note_id, note in notes.items()
    )
    fake = FakeMySys(
        notes=notes,
        rows=rows,
        config_dir=tmp_path / "config",
        kill_file="clients/summit.toml",
        logs_dir=tmp_path / "logs",
        note_users=(AGENT, STAFF),
        note_pools=(POOL,),
        **kwargs,
    )
    return install(env, fake, summit=True)


def capped(tmp_path: Path, cap: int) -> None:
    """The env's Summit client file with `max_notes_per_run = cap`, whatever
    the committed file says, so a cap test never depends on it."""
    file = tmp_path / "config" / "clients" / "summit.toml"
    text, count = re.subn(
        r"(?m)^max_notes_per_run = \d+",
        f"max_notes_per_run = {cap}",
        file.read_text("utf-8"),
    )
    assert count == 1
    file.write_text(text, "utf-8")


def run_summit(env, capsys, at: datetime) -> tuple[int, list[str]]:
    env.setattr(controls, "now", lambda: at)
    code = cli.main(RUN)
    out = capsys.readouterr()
    assert out.err == ""
    return code, out.out.splitlines()


def notes_of(lines: list[str]) -> list[dict]:
    return [json.loads(x.removeprefix("NOTE  ")) for x in lines if x.startswith("NOTE")]


def alerts_of(lines: list[str]) -> list[tuple[str, dict]]:
    found = []
    for line in lines:
        if line.startswith("ALERT "):
            kind, _, body = line.removeprefix("ALERT ").partition(" ")
            found.append((kind, json.loads(body)))
    return found


def summary_of(lines: list[str]) -> dict:
    assert lines[-1].startswith("RUN_SUMMARY ")
    return json.loads(lines[-1].removeprefix("RUN_SUMMARY "))


def test_run_client_summit_books_one_note_per_run_at_cap_1(env, capsys, tmp_path):
    # Two Notes that would both be booked; the client file's cap is 1.
    fake = fake_mysys(
        env,
        tmp_path,
        {"462002": summit_note("654321/020/01"), "462001": summit_note()},
    )
    capped(tmp_path, 1)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert notes_of(lines) == [
        {
            "note_id": "462002",  # newest first
            "outcome": "booked",
            "reason": None,
            "field": None,
            "po_number": "654321/020/01",  # the full PO
            "pln": "pln_20001",
            "task_id": "tsk_200002",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_aud": 0.0,
        }
    ]
    assert "INFO  run cap reached: 1 notes left for the next run" in lines
    summary = summary_of(lines)
    assert (summary["client"], summary["booked"], summary["exit_code"]) == (
        "summit",
        1,
        0,
    )
    # Agent 2 lodges and solves; the table's creator is set and read back;
    # W2's Documents Type is the client file's.
    assert fake.creators == [
        ("fill", "Compactions"),
        ("task_row", "Compactions"),
        ("open_detail", "Compactions"),
        ("detail", "Compactions"),
    ]
    assert {agent for _, agent in fake.agents} == {AGENT}
    assert fake.document_types == ["Client Documents"]
    assert fake.notes["462002"].assignee == AGENT  # booked: never returned
    assert not [c for c in fake.calls if c.startswith("find_again 462001")]


def test_run_client_summit_books_several_notes_in_one_run(env, capsys, tmp_path):
    # Three Notes that would all be booked; the client file's cap is 2: the
    # run books the two newest, one after the other, and leaves the third
    # untouched for the next run (decisions, 27 Nov 2026, Summit cap 15).
    fake = fake_mysys(
        env,
        tmp_path,
        {
            "462003": summit_note(
                "654322/020/01", lookup=summit_lookup("654322", pln="pln_20003")
            ),
            "462002": summit_note(
                "654321/020/01", lookup=summit_lookup("654321", pln="pln_20002")
            ),
            "462001": summit_note(),
        },
    )
    capped(tmp_path, 2)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert [
        (n["note_id"], n["outcome"], n["po_number"], n["pln"]) for n in notes_of(lines)
    ] == [
        ("462003", "booked", "654322/020/01", "pln_20003"),  # newest first
        ("462002", "booked", "654321/020/01", "pln_20002"),  # its own project
    ]
    assert "INFO  run cap reached: 1 notes left for the next run" in lines
    assert alerts_of(lines) == []
    summary = summary_of(lines)
    assert (summary["client"], summary["booked"], summary["exit_code"]) == (
        "summit",
        2,
        0,
    )
    assert fake.notes["462003"].assignee == AGENT  # booked: never returned
    assert fake.notes["462002"].assignee == AGENT
    assert fake.notes["462001"].assignee != AGENT  # never taken
    assert not [c for c in fake.calls if c.startswith("find_again 462001")]


def test_a_second_note_for_a_project_booked_in_the_same_run_is_a_duplicate(
    env, capsys, tmp_path
):
    # The same PO sent twice: with a cap above 1 both Notes are peeked in one
    # run. The second Note's peek reads the project's Tasks table again and
    # finds the Compaction Test task the first booking added (decisions, 27
    # Nov 2026, Summit cap 15), so it is never taken.
    fake = fake_mysys(
        env,
        tmp_path,
        {"462002": summit_note(), "462001": summit_note()},
    )
    capped(tmp_path, 2)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert [(n["note_id"], n["outcome"], n["reason"]) for n in notes_of(lines)] == [
        ("462002", "booked", None),
        ("462001", "untouched", "DUPLICATE_TASK"),
    ]
    assert alerts_of(lines) == []
    assert summary_of(lines)["booked"] == 1
    assert [c for c in fake.calls if c.startswith("submit")] == ["submit 462002"]
    assert fake.notes["462001"].assignee != AGENT  # never taken


# Two or three compaction tasks under one PLN (decisions, 15 Dec 2026).


def submits(fake: FakeMySys) -> list[str]:
    return [c for c in fake.calls if c.startswith("submit")]


def test_two_compaction_pos_for_one_project_are_both_booked_in_one_run(
    env, capsys, tmp_path
):
    second = "123456/020/02"
    fake = fake_mysys(
        env, tmp_path, {"462002": summit_note(second), "462001": summit_note()}
    )
    fake.rows = (
        summit_row("462002", title=summit_titled(second)),
        summit_row("462001", title=summit_titled()),
    )
    capped(tmp_path, 2)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert [
        (n["note_id"], n["outcome"], n["po_number"], n["pln"], n["task_id"])
        for n in notes_of(lines)
    ] == [
        ("462002", "booked", second, "pln_20001", "tsk_200002"),
        ("462001", "booked", "123456/020/01", "pln_20001", "tsk_200003"),
    ]
    assert alerts_of(lines) == []
    # Each task carries its own PO.
    assert fake.booked == {
        "123456": [("tsk_200002", second), ("tsk_200003", "123456/020/01")]
    }


def test_the_same_po_sent_again_after_its_booking_is_a_duplicate_in_a_later_run(
    env, capsys, tmp_path
):
    fake = fake_mysys(env, tmp_path, {"462001": summit_note()})
    run_summit(env, capsys, AT_1000_PERTH)
    assert submits(fake) == ["submit 462001"]
    # The next run: the booked Note left the pool; a fresh copy came in.
    env.setattr(run.driver, "recheck_hold", lambda *_: "on_hold")
    fake.notes["462005"] = summit_note()
    fake.rows = (summit_row("462005", title=summit_titled()),)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert [(n["note_id"], n["outcome"], n["reason"]) for n in notes_of(lines)] == [
        ("462005", "untouched", "DUPLICATE_TASK")
    ]
    assert submits(fake) == ["submit 462001"]


@pytest.mark.parametrize("stop", ["new_task", "detail", "open_hold", "link", "solved"])
def test_a_note_stopped_after_submit_is_never_booked_again(stop, env, capsys, tmp_path):
    # The task exists with its PO Number once Submit is pressed; a person
    # gives the Note back, unlinked, and the next run reads the task.
    note = summit_note(fail_at=stop)
    fake = fake_mysys(env, tmp_path, {"462001": note})
    code, lines = run_summit(env, capsys, AT_1000_PERTH)
    assert code == 1
    assert [kind for kind, _ in alerts_of(lines)] == ["PARTIAL_WRITE"]
    note.fail_at = None
    note.assignee = UNASSIGNED
    # From W4 on the task was read back On Hold, so the next run re-reads it.
    env.setattr(run.driver, "recheck_hold", lambda *_: "on_hold")

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert [(n["outcome"], n["reason"]) for n in notes_of(lines)] == [
        ("untouched", "DUPLICATE_TASK")
    ]
    assert submits(fake) == ["submit 462001"]


@pytest.mark.parametrize("original", [STAFF, POOL])
def test_a_creator_not_in_the_select_stops_and_returns_the_note(
    original, env, capsys, tmp_path
):
    note = summit_note(assignee=original)
    fake = fake_mysys(env, tmp_path, {NOTE_ID: note}, creator_options=("NH Sub Floor",))

    code, lines = run_summit(env, capsys, AT_0759_PERTH)

    assert code == 1
    ((kind, alert),) = alerts_of(lines)
    assert kind == "UNEXPECTED_SCREEN"  # WriteNotStarted's ALERT
    assert "reason=CREATOR_UNKNOWN" in alert["detail"]
    assert alert["step"] == "W1"  # the ops runbook keys on the step
    assert "Note not returned" not in alert["detail"]
    assert notes_of(lines) == []
    assert fake.notes[NOTE_ID].assignee == original
    assert not [c for c in fake.calls if c.startswith("submit")]


PREVIOUS_TASK_COMPANIES = (
    "Summit Projects",
    "Summit Renovations",
    "Summit Homes Display",
)


def previous_task_note(company: str, *, items=("COMPACTION TEST",), **kwargs):
    """A Note whose creator is its project's previous task's, Fake Staff One."""
    return summit_note(
        pdf=summit_pdf(PO, company, items=items),
        lookup=summit_lookup(company=company),
        **kwargs,
    )


@pytest.mark.parametrize("original", [UNASSIGNED, STAFF, POOL])
@pytest.mark.parametrize("company", PREVIOUS_TASK_COMPANIES)
def test_a_previous_task_s_creator_not_in_the_select_skips_only_its_note(
    company, original, env, capsys, tmp_path
):
    # Someone who left: the same Note would stop every hourly run, and the
    # Notes after it would never be booked (decisions, 23 Dec 2026).
    note = previous_task_note(company, assignee=original)
    other = summit_note("654321/020/01", assignee=original)
    fake = fake_mysys(
        env,
        tmp_path,
        {"462002": note, "462001": other},
        creator_options=("Compactions",),
    )

    code, lines = run_summit(env, capsys, AT_0759_PERTH)

    assert code == 0
    assert note.assignee == original
    assert [(n["note_id"], n["outcome"], n["reason"]) for n in notes_of(lines)] == [
        ("462002", "skipped", "FORM_NOT_AS_EXPECTED"),
        ("462001", "booked", None),
    ]
    ((kind, alert),) = alerts_of(lines)
    assert (kind, alert["note_id"], alert["step"]) == (
        "UNEXPECTED_SCREEN",
        "462002",
        "W1",
    )
    assert "reason=CREATOR_UNKNOWN" in alert["detail"]
    assert submits(fake) == ["submit 462001"]


def test_any_other_form_difference_on_a_previous_task_note_stops_the_run(
    env, capsys, tmp_path
):
    note = previous_task_note("Summit Projects", fail_at="fill")
    fake_mysys(
        env,
        tmp_path,
        {NOTE_ID: note},
    )

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    assert note.assignee == UNASSIGNED
    assert notes_of(lines) == []


def test_a_dashes_original_stopped_at_w1_goes_back_by_the_assignee_unlink(
    env, capsys, tmp_path
):
    # Joey, 27 Nov 2026: a taken `---` Note goes back by the Assignee
    # block's user Unlink (replaces 26 Nov's "先留給 Agent 2").
    fake = fake_mysys(
        env, tmp_path, {NOTE_ID: summit_note()}, creator_options=("NH Sub Floor",)
    )

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    ((kind, alert),) = alerts_of(lines)
    assert kind == "UNEXPECTED_SCREEN"
    assert "reason=CREATOR_UNKNOWN" in alert["detail"]
    assert alert["step"] == "W1"
    assert "Note not returned" not in alert["detail"]
    assert fake.notes[NOTE_ID].assignee == "---"
    assert not [c for c in fake.calls if c.startswith("submit")]


def test_a_dashes_original_whose_unlink_fails_stays_with_agent_2_naming_the_reason(
    env, capsys, tmp_path
):
    # The Unlink refused or not read back: the Note stays with Agent 2 and
    # the ALERT still says why the booking stopped.
    fake = fake_mysys(
        env, tmp_path, {NOTE_ID: summit_note()}, creator_options=("NH Sub Floor",)
    )
    fake.fail_return = True

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    ((kind, alert),) = alerts_of(lines)
    assert kind == "UNEXPECTED_SCREEN"
    assert alert["detail"].startswith("run stopped; Note not returned")
    assert "reason=CREATOR_UNKNOWN" in alert["detail"]
    assert alert["note_id"] == NOTE_ID
    assert fake.notes[NOTE_ID].assignee == AGENT
    assert not [c for c in fake.calls if c.startswith("submit")]


# --- the hold re-check in a Summit run ----------------------------------------
# Feature Map gap 4 (Joey, 11 Dec 2026). SPEC.md -> the hold re-check
# (decisions, 11 Nov 2026; per client since 9.5): after the login, before
# any Note, the run re-reads its own site's and client's bookings of today
# and the previous working day, newest first, read only, by its client's
# project rule; a lost hold is ALERT HOLD_LOST with the booking's Note ID
# and the run goes on, exit 0. `driver.recheck_hold` (the MySys reads) is
# faked as tests/test_hold_recheck.py fakes it.

TUESDAY = date(2026, 11, 24)  # AT_1000_PERTH is Wednesday 25 Nov


def seed_booking(
    tmp_path: Path, note_id: str, task_id: str, *, site: str, client: str
) -> None:
    """A `booked` event, as an earlier run wrote it, in Tuesday's file."""
    log = trace.Trace("20261124T010203Z-abcd")
    log.start(tmp_path / "trace", TUESDAY)
    log.booked(
        note_id=note_id,
        pln="pln_20011",
        task_id=task_id,
        internal_no="123411",
        site=site,
        client=client,
    )


def test_a_summit_run_rechecks_its_own_live_bookings_before_any_note(
    env, capsys, tmp_path
):
    seed_booking(tmp_path, "462011", "tsk_200011", site="live", client="summit")
    seed_booking(tmp_path, "462012", "tsk_200012", site="live", client="summit")
    seed_booking(tmp_path, "300013", "tsk_200013", site="live", client="b1")
    seed_booking(tmp_path, "462014", "tsk_200014", site="test", client="summit")
    fake = fake_mysys(env, tmp_path, {"462001": summit_note()})
    capped(tmp_path, 1)
    rules = []

    def recheck_hold(guard, page, base_url, username, password, booked, rule):
        fake.calls.append(f"recheck {booked.task_id}")
        rules.append(rule)
        return {"tsk_200011": "not_on_hold"}.get(booked.task_id, "on_hold")

    env.setattr(run.driver, "recheck_hold", recheck_hold)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    # Summit's live bookings only, newest first; never B1's or the test site's.
    rechecks = [c for c in fake.calls if c.startswith("recheck ")]
    assert rechecks == ["recheck tsk_200012", "recheck tsk_200011"]
    assert all(isinstance(rule, SummitProjectRule) for rule in rules)
    assert len(rules) == 2
    calls = fake.calls
    assert calls.index("login") < calls.index("recheck tsk_200012")
    assert calls.index("recheck tsk_200011") < calls.index("open_note_pool")
    assert alerts_of(lines) == [
        (
            "HOLD_LOST",
            {
                "note_id": "462011",
                "step": "hold_check",
                "detail": "booked task not on hold",
            },
        )
    ]
    assert "INFO  hold re-check: 2 checked, 1 not on hold" in lines
    # The run went on and booked its Note.
    assert [(n["note_id"], n["outcome"]) for n in notes_of(lines)] == [
        ("462001", "booked")
    ]
    assert summary_of(lines)["exit_code"] == 0


# --- a Base Cut Inspection on the PO (Joey, 17 Dec 2026; task 9.16) -------------
# The screens themselves: tests/test_base_cut_booking.py.

BOTH_ITEMS = ("COMPACTION TEST", "BASE CUT INSPECTION")


def base_cut_note(items=BOTH_ITEMS, *, po=PO, **kwargs):
    return summit_note(po, pdf=summit_pdf(po, items=items), **kwargs)


def trace_events(tmp_path: Path) -> list[dict]:
    files = sorted((tmp_path / "trace").glob("*.jsonl"))
    return [json.loads(x) for f in files for x in f.read_text("utf-8").splitlines()]


def hold_events(tmp_path: Path) -> list[tuple[str, str, str | None]]:
    """The trace's held and booked events: name, task and its type."""
    return [
        (e["name"], e["task_id"], e.get("task_name"))
        for e in trace_events(tmp_path)
        if e["name"] in ("held", "booked")
    ]


def test_a_po_with_both_items_makes_both_tasks_and_one_note_line(env, capsys, tmp_path):
    fake = fake_mysys(env, tmp_path, {"462001": base_cut_note()})

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    (note,) = notes_of(lines)
    assert (note["outcome"], note["task_id"]) == ("booked", "tsk_200002/tsk_200003")
    assert alerts_of(lines) == []
    assert summary_of(lines)["booked"] == 1  # Notes, not tasks
    assert fake.booked_names == {
        "tsk_200002": "Compaction Test",
        "tsk_200003": "Base Cut Inspection",
    }
    # The compaction On Hold, then the base cut On Hold, the Note once.
    names = [call.split(" ")[0] for call in fake.calls]
    order = ["submit", "on_hold", "reopen", "submit", "on_hold", "link", "solved"]
    found = [n for n in names if n in set(order)]
    assert found == ["reopen", *order]
    # Both are held and booked tasks of the hold re-check; only a Base Cut's
    # event names its type.
    assert hold_events(tmp_path) == [
        ("held", "tsk_200002", None),
        ("held", "tsk_200003", "Base Cut Inspection"),
        ("booked", "tsk_200002", None),
        ("booked", "tsk_200003", "Base Cut Inspection"),
    ]


def test_both_tasks_of_a_previous_task_company_get_that_creator(env, capsys, tmp_path):
    note = previous_task_note("Summit Renovations", items=BOTH_ITEMS)
    fake = fake_mysys(env, tmp_path, {"462001": note})

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert notes_of(lines)[0]["task_id"] == "tsk_200002/tsk_200003"
    assert set(fake.booked_names.values()) == {
        "Compaction Test",
        "Base Cut Inspection",
    }
    filled = [creator for step, creator in fake.creators if step == "fill"]
    assert filled == ["Fake Staff One"] * 2
    assert {creator for _, creator in fake.creators} == {"Fake Staff One"}


def test_a_base_cut_only_po_books_one_task_held(env, capsys, tmp_path):
    fake = fake_mysys(
        env, tmp_path, {"462001": base_cut_note(("BASE CUT INSPECTION",))}
    )

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert notes_of(lines)[0]["task_id"] == "tsk_200002"
    assert fake.booked_names == {"tsk_200002": "Base Cut Inspection"}
    assert len([c for c in fake.calls if c.startswith("on_hold")]) == 1
    assert hold_events(tmp_path) == [
        ("held", "tsk_200002", "Base Cut Inspection"),
        ("booked", "tsk_200002", "Base Cut Inspection"),
    ]


def test_the_next_run_rechecks_both_holds_and_only_alerts_a_lost_one(
    env, capsys, tmp_path
):
    # W4 stops: the Base Cut's hold is re-checked from its held event.
    fake_mysys(env, tmp_path, {"462001": base_cut_note(fail_at="link")})
    assert run_summit(env, capsys, AT_1000_PERTH)[0] == 1
    fake_mysys(env, tmp_path, {})
    rechecked = []

    def recheck_hold(guard, page, base_url, username, password, booked, rule):
        rechecked.append((booked.task_id, booked.task_name))
        return "not_on_hold" if booked.task_id == "tsk_200003" else "on_hold"

    env.setattr(run.driver, "recheck_hold", recheck_hold)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert rechecked == [
        ("tsk_200003", "Base Cut Inspection"),
        ("tsk_200002", "Compaction Test"),
    ]
    assert alerts_of(lines) == [
        (
            "HOLD_LOST",
            {
                "note_id": "462001",
                "step": "hold_check",
                "detail": "booked task not on hold",
            },
        )
    ]


@pytest.mark.parametrize("stop", ["form#2", "fill#2", "new_task#2", "on_hold#2"])
def test_a_stop_after_the_compaction_leaves_the_note_with_agent_2(
    stop, env, capsys, tmp_path
):
    note = base_cut_note(fail_at=stop)
    fake = fake_mysys(env, tmp_path, {"462001": note})

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    assert note.assignee == AGENT  # never returned
    assert not [call for call in fake.calls if call.startswith("return")]
    ((kind, alert),) = alerts_of(lines)
    assert kind == "PARTIAL_WRITE"
    step = {"form#2": "C1", "fill#2": "C1", "new_task#2": "C2", "on_hold#2": "C3"}
    assert alert["step"] == step[stop]
    assert notes_of(lines) == []


# Joey, 17 Dec 2026 (the added rule): a task form that differs before anything
# is submitted skips only its Note; the run goes on.

BASE_CUT_ITEM = ("BASE CUT INSPECTION",)
FORM_SKIP = "FORM_NOT_AS_EXPECTED"


@pytest.mark.parametrize("original", [UNASSIGNED, STAFF, POOL])
@pytest.mark.parametrize("items", [BASE_CUT_ITEM, BOTH_ITEMS])
@pytest.mark.parametrize("stop", ["form", "fill"])
def test_a_form_that_differs_before_submit_skips_only_its_note(
    stop, items, original, env, capsys, tmp_path
):
    note = base_cut_note(items, fail_at=stop, assignee=original)
    other = base_cut_note(po="654321/020/01", assignee=original)
    fake = fake_mysys(env, tmp_path, {"462002": note, "462001": other})

    code, lines = run_summit(env, capsys, AT_0759_PERTH)

    assert code == 0
    assert note.assignee == original  # returned, as any stop before Submit
    assert [(n["note_id"], n["outcome"], n["reason"]) for n in notes_of(lines)] == [
        ("462002", "skipped", FORM_SKIP),
        ("462001", "booked", None),
    ]
    ((kind, alert),) = alerts_of(lines)
    assert (kind, alert["note_id"], alert["step"]) == (
        "UNEXPECTED_SCREEN",
        "462002",
        "W1",
    )
    assert alert["detail"].startswith("task form not as expected, Note skipped (")
    assert submits(fake) == ["submit 462001", "submit 462001"]
    summary = summary_of(lines)
    counts = [summary[key] for key in ("booked", "skipped", "partial")]
    assert counts == [1, 1, 0]


def test_a_creator_not_in_the_select_skips_only_a_base_cut_note(env, capsys, tmp_path):
    note = base_cut_note(BASE_CUT_ITEM)
    fake_mysys(env, tmp_path, {"462001": note}, creator_options=("NH Sub Floor",))

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    ((_, alert),) = alerts_of(lines)
    assert "reason=CREATOR_UNKNOWN" in alert["detail"]
    assert note.assignee == UNASSIGNED


def test_a_skipped_base_cut_note_that_cannot_go_back_stops_the_run(
    env, capsys, tmp_path
):
    note = base_cut_note(BASE_CUT_ITEM, fail_at="fill")
    fake = fake_mysys(
        env,
        tmp_path,
        {"462002": note, "462001": base_cut_note(po="654321/020/01")},
        fail_return=True,
    )

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    assert note.assignee == AGENT
    ((kind, alert),) = alerts_of(lines)
    assert kind == "UNEXPECTED_SCREEN"
    assert "Note not returned" in alert["detail"]
    assert notes_of(lines) == []
    assert submits(fake) == []


def test_a_guard_refusal_on_a_base_cut_form_still_stops_the_run(env, capsys, tmp_path):
    note = base_cut_note(BASE_CUT_ITEM, fail_at="fill", fail_with=GuardRefusal)
    fake_mysys(env, tmp_path, {"462001": note})

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    assert [kind for kind, _ in alerts_of(lines)] == ["GUARD_REFUSAL"]
    assert note.assignee == UNASSIGNED


def test_a_compaction_only_form_that_differs_still_stops_the_run(env, capsys, tmp_path):
    note = summit_note(fail_at="fill")
    fake_mysys(env, tmp_path, {"462001": note})

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 1
    assert note.assignee == UNASSIGNED
    assert notes_of(lines) == []


def test_a_base_cut_only_booking_s_last_clicks_are_traced_under_its_own_note(
    env, capsys, tmp_path
):
    # The trace check of SPEC 5.2: mark_solved under the Note it solved.
    fake_mysys(
        env,
        tmp_path,
        {
            "462001": base_cut_note(BASE_CUT_ITEM),
            "462002": base_cut_note(BASE_CUT_ITEM, po="654321/020/01"),
        },
    )

    run_summit(env, capsys, AT_1000_PERTH)

    solved = [e for e in trace_events(tmp_path) if "mark_solved" in e.values()]
    assert [(e["note_id"], e["step"]) for e in solved] == [
        ("462002", "W5"),  # newest first
        ("462001", "W5"),
    ]


def test_the_same_both_item_po_sent_again_is_a_duplicate(env, capsys, tmp_path):
    fake = fake_mysys(env, tmp_path, {"462001": base_cut_note()})
    run_summit(env, capsys, AT_1000_PERTH)
    env.setattr(run.driver, "recheck_hold", lambda *_: "on_hold")
    fake.notes["462002"] = base_cut_note()
    fake.rows = (summit_row("462002", title=summit_titled(PO)),)

    code, lines = run_summit(env, capsys, AT_1000_PERTH)

    assert code == 0
    assert notes_of(lines)[0]["reason"] == "DUPLICATE_TASK"
    assert len(submits(fake)) == 2
