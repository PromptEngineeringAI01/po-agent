# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""Agent 3's Variation writes on fake pages (task 10.10; SPEC.md -> Agent 3:
The take and the writes, V1-V5; docs/screen-map.md rows 35-39, 02-04).

Headless Chromium on local HTML (page.set_content), offline: a Summit
project window whose Tasks table holds a finished Residential Analysis
task with its Variation button (row 35), the New Variation form laid out
as live (row 36: Creator preselected the task's Task Creator, PO Number,
PO Documents, No Charge, Client Documents as Fine Uploader's opacity-0
input, Note), the Variation sub-row its Submit adds, the Variation's detail
(row 37) with its Active Stage owner (row 38) and the Assign Stage Owner
dialog (row 39). Note B's window is tests/test_summit_take_return.py's
fake (rows 02-04). Tests never act on the page themselves
(guard_check.py): what a click did shows through inline JS. Every value is
fake but the staff names SPEC lets us commit (Benson Hui, Punit Kerai).

- V1: the task's own Variation opens New Variation; its Creator is read as
  the page preselects it (the booker compares it with the task's Task
  Creator: tests/test_summit_variation_run.py); PO Number, the PDF and
  then each of Note B's files to Client Documents from memory (decisions,
  18 Dec 2026), and Note are filled; every field is read back before
  Submit: Creator, Task Name empty, Task Client "Same as Project", PO
  Number, PO Contact "Choose...", no file in PO Documents, no box ticked
  (No Charge), each uploaded file once in Client Documents and nothing
  else there, Note. Any mismatch is WriteNotStarted with its field;
  nothing is submitted.
- V2: Submit once; the form closes; exactly one new Variation sub-row under
  the task, Lodged By the agent, Task Creator the task's; none or two is
  AccuracyBreach. Its detail, opened from its own details row, shows the
  PO Number, Note B's body (whitespace collapsed) and each uploaded file
  once, nothing else; a value not as booked is AccuracyBreach.
- V3 (Joey, 14 Dec 2026): on a Summit Homes Display job the owner is
  assigned: the Active Stage owner, a new stage's default, opens Assign
  Stage Owner; the one option whose text before its last " (" is exactly
  the owner is chosen and read back, the Pool left at its placeholder,
  Submit; the owner read back. No such option or two: PartialWrite,
  nothing chosen or submitted. An owner already reading the wanted one:
  nothing pressed. On any other Summit company the Active Stage owner is
  only read and returned as shown, "" when empty or not found; nothing is
  pressed, the Assign Stage Owner dialog never opens.
- V5: Note B to a user only when the user is exactly once in the user list;
  otherwise nothing is pressed. (Its Send Email page tests were dropped,
  decisions 3 Dec 2026; the shared control keeps its own tests.)
"""

import html
import json
from collections.abc import Iterator

import pytest
from fakes.browser import BOOKING_LOAD_MS, booking_waits, set_load_timeout
from playwright.sync_api import Browser, Locator, Page
from test_summit_take_return import (
    NOTE_ID,
    RUN_ID,
    note_page,
    window_of,
)

from po_agent.core import runlog
from po_agent.core.errors import (
    AccuracyBreach,
    PartialWrite,
    UnexpectedScreen,
    WriteNotStarted,
)
from po_agent.core.models import TaskWithVariations, Upload, VariationSubRow
from po_agent.mysys import booking, driver, variation
from po_agent.mysys import tasks as task_table
from po_agent.mysys.guard import STAGE_OWNER_BINDING, ActionGuard

# Local fakes: every MySys wait short, the page waits BOOKING_LOAD_MS
# (tests/fakes/browser.py).
pytestmark = pytest.mark.usefixtures("short_waits")


@pytest.fixture
def short_waits(monkeypatch) -> None:
    """conftest's `short_waits` with this file's longer page waits
    (tests/fakes/browser.py, `booking_waits`)."""
    booking_waits(monkeypatch)


AGENT = "Agent 3 (Summit Variations)"
PLN = "pln_20001"
TASK = "tsk_300002"
OLDER = "tsk_300102"  # the task's older, certified Variation
NEW = "tsk_400001"
CREATOR = "Fake Creator"  # the task's Task Creator
PO = "123456/020/03"
BODY = "Fake amended report request\n\nDisclaimer:   fake disclaimer text"
FILE = "FAKE-123456_020_03.pdf"
FILED = ("FAKE-123456_020_03.pdf", "FAKE_123456_020_03.pdf")  # the - / _ rule
PDF = b"%PDF-1.4 fake"
UPLOADS = (Upload(name=FILE, mime_type="application/pdf", data=PDF, filed_as=FILED),)
# Note B's files (decisions, 18 Dec 2026): any type; MySys files every
# character but a letter, digit, "_" or "." as "_" (live, 18 Dec 2026).
PLAN = Upload(
    name="fake PLANS (2).pdf",
    mime_type="application/pdf",
    data=b"%PDF-1.4 fake plans",
    filed_as=("fake PLANS (2).pdf", "fake_PLANS__2_.pdf"),
)
IMAGE = Upload(
    name="image001.png",
    mime_type="image/png",
    data=b"fake png",
    filed_as=("image001.png",),
)
THREE = (*UPLOADS, PLAN, IMAGE)
OWNER = "Benson Hui"
STAGE_OPTIONS = [
    "Benson Hui (Team Leader)",
    "Punit Kerai (Engineer Level 3)",
    "Agent 3 (Summit Variations) (Engineer Level 1)",
    "Fake Admin ()",
]
CLOSE = '<div><span title="Close">close</span></div>'
FILL = [
    "open_variation_form",
    "set_variation_po_number",
    "upload_variation_client_document",
    "set_variation_note",
]


def details_cells(lodged_by: str, owner: str, status: str, click: str = "") -> str:
    """A details row's 10 live cells (row 35): Owner is the sixth."""
    cells = [
        lodged_by,
        CREATOR,
        "02 Dec",
        "Prompt Engineering Pty Ltd",
        "Under Analysis",
        owner,
        "5",
        "0",
        "09 Dec",
        status,
    ]
    return "".join(
        f'<td onclick="{click}">{html.escape(c)}</td>'
        if i == 1 and click
        else f"<td>{html.escape(c)}</td>"
        for i, c in enumerate(cells)
    )


