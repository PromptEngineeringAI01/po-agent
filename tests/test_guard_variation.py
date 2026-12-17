"""Tests for Agent 3's guard actions (task 10.1; SPEC.md -> Agent 3 -> Guard
additions; docs/screen-map.md rows 35-39 and "Proposed guard targets").

Headless Chromium on local HTML (page.set_content), offline, as
tests/test_guard.py: a click is seen through an inline onclick that sets
data-clicked, an upload through an onchange that sets data-files; tests never
act on the page themselves (guard_check.py). Every value is fake: task and
project numbers, the PO, the people other than the staff names SPEC lets us
commit (Benson Hui, Punit Kerai). The date control's binding is made up (it
was not read on live).
"""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Locator, Page

from po_agent.core.errors import GuardRefusal
from po_agent.mysys.guard import (
    ALLOWLIST,
    STAGE_OWNER_BINDING,
    ActionGuard,
    Allowed,
    Refusal,
)

FAKE_PDF = {
    "name": "FAKE-123456_020_03.pdf",
    "mimeType": "application/pdf",
    "buffer": b"%PDF-1.4 fake",
}
FAKE_PO = "123456/020/03"
ON_CLICK = "onclick=\"this.dataset.clicked='yes'\""


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(2000)
    yield page
    page.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


def button(name: str, attrs: str = "") -> str:
    return f"<button {attrs} {ON_CLICK}>{name}</button>"


def window(heading: str, body: str) -> str:
    return f"<section><h3>{heading}</h3>{body}</section>"


def win(page: Page, heading: str) -> Locator:
    return page.locator("section").filter(has=page.locator("h3", has_text=heading))


def clicked(locator: Locator) -> bool:
    return locator.get_attribute("data-clicked") == "yes"


def refusal(guard: ActionGuard, *args) -> Refusal:
    with pytest.raises(GuardRefusal) as caught:
        guard.act(*args)
    return caught.value.reason


def test_the_new_actions_and_their_kinds():
    # SPEC -> Agent 3 -> Guard additions; screen-map "Proposed guard targets".
    assert {name: ALLOWLIST.get(name) for name in AGENT3_ACTIONS} == AGENT3_ACTIONS


AGENT3_ACTIONS = {
    "open_variation_form": "click",
    "set_variation_po_number": "fill",
    "upload_variation_client_document": "upload",
    "set_variation_note": "fill",
    "submit_variation": "click",
    "open_variation_detail": "click",
    "open_stage_owner": "click",
    "select_stage_owner": "select",
    "submit_stage_owner": "click",
}


# --- The task header's Variation button (row 35) ----------------------------
# Live: a finished top-level task's header shows Variation and Unassign; an
# open one Cancel, Unassign and Hold; a Variation sub-row "(tsk_<n> Variation)"
# never shows Variation. The made-up sub-row and the named test-site header
# below carry a Variation button only to prove the guard refuses them.


def header(cell: str) -> str:
    return f"<tr><td>{cell}</td></tr>"


def details(owner: str, status: str) -> str:
    cells = ["Fake Admin", "Fake Creator", "01 Dec", "Fake Office", owner, status]
    return "<tr>" + "".join(f"<td {ON_CLICK}>{c}</td>" for c in cells) + "</tr>"


TASKS_PAGE = window(
    "pln_10001 Fake Homes 1 Example Street",
    "<table><tbody>"
    + header(
        "<span>(tsk_200001)</span> <span>| Residential Analysis</span> "
        + button("Variation")
        + button("Unassign")
    )
    + details("Benson Hui", "Certification Passed")
    + header(
        "<span>(tsk_200002)</span> <span>| Site Classification &amp; Footing"
        " Details</span> " + button("Cancel") + button("Unassign") + button("Hold")
    )
    + details("Punit Kerai", "Inspection Analysis")
    + header(
        '<span class="badge">Variation</span> <span>(tsk_200101 Variation)</span> '
        + button("Variation")
        + button("Unassign")
    )
    + details("Benson Hui", "Under Analysis")
    + header(
        "<span>(tsk_200003) Residential Analysis</span> "
        "<span>| Residential Analysis</span> " + button("Variation")
    )
    + "</tbody></table>"
    + "<div>"
    + button("Variation")
    + "</div>",
)


def tasks_scope(page: Page) -> Locator:
    return win(page, "pln_10001")


def header_button(scope: Locator, header_text: str, name: str) -> Locator:
    cell = scope.locator("td").filter(has_text=header_text)
    return cell.get_by_role("button", name=name, exact=True)


def test_open_variation_form_clicks_a_finished_task_s_variation(page, guard):
    page.set_content(TASKS_PAGE)
    scope = tasks_scope(page)
    target = header_button(scope, "(tsk_200001) | Residential Analysis", "Variation")

    guard.act("open_variation_form", scope, target)

    assert clicked(target)
    assert guard.history == [("open_variation_form", "done")]