def fake_project(
    *,
    creator: str = CREATOR,
    po_number: bool = True,
    mangle: str | None = None,
    new_rows: int = 1,
    lodged_by: str = AGENT,
    row_creator: str = CREATOR,
    detail: dict[str, object] | None = None,
    stage_options: list[str] | None = None,
    owner_before: str = "Completed Layout",
    owner_after: str | None = None,
    arrow: str | None = None,
    late_detail: bool = False,
    link_extra: str = "",
) -> str:
    """The project window, New Variation (hidden until the task's Variation)
    and, after its Submit, `new_rows` Variation sub-rows 300 ms later.

    `creator`: the Creator option preselected. `po_number`: False lays the
    form out as the test site (no PO Number, PO Contact or PO Documents).
    `mangle`: the form changes one field after the agent sets it or opens
    otherwise: po_number, note, documents (a second file), po_documents
    (the file in PO Documents too), no_charge (ticked), task_name (filled),
    po_contact (someone chosen), drop_second (the second file uploaded to
    Client Documents never shows). A file shows with every character but a
    letter, digit, "_" or "." as "_", as live files it (row 36; live,
    18 Dec 2026). A sub-row's Lodged By is `lodged_by`, its
    Task Creator `row_creator`. The detail shows what was submitted unless
    `detail` names another po_number, notes, files (Client Documents) or
    certified (Certified Documents). The dialog's options
    are `stage_options`; its Submit makes the owner the chosen name, or
    `owner_after`; before it the Active Stage owner reads `owner_before`,
    by default live's "Completed Layout" (V.4, 3 Dec 2026).
    `arrow`: every sub-row's arrow is this text, as live's "↳" (screen-map
    row 35, read-only look 3 Dec 2026), not an icon. `late_detail`: the
    detail shows its PO Number, Notes and Client Documents empty first and
    fills them 300 ms later. The documents are laid out as live's
    (screen-map rows 19 and 37; issue 298's saved page, 9 Dec 2026): the
    Client, Certified and Internal Documents blocks are siblings in one
    container, each a heading bar (upload widget, heading "<type> (<n>)")
    followed by its table, whose rows hold a date, a download link with an
    href and no text, the file's `<a>` with no href (its text the file name,
    then `link_extra`) and Remove."""
    arrow_html = (
        f"<span>{html.escape(arrow)}</span>"
        if arrow is not None
        else '<i class="icon-share-alt"></i>'
    )
    data = json.dumps(
        {
            "mangle": mangle,
            "newRows": new_rows,
            "lodgedBy": lodged_by,
            "rowCreator": row_creator,
            "detail": detail or {},
            "stageOptions": STAGE_OPTIONS if stage_options is None else stage_options,
            "ownerBefore": owner_before,
            "ownerAfter": owner_after,
            "agent": AGENT,
            "binding": STAGE_OWNER_BINDING,
            "arrow": arrow_html,
            "lateDetail": late_detail,
            "linkExtra": link_extra,
        }
    )
    creators = "".join(
        f"<option{' selected' if c == creator else ''}>{html.escape(c)}</option>"
        for c in ["Same as Task Creator", CREATOR, "Fake Other Creator", ""]
    )
    po_blocks = (
        """
  <div><label>PO Number</label><input id="po_number"></div>
  <div><label>PO Contact</label><select id="po_contact"><option selected>Choose...</option><option>Fake Creator</option></select></div>
  <div><label>PO Documents</label><div id="po_docs"><div>Drop files here to upload</div><div>Upload <input type="file" onchange="addDoc(this, 'po_docs')"></div></div></div>"""
        if po_number
        else ""
    )
    return f"""
<div id="project"><div>
  <h3 id="heading">{PLN} Summit Homes Group 1 Fake Street</h3>
  <select id="task_select"><option selected>-- Select Task --</option>
    <option>({TASK}) [Residential Analysis]</option>
    <option>↳ ({OLDER} Variation) [Residential Analysis]</option></select>
  <div id="task_view" hidden></div>
  <div id="tabs"><button>Tasks</button><button>Documents</button><button>Create New Task</button></div>
  <div id="tasks"><table><tbody id="task_rows">
    <tr><td><span>({TASK})</span> <span>| Residential Analysis</span> <button onclick="openForm()">Variation</button><button>Unassign</button></td></tr>
    <tr>{details_cells("Fake Admin", OWNER, "Certification Passed")}</tr>
    <tr><td>{arrow_html} <span class="badge">Variation</span> <span>({OLDER} Variation)</span> <button>Unassign</button></td></tr>
    <tr id="older_details">{details_cells("Fake Admin", OWNER, "Certification Passed")}</tr>
    <tr><td><span>(tsk_300003)</span> <span>| Site Classification &amp; Footing Details</span> <button>Cancel</button><button>Unassign</button><button>Hold</button></td></tr>
    <tr>{details_cells("Fake Admin", "Punit Kerai", "Inspection Analysis")}</tr>
  </tbody></table></div>
</div>{CLOSE}</div>
<div id="form" hidden><div>
  <div><h3>New Variation</h3><button onclick="submitVariation()">Submit</button></div>
  <div><label>Task Name</label><input id="task_name" aria-label="Task Name" placeholder="Task Name"></div>
  <div><label>Project Client</label><span>Summit Homes Group</span></div>
  <div><label>Task Client</label><div>Same as Project <button>Select Client</button></div></div>
  <div><label>Creator</label><select id="creator">{creators}</select></div>{po_blocks}
  <div><label>No Charge</label><input type="checkbox" name="on" id="no_charge"></div>
  <div><label>No Charge Reason</label><input aria-label="Reason" placeholder="Reason"></div>
  <div><label>Client Documents</label><div class="qq-uploader" id="client_docs"><div style="display: none">Drop files here</div>
    <div class="qq-upload-button" style="position: relative; overflow: hidden">Upload<input type="file" name="file" multiple style="position: absolute; right: 0; top: 0; opacity: 0" onchange="addDoc(this, 'client_docs')"></div></div></div>
  <div><label>Note</label><textarea id="note"></textarea></div>
</div>{CLOSE}</div>
<div id="assign" hidden></div>
<script>
const FAKE = {data};
const byId = (id) => document.getElementById(id);
document.body.dataset.submitted = '0';
document.body.dataset.stageSubmits = '0';
function openForm() {{ byId('form').hidden = false; }}
let clientUploads = 0;
function addDoc(input, area) {{
  const name = input.files[0].name.replace(/[^A-Za-z0-9_.]/g, '_');  // as MySys files it (row 36)
  if (area === 'client_docs' && ++clientUploads === 2 && FAKE.mangle === 'drop_second') return;
  const rows = [[area, name]];
  if (area === 'client_docs' && FAKE.mangle === 'documents') rows.push([area, 'FAKE_999999_020_01.pdf']);
  if (area === 'client_docs' && FAKE.mangle === 'po_documents') rows.push(['po_docs', name]);
  for (const [id, file] of rows) byId(id).insertAdjacentHTML('beforeend',
    '<table><tbody><tr><td><a href="#">' + file + '</a></td><td>close</td></tr></tbody></table>');
}}
if (FAKE.mangle === 'po_number') byId('po_number').addEventListener('input', (e) => {{ e.target.value += '9'; }});
if (FAKE.mangle === 'note') byId('note').addEventListener('input', (e) => {{ e.target.value += ' X'; }});
if (FAKE.mangle === 'no_charge') byId('no_charge').checked = true;
if (FAKE.mangle === 'task_name') byId('task_name').value = 'Fake name';
if (FAKE.mangle === 'po_contact') byId('po_contact').selectedIndex = 1;
let submitted = null;
function submitVariation() {{
  document.body.dataset.submitted = String(Number(document.body.dataset.submitted) + 1);
  const files = [...byId('client_docs').querySelectorAll('a')].map((a) => a.textContent);
  submitted = {{ po_number: byId('po_number') ? byId('po_number').value : '', notes: byId('note').value, files }};
  byId('form').hidden = true;
  setTimeout(() => {{
    let after = byId('older_details');
    for (let i = 0; i < FAKE.newRows; i++) {{
      const task = 'tsk_' + (400001 + i);
      after.insertAdjacentHTML('afterend',
        '<tr><td>' + FAKE.arrow + ' <span class="badge">Variation</span> <span>(' + task + ' Variation)</span> <button>Cancel</button><button>Unassign</button><button>Hold</button></td></tr>'
        + '<tr><td>' + FAKE.lodgedBy + '</td><td onclick="openDetail(\\'' + task + '\\')">' + FAKE.rowCreator + '</td><td>02 Dec</td><td>Prompt Engineering Pty Ltd</td><td>Under Analysis</td><td>' + FAKE.ownerBefore + '</td><td>5</td><td>0</td><td>09 Dec</td><td>Under Analysis</td></tr>');
      after = after.nextElementSibling.nextElementSibling;
      const option = document.createElement('option');
      option.textContent = '↳ (' + task + ' Variation) [Residential Analysis]';
      byId('task_select').appendChild(option);
    }}
  }}, 300);
}}
function openDetail(task) {{
  document.body.dataset.opened = task;
  const d = Object.assign({{ certified: [] }}, submitted, FAKE.detail);
  if (FAKE.lateDetail) {{
    renderDetail(task, {{ po_number: '', notes: '', files: [], certified: [] }});
    setTimeout(() => renderDetail(task, d), 300);
  }} else {{
    renderDetail(task, d);
  }}
}}
function documents(type, files) {{
  return '<div class="heading-container"><div><button>Download All</button>'
    + '<div><span>Drop files here to upload</span><div>Upload<input type="file"></div><ul></ul></div></div>'
    + '<div><span><i></i></span><h3>' + type + ' (' + files.length + ')</h3></div></div>'
    + '<table><thead><tr><th>Date</th><th>Document</th><th>Remove</th></tr></thead><tbody>'
    + files.map((f) => '<tr><td><div><label title="Hold and drag to re-sort"><i>drag_indicator</i></label>'
      + '<span>09 Dec 2026 12:15</span></div></td>'
      + '<td><a download="" href="#"><i></i>&nbsp;&nbsp;</a> <a>' + f + FAKE.linkExtra + '</a></td>'
      + '<td title="Remove"><label>close</label></td></tr>').join('')
    + '</tbody></table>';
}}
function renderDetail(task, d) {{
  byId('heading').textContent = 'TSK_' + task.slice(4) + ' PLN_{PLN[4:]} Summit Homes Group 1 Fake Street';
  byId('task_select').value = '↳ (' + task + ' Variation) [Residential Analysis]';
  const owner = document.createElement('span');
  owner.className = 'btn btn-mini';
  owner.setAttribute('data-bind', FAKE.binding);
  owner.title = FAKE.ownerBefore;
  owner.innerHTML = '<b>' + FAKE.ownerBefore + '</b>';
  owner.onclick = openAssign;
  const view = byId('task_view');
  view.innerHTML =
    '<div><div><h3>Active Stage</h3></div><div id="stage_line"><span>09 Dec</span> </div><div>Under Analysis <button>Assign Logs (1)</button></div></div>'
    + '<div><div><h3>Variation ' + task + ' Variation [Residential Analysis]</h3></div><div><ul>'
    + '<li><strong>Created:</strong> <span>02/12/2026</span></li>'
    + '<li><strong>Lodged By:</strong> <span>' + FAKE.agent + '</span></li>'
    + '<li><strong>PO Contact:</strong> <a href="#">Fake Creator</a></li>'
    + '<li><strong>PO Number:</strong> <span>' + d.po_number + '</span></li></ul>'
    + '<div><hr><strong>Notes</strong><span id="notes"></span></div></div></div>'
    + '<div><div>Certify Form</div><button>Save</button>'
    + '<div><div>' + documents('Client Documents', d.files) + documents('Certified Documents', d.certified)
    + documents('Internal Documents', []) + '</div></div></div>';
  byId('stage_line').appendChild(owner);
  byId('stage_line').insertAdjacentHTML('beforeend', ' <button>Complete</button>');
  byId('notes').textContent = d.notes;
  byId('tabs').hidden = true;
  byId('tasks').hidden = true;
  view.hidden = false;
}}
function openAssign() {{
  document.body.dataset.stageOpens = String(Number(document.body.dataset.stageOpens || 0) + 1);
  const options = FAKE.stageOptions.map((o) => '<option>' + o + '</option>').join('');
  const dialog = byId('assign');
  dialog.innerHTML = '<div><div><h3>Assign Stage Owner for Stage: Under Analysis</h3></div>'
    + '<div><label>Assign Stage to</label><select id="stage_user"><option>--- Select User ---</option>' + options + '</select>'
    + ' <select id="stage_pool"><option selected>--- Select Pool ---</option><option>Fake Pool</option></select></div>'
    + '<div><label>Attach client file</label><input type="checkbox" checked aria-label="Attach client file"></div>'
    + '<div><label>Note</label><input aria-label="Note"></div>'
    + '<div><button onclick="assignStage()">Submit</button></div></div>{CLOSE}';
  dialog.hidden = false;
}}
function assignStage() {{
  document.body.dataset.stageSubmits = String(Number(document.body.dataset.stageSubmits) + 1);
  const user = byId('stage_user').value;
  document.body.dataset.stageChosen = user + '|' + byId('stage_pool').value;
  byId('assign').innerHTML = '';
  byId('assign').hidden = true;
  setTimeout(() => {{
    const name = FAKE.ownerAfter || user.slice(0, user.lastIndexOf(' ('));
    const owner = document.querySelector('[data-bind="' + FAKE.binding + '"]');
    owner.title = name;
    owner.innerHTML = '<b>' + name + '</b>';
  }}, 200);
}}
</script>"""


# `browser` is tests/conftest.py's: one headless Chromium per module.


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    # As the booking files' `serve` (decisions, 14 Dec 2026, booking page
    # tests' waits): under load a click or read took over 2 s.
    page.set_default_timeout(BOOKING_LOAD_MS)
    yield page
    page.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


def actions(guard: ActionGuard) -> list[str]:
    return [action for action, _ in guard.history]


def body_data(page: Page, name: str) -> str | None:
    return page.locator("body").get_attribute(f"data-{name}")


def project_of(page: Page, **fake: object) -> Locator:
    page.set_content(fake_project(**fake))  # type: ignore[arg-type]
    return booking.project_window(page, PLN)


def filled(
    guard: ActionGuard,
    page: Page,
    project: Locator,
    uploads: tuple[Upload, ...] = UPLOADS,
) -> Locator:
    """V1 up to Submit: the form opened and filled, every field read back."""
    form = variation.open_variation_form(guard, page, project, TASK)
    variation.fill_variation_form(guard, form, PO, BODY, uploads)
    variation.check_variation_form(
        form, creator=CREATOR, po_number=PO, body=BODY, uploads=uploads
    )
    return form


def submitted(
    guard: ActionGuard,
    page: Page,
    project: Locator,
    uploads: tuple[Upload, ...] = UPLOADS,
) -> VariationSubRow:
    """V1, then V2's Submit and the one new sub-row."""
    form = filled(guard, page, project, uploads)
    variation.submit_variation(guard, form)
    return variation.new_variation(
        form, project, TASK, {OLDER}, agent=AGENT, creator=CREATOR
    )