@pytest.mark.parametrize(
    ("header_text", "name"),
    [
        ("(tsk_200001) | Residential Analysis", "Unassign"),
        ("(tsk_200002) | Site Classification", "Cancel"),
        ("(tsk_200002) | Site Classification", "Unassign"),
        ("(tsk_200002) | Site Classification", "Hold"),
    ],
    ids=["unassign-finished", "cancel", "unassign-open", "hold"],
)
def test_open_variation_form_on_the_header_s_other_buttons_is_refused(
    page, guard, header_text, name
):
    page.set_content(TASKS_PAGE)
    scope = tasks_scope(page)
    target = header_button(scope, header_text, name)

    assert refusal(guard, "open_variation_form", scope, target) in (
        Refusal.WRONG_ELEMENT,
        Refusal.DENYLISTED,
    )
    assert page.locator("[data-clicked]").count() == 0


@pytest.mark.parametrize(
    "locate",
    [
        # A Variation sub-row: never a top-level header.
        lambda s: header_button(s, "(tsk_200101 Variation)", "Variation"),
        # A named header (the test site's form): not "(tsk_<n>) | <name>".
        lambda s: header_button(s, "(tsk_200003) Residential", "Variation"),
        # A Variation button in no table cell at all.
        lambda s: s.locator("div").get_by_role("button", name="Variation"),
        # The sub-row's Variation badge: not a button.
        lambda s: s.locator("span.badge"),
        # The header cell itself.
        lambda s: s.locator("td").filter(has_text="(tsk_200001) | Residential"),
    ],
    ids=["sub-row", "named-header", "outside-a-cell", "badge", "header-cell"],
)
def test_open_variation_form_anywhere_but_a_top_level_header_is_refused(
    page, guard, locate
):
    page.set_content(TASKS_PAGE)
    scope = tasks_scope(page)
    target = locate(scope)

    assert refusal(guard, "open_variation_form", scope, target) == (
        Refusal.WRONG_ELEMENT
    )
    assert page.locator("[data-clicked]").count() == 0


def test_open_variation_form_on_a_button_named_but_not_reading_variation(page, guard):
    page.set_content(
        window(
            "pln_10001 Fake Homes 1 Example Street",
            "<table><tbody>"
            + header(
                "<span>(tsk_200001)</span> <span>| Residential Analysis</span> "
                + button("New Variation", 'aria-label="Variation"')
            )
            + "</tbody></table>",
        )
    )
    scope = tasks_scope(page)
    target = scope.get_by_role("button", name="Variation", exact=True)

    assert refusal(guard, "open_variation_form", scope, target) == (
        Refusal.WRONG_ELEMENT
    )
    assert not clicked(target)


def test_open_variation_form_takes_no_value(page, guard):
    page.set_content(TASKS_PAGE)
    scope = tasks_scope(page)
    target = header_button(scope, "(tsk_200001) | Residential Analysis", "Variation")

    refused = refusal(guard, "open_variation_form", scope, target, "Variation")

    assert refused == Refusal.VALUE_MISMATCH
    assert not clicked(target)


# --- A new Variation's details row (row 37), as open_new_task_detail ---------


def test_open_variation_detail_clicks_a_details_row_cell(page, guard):
    page.set_content(TASKS_PAGE)
    scope = tasks_scope(page)
    rows = scope.locator("tr")
    target = rows.nth(5).get_by_role("cell", name="Fake Creator", exact=True)

    guard.act("open_variation_detail", scope, target)

    assert clicked(target)


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: header_button(s, "(tsk_200101 Variation)", "Unassign"),
        lambda s: s.locator("tr").nth(5),
    ],
    ids=["a-button", "the-row"],
)
def test_open_variation_detail_on_anything_but_a_cell_is_refused(page, guard, locate):
    page.set_content(TASKS_PAGE)
    scope = tasks_scope(page)
    target = locate(scope)

    assert refusal(guard, "open_variation_detail", scope, target) in (
        Refusal.WRONG_ELEMENT,
        Refusal.DENYLISTED,
    )
    assert page.locator("[data-clicked]").count() == 0


# --- The New Variation form (row 36) ----------------------------------------
# Every field a label block, as Create New Task (row 09). Client Documents and
# PO Documents are live's Fine Uploader shape (flag 6): the drop area
# display: none, the file input opacity 0 inside the visible Upload button.


def block(label: str, control: str) -> str:
    return (
        f'<div class="control-group"><label>{label}</label>'
        f'<div class="controls">{control}</div></div>'
    )


def uploader(kind: str) -> str:
    return (
        '<div class="doc_set_uploader fine-uploader"><div class="qq-uploader">'
        '<div class="qq-upload-drop-area" style="display: none">'
        "<span>Drop files here to upload</span></div>"
        '<div class="qq-upload-button btn btn-primary" '
        'style="position: relative; overflow: hidden">Upload'
        f'<input multiple type="file" name="file" data-kind="{kind}" '
        'onchange="this.dataset.files=this.files[0].name" '
        'style="position: absolute; right: 0; top: 0; font-size: 118px; '
        'opacity: 0; cursor: pointer"></div></div></div>'
    )