# --- V1: the form, filled and read back before Submit -------------------------


def test_v1_opens_the_tasks_variation_fills_three_fields_and_reads_back_every_one(
    page, guard
):
    project = project_of(page)

    form = variation.open_variation_form(guard, page, project, TASK)
    creator = variation.variation_creator(form)
    variation.fill_variation_form(guard, form, PO, BODY, UPLOADS)
    variation.check_variation_form(
        form, creator=creator, po_number=PO, body=BODY, uploads=UPLOADS
    )

    # The Creator as live preselects it: the task's Task Creator (row 36).
    assert creator == CREATOR
    assert actions(guard) == FILL
    assert page.locator("#po_number").input_value() == PO
    assert page.locator("#note").input_value() == BODY  # line breaks kept
    assert page.locator("#client_docs a").all_inner_texts() == [FILED[1]]
    assert page.locator("#po_docs a").count() == 0
    assert body_data(page, "submitted") == "0"


def test_v1_uploads_the_pdf_then_each_of_note_b_s_files_and_reads_each_back(
    page, guard
):
    # Joey, 18 Dec 2026: Note B's attachments uploaded with the PO PDF,
    # whatever their type, each its own upload through the guard.
    filled(guard, page, project_of(page), THREE)

    assert actions(guard) == [
        "open_variation_form",
        "set_variation_po_number",
        *["upload_variation_client_document"] * 3,
        "set_variation_note",
    ]
    assert page.locator("#client_docs a").all_inner_texts() == [
        FILED[1],
        "fake_PLANS__2_.pdf",
        "image001.png",
    ]
    assert body_data(page, "submitted") == "0"