FORM_BODY = (
    button("Submit")
    + block("Task Name", '<input type="text" placeholder="Task Name">')
    + block("Project Client", "<span>Fake Homes</span>")
    + block("Task Client", "Same as Project " + button("Select Client"))
    + block(
        "Creator",
        "<select><option>Same as Task Creator</option>"
        "<option selected>Fake Creator</option></select>",
    )
    + block("PO Number", '<input type="text" data-kind="po">')
    + block("PO Contact", "<select><option>Choose...</option></select>")
    + block("PO Documents", uploader("po-documents"))
    + block("No Charge", '<input type="checkbox" name="on">')
    + block("No Charge Reason", '<input type="text" placeholder="Reason">')
    + block("Client Documents", uploader("client-documents"))
    + block("Note", '<textarea data-kind="note"></textarea>')
)
NEW_VARIATION = window("New Variation", FORM_BODY)


def form_scope(page: Page) -> Locator:
    return win(page, "New Variation")


def field(scope: Locator, kind: str) -> Locator:
    return scope.locator(f'[data-kind="{kind}"]')


def test_the_new_variation_form_is_filled_uploaded_and_submitted(page, guard):
    page.set_content(NEW_VARIATION)
    scope = form_scope(page)
    po, note = field(scope, "po"), field(scope, "note")
    upload = field(scope, "client-documents")
    submit = scope.get_by_role("button", name="Submit", exact=True)

    guard.act("set_variation_po_number", scope, po, FAKE_PO)
    guard.act("upload_variation_client_document", scope, upload, FAKE_PDF)
    guard.act("set_variation_note", scope, note, "Fake amended report request.")
    guard.act("submit_variation", scope, submit)

    assert po.input_value() == FAKE_PO
    assert upload.get_attribute("data-files") == "FAKE-123456_020_03.pdf"
    assert note.input_value() == "Fake amended report request."
    assert clicked(submit)
    assert field(scope, "po-documents").get_attribute("data-files") is None


def test_the_opacity_0_fine_uploader_input_is_exactly_one_visible_target(page, guard):
    # Flag 6: Playwright counts an opacity-0 element with a box as visible, so
    # the one-visible-target rule finds it with no hidden-target exception.
    page.set_content(NEW_VARIATION)
    scope = form_scope(page)
    upload = field(scope, "client-documents")

    verdict = guard.vet("upload_variation_client_document", scope, upload, FAKE_PDF)

    assert upload.visible.count() == 1
    assert isinstance(verdict, Allowed)
    assert upload.get_attribute("data-files") is None  # vet() only reads


@pytest.mark.parametrize(
    ("action", "kind", "value"),
    [
        # Never PO Documents, the other uploader.
        ("upload_variation_client_document", "po-documents", FAKE_PDF),
        # PO Number only in its own block.
        ("set_variation_po_number", "note", FAKE_PO),
        # The Note only in its own block.
        ("set_variation_note", "po", "x"),
    ],
    ids=["upload-to-po-documents", "po-into-note", "note-into-po"],
)
def test_a_form_field_action_on_another_field_is_refused(
    page, guard, action, kind, value
):
    page.set_content(NEW_VARIATION)
    scope = form_scope(page)
    target = field(scope, kind)

    assert refusal(guard, action, scope, target, value) == Refusal.WRONG_ELEMENT
    assert target.get_attribute("data-files") is None
    assert target.input_value() == ""


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: s.get_by_placeholder("Task Name"),
        lambda s: s.get_by_placeholder("Reason"),
    ],
    ids=["task-name", "no-charge-reason"],
)
def test_po_number_into_any_other_textbox_is_refused(page, guard, locate):
    page.set_content(NEW_VARIATION)
    scope = form_scope(page)
    target = locate(scope)

    refused = refusal(guard, "set_variation_po_number", scope, target, FAKE_PO)

    assert refused == Refusal.WRONG_ELEMENT
    assert target.input_value() == ""


def test_a_second_po_number_block_is_refused(page, guard):
    page.set_content(
        window(
            "New Variation",
            FORM_BODY + block("PO Number", '<input type="text" data-kind="po2">'),
        )
    )
    scope = form_scope(page)
    target = field(scope, "po")

    refused = refusal(guard, "set_variation_po_number", scope, target, FAKE_PO)

    assert refused == Refusal.WRONG_ELEMENT
    assert target.input_value() == ""


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: s.get_by_role("button", name="Select Client", exact=True),
        lambda s: s.locator("label").filter(has_text="Client Documents"),
    ],
    ids=["select-client", "a-label"],
)
def test_submit_variation_on_anything_but_submit_is_refused(page, guard, locate):
    page.set_content(NEW_VARIATION)
    scope = form_scope(page)
    target = locate(scope)

    assert refusal(guard, "submit_variation", scope, target) == Refusal.WRONG_ELEMENT
    assert page.locator("[data-clicked]").count() == 0


@pytest.mark.parametrize(
    ("action", "locate", "value"),
    [
        ("set_variation_po_number", lambda s: field(s, "po"), FAKE_PO),
        (
            "upload_variation_client_document",
            lambda s: field(s, "client-documents"),
            FAKE_PDF,
        ),
        ("set_variation_note", lambda s: field(s, "note"), "x"),
        (
            "submit_variation",
            lambda s: s.get_by_role("button", name="Submit", exact=True),
            None,
        ),
    ],
    ids=["po", "upload", "note", "submit"],
)
def test_the_form_actions_outside_a_new_variation_window_are_refused(
    page, guard, action, locate, value
):
    # The same blocks under Create New Task: not the New Variation form.
    page.set_content(window("Create New Task", FORM_BODY))
    scope = win(page, "Create New Task")
    target = locate(scope)

    assert refusal(guard, action, scope, target, value) == Refusal.WRONG_SCOPE
    assert page.locator("[data-clicked], [data-files]").count() == 0


# --- Active Stage: date, owner, Complete (row 38) ---------------------------
# Live (Joey's DevTools look, 1 Dec 2026): the owner is a span.btn.btn-mini
# bound exactly STAGE_OWNER_BINDING, its title and inner <b> the owner.

OWNER_BINDING = (
    "attr: { title: task.owner_display_name }, style: { color: "
    "task.has_allocation_pool ? '#007bff' : '' }, click: $root.assignTask, "
    "clickBubble: false"
)
DATE_BINDING = "text: task.due_display, click: $root.changeDueDate"


def owner_span(name: str = "Benson Hui", binding: str = OWNER_BINDING) -> str:
    return (
        f'<span class="btn btn-mini" data-bind="{binding}" title="{name}" '
        f'{ON_CLICK}><b data-bind="text: task.owner_display_name">{name}</b></span>'
    )


def active_stage(owner_html: str | None = None) -> str:
    if owner_html is None:
        owner_html = owner_span()
    return (
        '<div class="active-stage"><h4>Active Stage</h4><div>'
        f'<span class="btn btn-mini" data-bind="{DATE_BINDING}" {ON_CLICK}>'
        "04 Dec</span> "
        + owner_html
        + button("Complete", 'class="btn btn-primary btn-mini"')
        + "</div><div>Under Analysis</div>"
        + button("Assign Logs (3)")
        + "</div>"
    )


def variation_window(panel: str | None = None, extra: str = "") -> str:
    if panel is None:
        panel = active_stage()
    return window(
        "TSK_200101 PLN_10001 Fake Homes 1 Example Street",
        panel
        + "<h4>Variation tsk_200101 Variation [Residential Analysis]</h4>"
        + f"<div><strong>PO Number:</strong> {FAKE_PO}</div>"
        + extra,
    )


def task_scope(page: Page) -> Locator:
    return win(page, "TSK_200101")


def owner(scope: Locator) -> Locator:
    return scope.locator(f'span[data-bind="{OWNER_BINDING}"]')


def test_the_pinned_stage_owner_binding():
    # Any widening (a shorter or another binding) fails here.
    assert STAGE_OWNER_BINDING == OWNER_BINDING


def test_open_stage_owner_clicks_the_owner_named(page, guard):
    page.set_content(variation_window())
    scope = task_scope(page)
    target = owner(scope)

    guard.act("open_stage_owner", scope, target, "Benson Hui")

    assert clicked(target)
    assert guard.history == [("open_stage_owner", "done")]


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: s.get_by_text("04 Dec", exact=True),  # the date
        lambda s: s.get_by_role("button", name="Complete", exact=True),
        lambda s: s.get_by_role("button", name="Assign Logs (3)", exact=True),
        lambda s: owner(s).locator("b"),  # the owner's inner <b>
    ],
    ids=["date", "complete", "assign-logs", "inner-b"],
)
def test_open_stage_owner_on_anything_but_the_owner_is_refused(page, guard, locate):
    page.set_content(variation_window())
    scope = task_scope(page)
    target = locate(scope)

    assert refusal(guard, "open_stage_owner", scope, target, "Benson Hui") in (
        Refusal.WRONG_ELEMENT,
        Refusal.DENYLISTED,
    )
    assert page.locator("[data-clicked]").count() == 0


@pytest.mark.parametrize("value", [None, "", FAKE_PDF])
def test_open_stage_owner_takes_the_owner_s_name(page, guard, value):
    page.set_content(variation_window())
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, value)

    assert refused == Refusal.VALUE_MISMATCH
    assert not clicked(target)


@pytest.mark.parametrize("value", ["Punit Kerai", "Benson", "benson hui"])
def test_open_stage_owner_on_another_owner_is_refused(page, guard, value):
    page.set_content(variation_window())
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, value)

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