@pytest.mark.parametrize(
    ("fake", "uploads"),
    [
        ({"mangle": "drop_second"}, THREE),  # Note B's plan never shows
        ({"mangle": "documents"}, THREE),  # a file nobody uploaded
        ({"mangle": "po_documents"}, THREE),  # the PDF in PO Documents too
        ({}, (*UPLOADS, PLAN, PLAN)),  # one file shown, two expected
    ],
    ids=["one-missing", "one-extra", "in-po-documents", "same-name-twice"],
)
def test_client_documents_not_each_upload_once_is_write_not_started(
    fake, uploads, page, guard, monkeypatch
):
    form = variation.open_variation_form(guard, page, project_of(page, **fake), TASK)
    files = THREE if fake else (*UPLOADS, PLAN)
    variation.fill_variation_form(guard, form, PO, BODY, files)
    # The fake shows each file at once: a file never shown fails in 2 s.
    set_load_timeout(monkeypatch, 2000)

    with pytest.raises(WriteNotStarted) as stopped:
        variation.check_variation_form(
            form, creator=CREATOR, po_number=PO, body=BODY, uploads=uploads
        )

    assert stopped.value.field == "documents"
    assert body_data(page, "submitted") == "0"


def test_the_creator_is_read_as_the_page_preselects_it(page, guard):
    # "Same as Task Creator" is no name: the booker stops CREATOR_UNKNOWN
    # (tests/test_summit_variation_run.py); here it is only read.
    form = variation.open_variation_form(
        guard, page, project_of(page, creator="Same as Task Creator"), TASK
    )

    assert variation.variation_creator(form) == "Same as Task Creator"
    assert actions(guard) == ["open_variation_form"]


@pytest.mark.parametrize(
    ("fake", "creator", "field"),
    [
        ({"mangle": "po_number"}, CREATOR, "po_number"),
        ({"mangle": "note"}, CREATOR, "note"),
        ({"mangle": "documents"}, CREATOR, "documents"),
        ({"mangle": "po_documents"}, CREATOR, "documents"),
        ({"mangle": "no_charge"}, CREATOR, "ticked"),
        ({"mangle": "task_name"}, CREATOR, "task_name"),
        ({"mangle": "po_contact"}, CREATOR, "po_contact"),
        # The Creator changed after it was read.
        ({}, "Fake Other Creator", "creator"),
    ],
)
def test_each_read_back_mismatch_is_write_not_started_and_nothing_is_submitted(
    fake, creator, field, page, guard
):
    form = variation.open_variation_form(guard, page, project_of(page, **fake), TASK)
    variation.fill_variation_form(guard, form, PO, BODY, UPLOADS)

    with pytest.raises(WriteNotStarted) as stopped:
        variation.check_variation_form(
            form, creator=creator, po_number=PO, body=BODY, uploads=UPLOADS
        )

    assert stopped.value.field == field
    assert body_data(page, "submitted") == "0"


def test_a_form_without_po_number_is_write_not_started_before_any_field_is_set(
    page, guard
):
    # The test site's form (row 36, flag 5): no PO Number to fill.
    form = variation.open_variation_form(
        guard, page, project_of(page, po_number=False), TASK
    )

    with pytest.raises(WriteNotStarted) as stopped:
        variation.fill_variation_form(guard, form, PO, BODY, UPLOADS)

    assert stopped.value.field == "po_number"
    assert actions(guard) == ["open_variation_form"]


# --- V2: Submit, the one new sub-row and its detail ---------------------------


# --- V1: the task's existing sub-rows as V2 will read its new one -------------


def task_as_read(project: Locator) -> TaskWithVariations:
    tasks = task_table.tasks_with_variations(driver.task_rows(project))
    return next(task for task in tasks if task.task_no == TASK)


def test_existing_sub_rows_read_as_v2_will_read_the_new_one(page, guard):
    project = project_of(page)

    variation.check_sub_rows(guard, project, task_as_read(project))

    assert guard.history == []


def test_existing_sub_rows_with_live_s_text_arrow_read_as_v2_will(page, guard):
    project = project_of(page, arrow="↳")
    task = task_as_read(project)
    assert [sub.task_no for sub in task.variations] == [OLDER]

    variation.check_sub_rows(guard, project, task)

    assert guard.history == []


def test_v2_submits_once_and_finds_the_one_new_variation_sub_row(page, guard):
    project = project_of(page)

    row = submitted(guard, page, project)

    assert row == VariationSubRow(task_no=NEW, lodged_by=AGENT, task_creator=CREATOR)
    assert actions(guard) == [*FILL, "submit_variation"]
    assert body_data(page, "submitted") == "1"


@pytest.mark.parametrize(
    ("fake", "field"),
    [
        ({"new_rows": 0}, "variation"),  # none: the Submit made nothing seen
        ({"new_rows": 2}, "variation"),  # two: one more than booked
        ({"lodged_by": "Fake Admin"}, "lodged_by"),
        ({"row_creator": "Fake Other Creator"}, "task_creator"),
    ],
)
def test_a_new_sub_row_not_as_booked_is_an_accuracy_breach(fake, field, page, guard):
    project = project_of(page, **fake)

    with pytest.raises(AccuracyBreach) as stopped:
        submitted(guard, page, project)

    assert stopped.value.field == field


def test_v2_opens_the_variations_detail_and_reads_it_back(page, guard):
    project = project_of(page)
    row = submitted(guard, page, project)

    window = variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)
    variation.check_variation_detail(window, row.task_no, PO, BODY, UPLOADS)

    assert body_data(page, "opened") == NEW  # its own details row
    assert actions(guard)[-1] == "open_variation_detail"


@pytest.mark.parametrize(
    ("detail", "field"),
    [
        ({"po_number": "123456/020/09"}, "po_number"),
        ({"notes": "Another request"}, "notes"),
        ({"files": []}, "documents"),
        ({"files": ["FAKE_999999_020_01.pdf"]}, "documents"),
        ({"files": [FILED[1], FILED[1]]}, "documents"),
        ({"files": [], "certified": [FILED[1]]}, "documents"),  # not Client Documents
    ],
)
def test_a_detail_value_not_as_booked_is_an_accuracy_breach(detail, field, page, guard):
    project = project_of(page, detail=detail)
    row = submitted(guard, page, project)
    window = variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)

    with pytest.raises(AccuracyBreach) as stopped:
        variation.check_variation_detail(window, row.task_no, PO, BODY, UPLOADS)

    assert stopped.value.field == field


def test_v2_reads_each_uploaded_file_once_in_the_variation_s_detail(page, guard):
    # Client Documents (3): the PDF and Note B's two files (decisions,
    # 18 Dec 2026), each once, read as live shows them (issue 298).
    project = project_of(page, link_extra=" (52 KB)")
    row = submitted(guard, page, project, THREE)
    window = variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)

    variation.check_variation_detail(window, row.task_no, PO, BODY, THREE)

    assert actions(guard)[-1] == "open_variation_detail"


@pytest.mark.parametrize(
    "files",
    [
        [FILED[1], "fake_PLANS__2_.pdf"],  # one missing
        [FILED[1], "fake_PLANS__2_.pdf", "image001.png", "FAKE_999999_020_01.pdf"],
        [FILED[1], "fake_PLANS__2_.pdf", "fake_PLANS__2_.pdf"],  # one twice
    ],
    ids=["one-missing", "one-extra", "one-twice"],
)
def test_a_detail_without_each_uploaded_file_once_is_an_accuracy_breach(
    files, page, guard, monkeypatch
):
    project = project_of(page, detail={"files": files})
    row = submitted(guard, page, project, THREE)
    window = variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)
    # The fake's detail shows at once: never as booked fails in 2 s.
    set_load_timeout(monkeypatch, 2000)

    with pytest.raises(AccuracyBreach) as stopped:
        variation.check_variation_detail(window, row.task_no, PO, BODY, THREE)

    assert stopped.value.field == "documents"


def test_v2_reads_live_s_client_documents_block_as_w2_s_fallback_does(page, guard):
    # Issues 296 and 298 (V.4, 9 Dec 2026): right Variations stopped as
    # ACCURACY_BREACH field=documents. Live's file is an <a> with no href
    # (no link role) after a download link with an href and no text, in a
    # table that follows its heading's bar; the file's text starts with
    # one of the filed names, here filed with "_" for "-" and more after.
    project = project_of(page, link_extra=" (52 KB)")
    row = submitted(guard, page, project)
    window = variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)

    variation.check_variation_detail(window, row.task_no, PO, BODY, UPLOADS)

    assert actions(guard)[-1] == "open_variation_detail"


def test_a_detail_that_fills_in_after_it_shows_is_read_once_settled(page, guard):
    # Issue 256's pattern (Summit W2): a one-shot read of a window that
    # shows before its values. PO Number, Notes and the PDF are read until
    # two reads in a row agree, within LOAD_TIMEOUT_MS.
    project = project_of(page, late_detail=True)
    row = submitted(guard, page, project)
    window = variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)

    variation.check_variation_detail(window, row.task_no, PO, BODY, UPLOADS)

    assert actions(guard)[-1] == "open_variation_detail"


# --- V3: the stage owner (Joey, 14 Dec 2026) ------------------------------------


def detail_of(page: Page, guard: ActionGuard, **fake: object) -> Locator:
    project = project_of(page, **fake)
    row = submitted(guard, page, project)
    return variation.open_variation_detail(guard, page, project, row.task_no, CREATOR)


def test_v2_opens_a_new_sub_row_drawn_with_live_s_text_arrow(page, guard):
    # Row 35: live's sub-row header text starts "↳ " (look of 3 Dec 2026).
    detail_of(page, guard, arrow="↳")

    assert body_data(page, "opened") == NEW
    assert actions(guard)[-1] == "open_variation_detail"


# Assigned: a Summit Homes Display job (restored from before 14 Dec 2026's
# read-only V3).


def test_v3_assigns_the_stage_to_the_owners_one_option_and_reads_it_back(page, guard):
    window = detail_of(page, guard)

    variation.set_stage_owner(guard, page, window, OWNER)

    assert (
        body_data(page, "stage-chosen")
        == "Benson Hui (Team Leader)|--- Select Pool ---"
    )
    assert body_data(page, "stage-submits") == "1"
    assert actions(guard)[-3:] == [
        "open_stage_owner",
        "select_stage_owner",
        "submit_stage_owner",
    ]