@pytest.mark.parametrize(
    "binding",
    [
        "click: $root.assignTask, clickBubble: false",
        OWNER_BINDING + " ",
        OWNER_BINDING.replace("assignTask", "completeTask"),
    ],
    ids=["shorter", "trailing-space", "another-handler"],
)
def test_open_stage_owner_on_a_binding_that_is_not_exact_is_refused(
    page, guard, binding
):
    page.set_content(variation_window(active_stage(owner_span(binding=binding))))
    scope = task_scope(page)
    target = scope.locator("span[title='Benson Hui']")

    refused = refusal(guard, "open_stage_owner", scope, target, "Benson Hui")

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_open_stage_owner_on_an_owner_bound_element_that_is_not_a_span(page, guard):
    shape = (
        f'<div class="btn btn-mini" data-bind="{OWNER_BINDING}" {ON_CLICK}>'
        "Benson Hui</div>"
    )
    page.set_content(variation_window(active_stage(shape)))
    scope = task_scope(page)
    target = scope.locator(f'div[data-bind="{OWNER_BINDING}"]')

    refused = refusal(guard, "open_stage_owner", scope, target, "Benson Hui")

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_open_stage_owner_outside_the_active_stage_panel_is_refused(page, guard):
    # The panel keeps its owner; an owner-bound span elsewhere is not it.
    page.set_content(
        variation_window(extra="<div>" + owner_span("Punit Kerai") + "</div>")
    )
    scope = task_scope(page)
    target = scope.locator("span[title='Punit Kerai']")

    refused = refusal(guard, "open_stage_owner", scope, target, "Punit Kerai")

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_open_stage_owner_with_no_active_stage_heading_is_refused(page, guard):
    panel = active_stage().replace("<h4>Active Stage</h4>", "<h4>Stage</h4>")
    page.set_content(variation_window(panel))
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, "Benson Hui")

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_open_stage_owner_with_two_owners_in_the_panel_is_refused(page, guard):
    page.set_content(
        variation_window(active_stage(owner_span() + owner_span("Punit Kerai")))
    )
    scope = task_scope(page)
    target = scope.locator("span[title='Benson Hui']")

    refused = refusal(guard, "open_stage_owner", scope, target, "Benson Hui")

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


# --- Assign Stage Owner for Stage (row 39) ----------------------------------
# The worst case for the pin: the Pool select sits in the same block as
# "Assign Stage to". Attach client file stays ticked and is never targeted.

USERS = (
    "<option>--- Select User ---</option>"
    "<option>Agent 3 (Summit Variations) (Engineer Level 1)</option>"
    "<option selected>Benson Hui (Team Leader)</option>"
    "<option>Punit Kerai (Engineer Level 3)</option>"
)
POOLS = "<option>--- Select Pool ---</option><option>Fake Pool</option>"
DIALOG_BODY = (
    block(
        "Assign Stage to",
        f'<select data-kind="user" onchange="this.dataset.changed=\'yes\'">{USERS}'
        "</select>"
        f'<select data-kind="pool" onchange="this.dataset.changed=\'yes\'">{POOLS}'
        "</select>",
    )
    + block(
        "Attach client file",
        '<input type="checkbox" data-kind="attach" checked>',
    )
    + block("Note", '<input type="text" placeholder="Note">')
    + button("Submit")
)
ASSIGN_STAGE = window("Assign Stage Owner for Stage: Under Analysis", DIALOG_BODY)


def dialog_scope(page: Page) -> Locator:
    return win(page, "Assign Stage Owner for Stage:")


def test_the_stage_owner_is_chosen_and_submitted(page, guard):
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)
    users = field(scope, "user")
    submit = scope.get_by_role("button", name="Submit", exact=True)

    guard.act("select_stage_owner", scope, users, "Punit Kerai (Engineer Level 3)")
    guard.act("submit_stage_owner", scope, submit)

    assert users.input_value() == "Punit Kerai (Engineer Level 3)"
    assert clicked(submit)
    assert field(scope, "attach").is_checked()
    assert field(scope, "pool").input_value() == "--- Select Pool ---"


def test_select_stage_owner_on_the_pool_select_is_refused(page, guard):
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)
    pools = field(scope, "pool")

    refused = refusal(guard, "select_stage_owner", scope, pools, "Fake Pool")

    assert refused == Refusal.WRONG_ELEMENT
    assert pools.input_value() == "--- Select Pool ---"


@pytest.mark.parametrize("value", ["Punit Kerai", "Nobody (Team Leader)"])
def test_select_stage_owner_needs_an_exact_option(page, guard, value):
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)
    users = field(scope, "user")

    refused = refusal(guard, "select_stage_owner", scope, users, value)

    assert refused == Refusal.OPTION_NOT_FOUND
    assert users.input_value() == "Benson Hui (Team Leader)"


# Agent 2's Base Cut Inspection (Joey, 17 Dec 2026): its pool, never a user.


def test_the_stage_pool_is_chosen_the_user_list_untouched(page, guard):
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)

    guard.act("select_stage_owner_pool", scope, field(scope, "pool"), "Fake Pool")

    assert field(scope, "pool").input_value() == "Fake Pool"
    assert field(scope, "user").get_attribute("data-changed") is None