@pytest.mark.parametrize(
    ("options", "owner", "chosen"),
    [
        # The name before the last " (": a name holding brackets itself.
        (STAGE_OPTIONS, "Agent 3 (Summit Variations)", STAGE_OPTIONS[2]),
        # An empty role.
        (STAGE_OPTIONS, "Fake Admin", STAGE_OPTIONS[3]),
    ],
)
def test_the_owners_option_is_the_one_whose_name_before_the_last_bracket_is_exact(
    options, owner, chosen
):
    assert variation.owner_option(options, owner) == chosen


@pytest.mark.parametrize(
    "options",
    [
        ["Punit Kerai (Engineer Level 3)"],  # not an option
        ["Benson Hui (Team Leader)", "Benson Hui (Engineer Level 1)"],  # twice
        ["benson hui (Team Leader)"],  # case differs: never a near match
        ["Benson Huiz (Team Leader)", "Benson Hui"],  # a longer name; no role
    ],
)
def test_an_owner_not_once_among_the_options_is_a_partial_write_and_nothing_is_chosen(
    options, page, guard
):
    window = detail_of(page, guard, stage_options=options)

    with pytest.raises(PartialWrite):
        variation.set_stage_owner(guard, page, window, OWNER)

    assert "select_stage_owner" not in actions(guard)
    assert body_data(page, "stage-submits") == "0"


def test_v3_sets_the_owner_of_a_stage_reading_unassigned(page, guard):
    # Rows 19, 38: a new stage's owner reads "Unassigned"; the guard spares
    # that word for `open_stage_owner` only (decisions, 3 Dec 2026).
    window = detail_of(page, guard, owner_before="Unassigned")

    variation.set_stage_owner(guard, page, window, OWNER)

    assert (
        body_data(page, "stage-chosen")
        == "Benson Hui (Team Leader)|--- Select Pool ---"
    )
    assert body_data(page, "stage-submits") == "1"
    assert actions(guard)[-3:] == [
        "open_stage_owner",
        "select_stage_owner",
        "submit_stage_owner",
    ]


def test_v3_sets_the_owner_of_a_stage_reading_live_s_completed_layout(page, guard):
    # V.4 (3 Dec 2026): live's new Variation read "Completed Layout".
    window = detail_of(page, guard, owner_before="Completed Layout")

    variation.set_stage_owner(guard, page, window, OWNER)

    assert body_data(page, "stage-submits") == "1"
    assert actions(guard)[-3:] == [
        "open_stage_owner",
        "select_stage_owner",
        "submit_stage_owner",
    ]


def test_v3_presses_nothing_when_the_owner_already_reads_as_wanted(page, guard):
    # Joey, 14 Dec 2026: an Active Stage owner already exactly the owner is
    # left as it is: no dialog, no Submit.
    window = detail_of(page, guard, owner_before=OWNER)
    done = actions(guard)

    variation.set_stage_owner(guard, page, window, OWNER)

    assert actions(guard) == done
    assert body_data(page, "stage-opens") is None
    assert body_data(page, "stage-submits") == "0"


@pytest.mark.parametrize(
    "owner_before",
    ["Fake Admin", "Completed Layouts", "completed layout", "Unassigned user"],
    ids=["someone", "longer", "lowercase", "unassigned-longer"],
)
def test_v3_never_opens_a_stage_owned_by_anyone_but_a_new_stage_default(
    owner_before, page, guard
):
    # Safe side, Joey to confirm (decisions, 3 Dec 2026, Agent 3 V.4): only
    # the owners a new stage was seen with are replaced.
    window = detail_of(page, guard, owner_before=owner_before)

    with pytest.raises(PartialWrite) as stopped:
        variation.set_stage_owner(guard, page, window, OWNER)

    assert stopped.value.reason == "OWNER_NOT_DEFAULT"
    assert "open_stage_owner" not in actions(guard)
    assert body_data(page, "stage-opens") is None


def test_an_owner_not_read_back_after_submit_is_an_accuracy_breach(page, guard):
    window = detail_of(page, guard, owner_after="Fake Admin")

    with pytest.raises(AccuracyBreach) as stopped:
        variation.set_stage_owner(guard, page, window, OWNER)

    assert stopped.value.field == "stage_owner"


# Read and checked, never set: any other Summit company.


def test_v3_reads_the_expected_owner_and_presses_nothing(page, guard):
    # The MySys admin sets the owner; V3 only reads it (row 38).
    window = detail_of(page, guard, owner_before="Punit Kerai")
    done = actions(guard)

    assert variation.read_stage_owner(page, window, "Punit Kerai") == "Punit Kerai"

    assert actions(guard) == done
    assert body_data(page, "stage-opens") is None


@pytest.mark.parametrize("shown", ["Completed Layout", "Fake Admin"])
def test_v3_returns_another_owner_as_shown_and_presses_nothing(shown, page, guard):
    window = detail_of(page, guard, owner_before=shown)
    done = actions(guard)

    assert variation.read_stage_owner(page, window, "Punit Kerai") == shown

    assert actions(guard) == done
    assert body_data(page, "stage-opens") is None


def test_v3_reads_an_empty_owner_or_none_found_as_empty(page, guard):
    window = detail_of(page, guard, owner_before="")
    done = actions(guard)

    assert variation.read_stage_owner(page, window, "Punit Kerai") == ""
    # No Active Stage owner in the scope at all (the hidden form).
    assert variation.read_stage_owner(page, page.locator("#form"), "Punit Kerai") == ""

    assert actions(guard) == done
    assert body_data(page, "stage-opens") is None


# --- V5: Note B to its user -----------------------------------------------------

HOLDER = "Agent 2 (Summit Homes)"  # the fake Note window's holder


@pytest.fixture
def log(guard, tmp_path) -> runlog.RunLog:
    return runlog.RunLog(RUN_ID, guard, directory=tmp_path)


@pytest.mark.parametrize(
    "users",
    [
        (HOLDER, "Fake Admin"),  # not in the list
        (HOLDER, OWNER, OWNER),  # twice
        (HOLDER, "benson hui"),  # case differs
    ],
)
def test_v5_a_user_not_once_in_the_list_is_never_pressed_for(users, page, guard, log):
    window = window_of(page, note_page(users=users))

    with pytest.raises(UnexpectedScreen):
        driver.assign_to_user(guard, window, HOLDER, OWNER, log, NOTE_ID, "V5")

    assert guard.history == []
    assert body_data(page, "assigns") == "0"


# V5's happy path on the screen (Feature Map gap 1, Joey 11 Dec 2026): SPEC.md
# -> Agent 3, V5: Send Email unticked, user list Benson Hui (exactly once),
# pool list --Select Pool--, one Assign; "Assignee:" Benson Hui and the new
# "User Assigned" log line read back.


def trace_events(tmp_path) -> list[dict]:
    path = tmp_path / f"{RUN_ID}.jsonl"
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def test_v5_assigns_note_b_to_its_user_once_and_reads_it_back(
    page, guard, log, tmp_path
):
    window = window_of(page, note_page(users=(HOLDER, "Fake Admin", OWNER)))

    driver.assign_to_user(guard, window, HOLDER, OWNER, log, NOTE_ID, "V5")

    assert body_data(page, "assigned") == "Benson Hui|--Select Pool--"
    assert body_data(page, "assigns") == "1"
    assert body_data(page, "emailed") is None
    assert driver.read_assignee(window) == "Benson Hui"
    assert actions(guard) == [
        "untick_send_email_notification",
        "select_note_user",
        "assign_note",
    ]
    events = trace_events(tmp_path)
    assert {"assignee", "log_line"} <= {e.get("field") for e in events}
    assert {(e["note_id"], e["step"]) for e in events} == {(NOTE_ID, "V5")}


# V5's Link after the assign on the screen (Feature Map gap 2, Joey 11 Dec
# 2026): SPEC.md -> Agent 3, V5: Note B found again in a fresh window,
# "Assignee:" Benson Hui, Send Email unticked, Link to Project to the pln
# with V4's read-backs (the project button reads the pln, Status still
# Pending). Link to Project on a Note held by another user is not mapped
# (screen-map row 20 is the agent's Note): this fake lays it out as row 20,
# the Status reading "Pending by Benson Hui" as live's "Pending by <user>".


def held_note_link_page(holder: str) -> str:
    """Note B's fresh window held by `holder`: Link to Project opens Choose
    Project; searching the pln lists it; picking it shows the pln button."""
    return f"""
<div><input aria-label="Search/filter"><button>New Note</button></div>
<div><div>
  <h3>Note {NOTE_ID} - created on 25 Nov 2026</h3>
  <div>
    <div><strong>Assignee:</strong> <span id="assignee">{holder}</span> <button>Unlink</button></div>
    <div role="group" aria-label="Status buttons"><button disabled>Pending</button></div>
    <span><input type="checkbox" id="email" checked aria-label="Send Email Notification"></span>
    <span id="link"><button onclick="openPicker()">Link to Project</button></span>
    <ul><li><strong>Status:</strong> Pending by {holder}</li></ul>
  </div>
</div>{CLOSE}</div>
<div id="picker"></div>
<script>
document.body.dataset.picks = '0';
function openPicker() {{
  if (document.getElementById('email').checked) document.body.dataset.emailed = 'yes';
  setTimeout(() => {{
    document.getElementById('picker').innerHTML = `<div><div>
      <h3>Choose Project</h3>
      <input aria-label="Search/filter"
        onkeydown="if (event.key === 'Enter') search(this.value)">
      <input aria-label="After..."><input aria-label="Before...">
      <table><tbody id="results"></tbody></table>
    </div>{CLOSE}</div>`;
  }}, 200);
}}
function search(text) {{
  if (text !== '{PLN}') return;
  document.getElementById('results').innerHTML =
    '<tr><td><a href="#" onclick="pick()">{PLN}</a></td><td>Fake Builder Homes</td></tr>';
}}
function pick() {{
  document.body.dataset.picks = String(Number(document.body.dataset.picks) + 1);
  document.getElementById('picker').innerHTML = '';
  document.getElementById('link').innerHTML =
    '<button>{PLN}</button><button>Change Project</button><button>Unlink</button>';
}}
</script>"""


def test_v5_links_note_b_to_the_pln_after_its_assign_in_a_fresh_window(
    page, guard, log, tmp_path
):
    window = window_of(page, note_page(users=(HOLDER, OWNER)))
    driver.assign_to_user(guard, window, HOLDER, OWNER, log, NOTE_ID, "V5")
    # Found again: a fresh window, "Assignee:" the user it went to.
    window = window_of(page, held_note_link_page(OWNER))
    assert driver.read_assignee(window) == "Benson Hui"

    booking.link_project(guard, page, window, PLN, log=log, note_id=NOTE_ID, step="V5")

    assert actions(guard) == [
        # the assign
        "untick_send_email_notification",
        "select_note_user",
        "assign_note",
        # then the link, on the fresh window
        "untick_send_email_notification",
        "link_to_project",
        "link_search_project",
        "submit_link_search",
        "link_select_project",
    ]
    assert window.get_by_role("button", name="pln_20001", exact=True).count() == 1
    assert body_data(page, "picks") == "1"
    assert body_data(page, "emailed") is None
    assert driver.read_assignee(window) == "Benson Hui"  # left with him
    assert driver.read_status(window) == "Pending by Benson Hui"  # not Solved
    events = trace_events(tmp_path)
    assert {(e["note_id"], e["step"]) for e in events} == {(NOTE_ID, "V5")}