@pytest.mark.parametrize(
    ("kind", "value", "reason"),
    [
        ("user", "Punit Kerai (Engineer Level 3)", Refusal.WRONG_ELEMENT),
        ("pool", "Another Pool", Refusal.OPTION_NOT_FOUND),
        ("pool", "--- Select Pool ---", Refusal.VALUE_MISMATCH),
    ],
    ids=["user-select", "not-an-option", "placeholder"],
)
def test_select_stage_owner_pool_chooses_only_a_pool(page, guard, kind, value, reason):
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)

    refused = refusal(
        guard, "select_stage_owner_pool", scope, field(scope, kind), value
    )

    assert refused == reason
    assert page.locator("[data-changed]").count() == 0


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: field(s, "attach"),
        lambda s: s.get_by_placeholder("Note"),
    ],
    ids=["attach-client-file", "note"],
)
def test_submit_stage_owner_on_anything_but_submit_is_refused(page, guard, locate):
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)
    target = locate(scope)

    refused = refusal(guard, "submit_stage_owner", scope, target)

    assert refused == Refusal.WRONG_ELEMENT
    assert field(scope, "attach").is_checked()
    assert page.locator("[data-clicked]").count() == 0


@pytest.mark.parametrize(
    ("action", "locate", "value"),
    [
        ("select_stage_owner", lambda s: field(s, "user"), "Benson Hui (Team Leader)"),
        ("select_stage_owner_pool", lambda s: field(s, "pool"), "Fake Pool"),
        (
            "submit_stage_owner",
            lambda s: s.get_by_role("button", name="Submit", exact=True),
            None,
        ),
    ],
    ids=["select", "select-pool", "submit"],
)
def test_the_dialog_actions_outside_its_window_are_refused(
    page, guard, action, locate, value
):
    page.set_content(window("New Variation", DIALOG_BODY))
    scope = form_scope(page)
    target = locate(scope)

    assert refusal(guard, action, scope, target, value) == Refusal.WRONG_SCOPE
    assert page.locator("[data-clicked], [data-changed]").count() == 0


# --- The denylist word `complete` (SPEC -> Agent 3 -> Guard additions) -------
# A contains match, case-insensitive, like `close` (Joey, 1 Dec 2026: "一起擋
# (A)"): the Active Stage's Complete, and also the pool "Completed Layout".


@pytest.mark.parametrize("name", ["Complete", "COMPLETE", "Mark complete"])
def test_a_complete_button_is_refused_for_any_action(page, guard, name):
    page.set_content(window("Note 300001", button(name)))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name=name, exact=True)

    assert refusal(guard, "assign_note", scope, target) == Refusal.DENYLISTED
    assert not clicked(target)


def test_an_owner_reading_complete_is_refused(page, guard):
    # Every pin holds; the denylist still refuses it.
    page.set_content(variation_window(active_stage(owner_span("Complete"))))
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, "Complete")

    assert refused == Refusal.DENYLISTED
    assert not clicked(target)


@pytest.mark.parametrize("action", ["open_new_task_detail", "open_variation_detail"])
def test_a_details_cell_reading_completed_layout_is_refused(page, guard, action):
    # Under a Variation sub-row's header, so open_variation_detail's pin holds
    # and only the denylist refuses it.
    page.set_content(
        window(
            "pln_10001 Fake Homes 1 Example Street",
            "<table><tbody>"
            + header(
                '<span class="badge">Variation</span> '
                "<span>(tsk_200101 Variation)</span> " + button("Unassign")
            )
            + details("Completed Layout", "Certification Passed")
            + "</tbody></table>",
        )
    )
    scope = tasks_scope(page)
    target = scope.get_by_role("cell", name="Completed Layout", exact=True)

    assert refusal(guard, action, scope, target) == Refusal.DENYLISTED
    assert not clicked(target)


POOL_LIST = (
    '<select aria-label="Pool" onchange="this.dataset.changed=\'yes\'">'
    "<option>--Select Pool--</option><option>PO Allocation Pool</option>"
    "<option>Completed Layout</option></select>"
)


def test_a_return_to_the_completed_layout_pool_is_refused(page, guard):
    # The collateral Joey accepted: Summit's return to such a pool stops
    # ("Note not returned"); nothing is chosen.
    page.set_content(window("Note 300001", POOL_LIST))
    scope = win(page, "Note 300001")
    pools = scope.locator("select")

    refused = refusal(guard, "select_note_pool", scope, pools, "Completed Layout")

    assert refused == Refusal.DENYLISTED
    assert pools.input_value() == "--Select Pool--"


def test_another_pool_is_still_chosen_beside_a_completed_option(page, guard):
    # D5: only the chosen option counts, so B1's and Summit's pool returns pass.
    page.set_content(window("Note 300001", POOL_LIST))
    scope = win(page, "Note 300001")
    pools = scope.locator("select")

    guard.act("select_note_pool", scope, pools, "PO Allocation Pool")

    assert pools.input_value() == "PO Allocation Pool"


# --- Review fixes (task 10.1 second-model review) ---------------------------
# Only the two named tasks' Variation; only a Variation's own details row;
# never the user list's placeholder.

NAMED_TASKS_PAGE = window(
    "pln_10001 Fake Homes 1 Example Street",
    "<table><tbody>"
    + header(
        "<span>(tsk_200002)</span> <span>| Site Classification &amp; Footing"
        " Details</span> " + button("Variation") + button("Unassign")
    )
    + details("Punit Kerai", "Certification Passed")
    + header(
        "<span>(tsk_200004)</span> <span>| Compaction Test</span> "
        + button("Variation")
        + button("Unassign")
    )
    + details("Fake Engineer", "Certification Passed")
    + header(
        "<span>(tsk_200005)</span> <span>| Residential Analysis Review</span> "
        + button("Variation")
        + button("Unassign")
    )
    + details("Fake Engineer", "Certification Passed")
    + "</tbody></table>",
)


def test_open_variation_form_on_site_classification_is_allowed(page, guard):
    page.set_content(NAMED_TASKS_PAGE)
    scope = tasks_scope(page)
    target = header_button(scope, "(tsk_200002) | Site Classification", "Variation")

    guard.act("open_variation_form", scope, target)

    assert clicked(target)


@pytest.mark.parametrize(
    "header_text",
    ["(tsk_200004) | Compaction Test", "(tsk_200005) | Residential Analysis Review"],
    ids=["compaction-test", "longer-name"],
)
def test_open_variation_form_on_any_other_task_is_refused(page, guard, header_text):
    page.set_content(NAMED_TASKS_PAGE)
    scope = tasks_scope(page)
    target = header_button(scope, header_text, "Variation")

    refused = refusal(guard, "open_variation_form", scope, target)

    assert refused == Refusal.WRONG_ELEMENT
    assert page.locator("[data-clicked]").count() == 0


NOTES_TABLE = (
    "<table><tbody><tr><td>Fake Note title</td>"
    f"<td {ON_CLICK}>{button('Resolve')}</td></tr></tbody></table>"
)


@pytest.mark.parametrize(
    "locate",
    [
        # The Notes table's Resolve cell (row 35)
        lambda s: s.get_by_role("cell", name="Resolve", exact=True),
        # A top-level task's details cell
        lambda s: (
            s.locator("tr").nth(1).get_by_role("cell", name="Fake Creator", exact=True)
        ),
        # The Variation's own header cell
        lambda s: s.locator("tr").nth(4).get_by_role("cell"),
    ],
    ids=["resolve-cell", "task-details", "variation-header"],
)
def test_open_variation_detail_on_any_but_a_variation_details_cell_is_refused(
    page, guard, locate
):
    page.set_content(TASKS_PAGE.replace("</section>", NOTES_TABLE + "</section>"))
    scope = tasks_scope(page)
    target = locate(scope)

    refused = refusal(guard, "open_variation_detail", scope, target)

    assert refused == Refusal.WRONG_ELEMENT
    assert page.locator("[data-clicked]").count() == 0


def test_select_stage_owner_never_chooses_the_placeholder(page, guard):
    # Choosing "--- Select User ---" then Submit could clear the stage owner.
    page.set_content(ASSIGN_STAGE)
    scope = dialog_scope(page)
    users = field(scope, "user")

    refused = refusal(guard, "select_stage_owner", scope, users, "--- Select User ---")

    assert refused == Refusal.VALUE_MISMATCH
    assert users.input_value() == "Benson Hui (Team Leader)"


# --- Checkpoint V-C: an owner reading "Unassigned"; live's sub-row arrow ------
# A new task's Active Stage owner reads "Unassigned" (screen-map rows 19, 38):
# only `open_stage_owner`, on its pinned span, reading exactly that, is spared
# the denylist word `unassign`. A Variation header's innerText starts "↳ "
# on live (row 35, read-only look 3 Dec 2026).


def test_open_stage_owner_clicks_an_owner_reading_unassigned(page, guard):
    page.set_content(variation_window(active_stage(owner_span("Unassigned"))))
    scope = task_scope(page)
    target = owner(scope)

    guard.act("open_stage_owner", scope, target, "Unassigned")

    assert clicked(target)
    assert guard.history == [("open_stage_owner", "done")]


@pytest.mark.parametrize(
    ("shape", "value"),
    [
        (owner_span("Unassign"), "Unassign"),
        (owner_span("unassigned"), "unassigned"),
        (owner_span("Unassigned user"), "Unassigned user"),
        (owner_span("Unassigned Unassign"), "Unassigned Unassign"),
        (
            owner_span("Unassigned").replace(
                "<span ", '<span aria-label="Unassign stage" ', 1
            ),
            "Unassigned",
        ),
    ],
    ids=["unassign", "lowercase", "longer", "both-words", "aria-label"],
)
def test_open_stage_owner_spares_nothing_but_the_exact_unassigned(
    page, guard, shape, value
):
    page.set_content(variation_window(active_stage(shape)))
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, value)

    assert refused == Refusal.DENYLISTED
    assert not clicked(target)


UNASSIGNED_CELL_PAGE = window(
    "pln_10001 Fake Homes 1 Example Street",
    "<table><tbody>"
    + header(
        '<span class="badge">Variation</span> '
        "<span>(tsk_200101 Variation)</span> " + button("Unassign")
    )
    + details("Unassigned", "Under Analysis")
    + "</tbody></table>"
    + button("Unassigned"),
)


@pytest.mark.parametrize(
    ("action", "locate", "expected"),
    [
        # Every pin of open_variation_detail passes on this cell: only the
        # denylist refuses it, so the word is spared on no other action.
        (
            "open_variation_detail",
            lambda s: s.get_by_role("cell", name="Unassigned", exact=True),
            (Refusal.DENYLISTED,),
        ),
        (
            "open_new_task_detail",
            lambda s: s.get_by_role("cell", name="Unassigned", exact=True),
            (Refusal.DENYLISTED, Refusal.WRONG_ELEMENT),
        ),
        (
            "assign_note",
            lambda s: s.get_by_role("button", name="Unassigned", exact=True),
            (Refusal.DENYLISTED, Refusal.WRONG_ELEMENT),
        ),
        (
            "open_variation_detail",
            lambda s: s.get_by_role("button", name="Unassign", exact=True),
            (Refusal.DENYLISTED, Refusal.WRONG_ELEMENT),
        ),
    ],
    ids=["variation-detail-cell", "task-detail-cell", "button", "unassign-button"],
)
def test_unassigned_on_any_other_action_or_target_is_refused(
    page, guard, action, locate, expected
):
    page.set_content(UNASSIGNED_CELL_PAGE)
    scope = tasks_scope(page)
    target = locate(scope)

    assert refusal(guard, action, scope, target) in expected
    assert page.locator("[data-clicked]").count() == 0


def arrow_page(arrow: str) -> str:
    return window(
        "pln_10001 Fake Homes 1 Example Street",
        "<table><tbody>"
        + header(
            f'<span>{arrow}</span> <span class="badge">Variation</span> '
            "<span>(tsk_200101 Variation)</span> " + button("Unassign")
        )
        + details("Benson Hui", "Under Analysis")
        + "</tbody></table>",
    )


def test_open_variation_detail_under_live_s_text_arrow_is_allowed(page, guard):
    page.set_content(arrow_page("↳"))
    scope = tasks_scope(page)
    target = scope.get_by_role("cell", name="Fake Creator", exact=True)

    guard.act("open_variation_detail", scope, target)

    assert clicked(target)


@pytest.mark.parametrize(
    "arrow", ["→", "↳ ↳", "Fake ↳", "↳ Note"], ids=["other", "two", "before", "after"]
)
def test_open_variation_detail_under_any_other_leading_text_is_refused(
    page, guard, arrow
):
    page.set_content(arrow_page(arrow))
    scope = tasks_scope(page)
    target = scope.get_by_role("cell", name="Fake Creator", exact=True)

    refused = refusal(guard, "open_variation_detail", scope, target)

    assert refused == Refusal.WRONG_ELEMENT
    assert not clicked(target)


# --- V.4 (3 Dec 2026): a new Variation's owner reads "Completed Layout" -----
# Live's first booking: the new Variation's Active Stage owner read the pool
# "Completed Layout", not "Unassigned". Only `open_stage_owner`, on its
# pinned span, reading exactly that, is spared the denylist word `complete`;
# any other text holding "complete" still refuses it (decisions, 3 Dec 2026,
# Agent 3 V.4: V2 read-back and the stage owner).


def test_open_stage_owner_clicks_an_owner_reading_completed_layout(page, guard):
    page.set_content(variation_window(active_stage(owner_span("Completed Layout"))))
    scope = task_scope(page)
    target = owner(scope)

    guard.act("open_stage_owner", scope, target, "Completed Layout")

    assert clicked(target)
    assert guard.history == [("open_stage_owner", "done")]


@pytest.mark.parametrize(
    ("shape", "value"),
    [
        (owner_span("Complete"), "Complete"),
        (owner_span("completed layout"), "completed layout"),
        (owner_span("Completed Layouts"), "Completed Layouts"),
        (owner_span("Completed Layout Complete"), "Completed Layout Complete"),
        (owner_span("Completed"), "Completed"),
        (
            owner_span("Completed Layout").replace(
                "<span ", '<span aria-label="Complete stage" ', 1
            ),
            "Completed Layout",
        ),
    ],
    ids=["complete", "lowercase", "longer", "both", "completed", "aria-label"],
)
def test_open_stage_owner_spares_nothing_but_the_exact_completed_layout(
    page, guard, shape, value
):
    page.set_content(variation_window(active_stage(shape)))
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, value)

    assert refused == Refusal.DENYLISTED
    assert not clicked(target)


def test_open_stage_owner_spares_only_the_phrase_when_the_title_adds_complete(
    page, guard
):
    # The sparing active (value exactly "Completed Layout") but the title
    # holds "Complete" besides the phrase: still refused (review, V.4 fix).
    shape = owner_span("Completed Layout").replace(
        'title="Completed Layout"', 'title="Completed Layout Complete"', 1
    )
    page.set_content(variation_window(active_stage(shape)))
    scope = task_scope(page)
    target = owner(scope)

    refused = refusal(guard, "open_stage_owner", scope, target, "Completed Layout")

    assert refused == Refusal.DENYLISTED
    assert not clicked(target)
