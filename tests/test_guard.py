"""Tests for mysys/guard.py, the action guard (task 1.4).

Headless Chromium on local HTML (page.set_content), offline: no site is
touched (CLAUDE.md Must never #2 and #3; decisions, 16 Oct 2026, D3). A click
is seen through an inline onclick that sets data-clicked, read back with
get_attribute; tests never act on the page themselves (guard_check.py).
"""

import re
import traceback
from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Locator, Page

from po_agent.core.errors import GuardRefusal, UnexpectedScreen
from po_agent.mysys.guard import (
    ALLOWLIST,
    DENYLIST,
    DENYLIST_SPARED,
    SELECT_OPENERS,
    UNLINK_USER_BINDING,
    ActionGuard,
    Allowed,
    Refusal,
    Refused,
)

FAKE_PDF = {
    "name": "fake_po.pdf",
    "mimeType": "application/pdf",
    "buffer": b"%PDF-1.4 fake",
}
PASSWORD = "s3cr3t-Value-42"


# `browser` is tests/conftest.py's: one headless Chromium per module.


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
    return f"<button {attrs} onclick=\"this.dataset.clicked='yes'\">{name}</button>"


def window(heading: str, body: str, *, hidden: bool = False) -> str:
    """A floating window; hidden = minimised (still in the page)."""
    return f"<section{' hidden' if hidden else ''}><h2>{heading}</h2>{body}</section>"


def win(page: Page, heading: str) -> Locator:
    # CSS, so a hidden copy matches too: the guard must pick the visible one.
    return page.locator("section").filter(has=page.locator("h2", has_text=heading))


def clicked(locator: Locator) -> bool:
    return locator.get_attribute("data-clicked") == "yes"


def refusal(guard: ActionGuard, *args) -> Refusal:
    with pytest.raises(GuardRefusal) as caught:
        guard.act(*args)
    return caught.value.reason


# --- allowlist and denylist -------------------------------------------------


def test_allowlist_is_spec_section_5_plus_the_spec_additions():
    # docs/specs/spec.md §5, SPEC -> Guard additions, plan Open question 3.
    assert ALLOWLIST == {
        "login_username": "fill",
        "login_password": "fill",
        "login_submit": "click",
        "open_project_tab": "click",
        "open_note_pool": "click",
        "open_projects_subtab": "click",
        "open_my_notes": "click",  # live's stale-Note read (10 Nov 2026)
        "move_pointer_off_menu": "move",  # Joey, 28 Oct 2026
        "open_pool": "click",
        "set_pool_filter": "select",
        "set_locked_filter": "select",
        "set_source_filter": "select",  # Summit's Source filter (task 9.6)
        "open_source_filter": "click",  # its options load on open (27 Nov 2026)
        "search_note_pool": "fill",
        "refresh_note_pool": "click",
        "open_note": "click",
        "select_note_user": "select",
        "select_note_pool": "select",
        "assign_note": "click",
        # Summit's `---` return: the Assignee block's user Unlink only
        # (Joey, 27 Nov 2026; CLAUDE.md Must never #2)
        "unlink_assignee": "click",
        "download_attachment": "click",
        "search_project": "fill",
        "submit_project_search": "press",  # Enter, Joey 28 Oct 2026
        "open_project": "click",
        "open_create_new_task": "click",
        "set_creator": "select",
        "tick_compaction_test": "check",
        # Agent 2's Base Cut Inspection (Joey, 17 Dec 2026), pinned to its
        # own checkbox and to the Assign Stage Owner window's Pool select
        "tick_base_cut_inspection": "check",
        "select_stage_owner_pool": "select",
        "set_po_number": "fill",
        "upload_document": "upload",
        "set_task_note": "fill",
        "untick_send_email_notification": "uncheck",
        "submit_task": "click",
        "open_hold": "click",
        "set_hold_note": "fill",
        "confirm_hold": "click",
        "link_to_project": "click",
        "link_search_project": "fill",
        "submit_link_search": "press",  # Enter, Joey 28 Oct 2026
        "link_select_project": "click",
        "mark_solved": "click",
        "search_task": "fill",
        "open_task_detail": "click",
        # W2's read-only clicks and select (row 19; task 4.2)
        "open_new_task_detail": "click",
        "back_to_project": "select",
        "open_project_documents": "click",
        "open_project_tasks": "click",
        # The hold re-check reads a lost hold's project Log (read only; Joey,
        # 16 Dec 2026), pinned to the project window's "Log" button
        "open_project_log": "click",
        # Agent 3's peek reads a target task's Stage Table (read only; Joey,
        # 14 Dec 2026), pinned to the task view's "Stage Table" button
        "open_stage_table": "click",
        # Agent 3's Variation and stage owner (task 10.1; screen-map rows
        # 35-39), each pinned to its one target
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


def test_denylist_is_the_spec_list():
    assert set(DENYLIST) == {
        "discard",
        "unlink",
        "cancel",
        "un-hold",
        "change project",
        "unassign",
        "remove",
        "delete",
        "close",
        # The Active Stage's Complete (Agent 3, task 10.1; Joey, 1 Dec 2026:
        # a contains match, "Completed Layout" refused too)
        "complete",
    }


# --- denylist on the element itself -----------------------------------------

DENYLISTED_NAMES = [
    "Discard",
    "Unlink",
    "Cancel",
    "Undo Cancellation",
    "Un-Hold",
    "Change Project",
    "Unassign",
    "Remove",
    "Delete",
    "close",
    "Close",
    "CLOSE",
]


@pytest.mark.parametrize("name", DENYLISTED_NAMES)
def test_act_refuses_each_denylisted_name_and_does_not_click(page, guard, name):
    page.set_content(window("Note 300001", button(name)))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name=name, exact=True)

    assert refusal(guard, "assign_note", scope, target) == Refusal.DENYLISTED
    assert not clicked(target)


@pytest.mark.parametrize(
    "html, locate",
    [
        (button("x", 'aria-label="Remove file"'), lambda s: s.get_by_role("button")),
        (button("x", 'title="Delete row"'), lambda s: s.get_by_role("button")),
        (
            '<input type="button" value="Close" '
            "onclick=\"this.dataset.clicked='yes'\">",
            lambda s: s.locator("input"),
        ),
        (
            "<div onclick=\"this.dataset.clicked='yes'\">Close</div>",
            lambda s: s.get_by_text("Close", exact=True),
        ),
    ],
    ids=["aria-label", "title", "input-value", "generic-text"],
)
def test_denylisted_word_in_any_name_source_is_refused(page, guard, html, locate):
    page.set_content(window("Note 300001", html))
    scope = win(page, "Note 300001")
    target = locate(scope)

    assert refusal(guard, "assign_note", scope, target) == Refusal.DENYLISTED
    assert not clicked(target)


def test_denylisted_name_from_a_label_for_is_refused(page, guard):
    page.set_content(
        window(
            "Note 300001",
            '<label for="t">Delete note</label><input id="t" type="text">',
        )
    )
    scope = win(page, "Note 300001")
    target = scope.locator("#t")

    assert refusal(guard, "set_task_note", scope, target, "x") == Refusal.DENYLISTED
    assert target.input_value() == ""


def test_window_text_does_not_count_only_the_element(page, guard):
    # A street named "... Close" in the heading and a window Close control.
    page.set_content(
        window(
            "pln_10001 B1 Homes 12 Sample Close",
            '<div class="ctl">Close</div>' + button("Create New Task"),
        )
    )
    scope = win(page, "pln_10001 B1 Homes 12 Sample Close")
    target = scope.get_by_role("button", name="Create New Task", exact=True)

    guard.act("open_create_new_task", scope, target)

    assert clicked(target)


def test_refusal_message_holds_no_page_text(page, guard):
    page.set_content(window("Note 300001", button("12 Sample Close")))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="12 Sample Close", exact=True)

    with pytest.raises(GuardRefusal) as caught:
        guard.act("assign_note", scope, target)

    assert "Sample" not in str(caught.value)
    assert "Sample" not in repr(caught.value.args)
    assert caught.value.action == "assign_note"
    assert caught.value.reason == Refusal.DENYLISTED


# --- select: the select's name plus the chosen option (D5) ------------------

STATUS_SELECT = (
    '<select aria-label="Status"><option>Pending</option>'
    "<option>Solved</option><option>Discard</option></select>"
)
USER_SELECT = (
    '<select aria-label="User"><option>--Select User--</option>'
    "<option selected>Sam Close</option>"
    "<option>Agent 1 (MySys Only)</option><option>Pat Remove</option></select>"
)


def test_select_refuses_a_denylisted_chosen_option(page, guard):
    page.set_content(window("Note Pool", STATUS_SELECT))
    scope = win(page, "Note Pool")
    target = scope.get_by_role("combobox", name="Status", exact=True)

    refused = refusal(guard, "set_pool_filter", scope, target, "Discard")

    assert refused == Refusal.DENYLISTED
    assert target.input_value() == "Pending"


def test_select_ignores_denylisted_options_that_are_not_chosen(page, guard):
    # "Sam Close" is even the current selection; only the chosen label counts.
    page.set_content(window("Note 300001", USER_SELECT))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("combobox", name="User", exact=True)

    guard.act("select_note_user", scope, target, "Agent 1 (MySys Only)")

    assert target.input_value() == "Agent 1 (MySys Only)"


@pytest.mark.parametrize("label", ["Agent 1", "agent 1 (mysys only)", "Nobody"])
def test_select_refuses_an_option_that_is_not_an_exact_label(page, guard, label):
    page.set_content(window("Note 300001", USER_SELECT))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("combobox", name="User", exact=True)

    refused = refusal(guard, "select_note_user", scope, target, label)

    assert refused == Refusal.OPTION_NOT_FOUND
    assert target.input_value() == "Sam Close"


# --- Pending button and Hold-dialog checkboxes ------------------------------

STATUS_BUTTONS = (
    '<div role="group" aria-label="Status buttons">'
    + button("Pending")
    + button("Solved")
    + button("Discard")
    + "</div>"
)


def test_pending_button_is_refused(page, guard):
    page.set_content(window("Note 300001", STATUS_BUTTONS))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Pending", exact=True)

    assert refusal(guard, "mark_solved", scope, target) == Refusal.PENDING_BUTTON
    assert not clicked(target)


def test_solved_button_is_allowed(page, guard):
    page.set_content(window("Note 300001", STATUS_BUTTONS))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Solved", exact=True)

    guard.act("mark_solved", scope, target)

    assert clicked(target)


HOLD_WINDOW_BODY = (
    '<label><input type="checkbox" checked> Send me a reminder email every days'
    "</label>"
    '<label><input type="checkbox"> Job 1</label>' + button("Hold")
)


@pytest.mark.parametrize(
    "action, name, ticked",
    [
        (
            "untick_send_email_notification",
            "Send me a reminder email every days",
            True,
        ),
        ("tick_compaction_test", "Job 1", False),
    ],
)
def test_any_checkbox_in_a_hold_window_is_refused(page, guard, action, name, ticked):
    page.set_content(window("Hold Task: tsk_200001", HOLD_WINDOW_BODY))
    scope = win(page, "Hold Task: tsk_200001")
    target = scope.get_by_role("checkbox", name=name, exact=True)

    assert refusal(guard, action, scope, target) == Refusal.HOLD_CHECKBOX
    assert target.is_checked() is ticked


def test_checkbox_elsewhere_is_refused_while_a_hold_window_is_open(page, guard):
    page.set_content(
        window("Hold Task: tsk_200001", HOLD_WINDOW_BODY)
        + window(
            "Note 300001",
            '<label><input type="checkbox" checked> Send Email Notification</label>',
        )
    )
    scope = win(page, "Note 300001")
    target = scope.get_by_role("checkbox", name="Send Email Notification", exact=True)

    refused = refusal(guard, "untick_send_email_notification", scope, target)

    assert refused == Refusal.HOLD_CHECKBOX
    assert target.is_checked()


@pytest.mark.parametrize("hold_window_minimised", [False, True])
def test_send_email_untick_is_allowed_without_a_visible_hold_window(
    page, guard, hold_window_minimised
):
    hold = (
        window("Hold Task: tsk_200001", HOLD_WINDOW_BODY, hidden=True)
        if hold_window_minimised
        else ""
    )
    page.set_content(
        hold
        + window(
            "Note 300001",
            '<label><input type="checkbox" checked> Send Email Notification</label>',
        )
    )
    scope = win(page, "Note 300001")
    target = scope.get_by_role("checkbox", name="Send Email Notification", exact=True)

    guard.act("untick_send_email_notification", scope, target)

    assert not target.is_checked()


def test_hold_confirm_button_in_the_hold_window_is_allowed(page, guard):
    page.set_content(window("Hold Task: tsk_200001", HOLD_WINDOW_BODY))
    scope = win(page, "Hold Task: tsk_200001")
    target = scope.get_by_role("button", name="Hold", exact=True)

    guard.act("confirm_hold", scope, target)

    assert clicked(target)


# --- scope and exactly one visible match ------------------------------------


def test_no_match_is_refused(page, guard):
    page.set_content(window("Note 300001", button("Solved")))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Assign", exact=True)

    assert refusal(guard, "assign_note", scope, target) == Refusal.TARGET_NOT_FOUND


def test_two_visible_matches_are_refused(page, guard):
    page.set_content(window("Note 300001", button("Assign") + button("Assign")))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Assign", exact=True)

    assert refusal(guard, "assign_note", scope, target) == Refusal.TARGET_AMBIGUOUS
    assert not clicked(target.first)
    assert not clicked(target.last)


def test_target_outside_the_scope_is_refused(page, guard):
    page.set_content(
        window("Create New Task", "<p>form</p>")
        + window("pln_10001 B1 Homes", button("Submit"))
    )
    scope = win(page, "Create New Task")
    target = page.get_by_role("button", name="Submit", exact=True)

    refused = refusal(guard, "submit_task", scope, target)

    assert refused == Refusal.TARGET_OUTSIDE_SCOPE
    assert not clicked(target)


def test_scope_not_found_is_refused(page, guard):
    page.set_content(window("Note 300001", button("Hold")))
    scope = win(page, "Hold Task: tsk_999999")
    target = scope.get_by_role("button", name="Hold", exact=True)

    assert refusal(guard, "confirm_hold", scope, target) == Refusal.SCOPE_NOT_FOUND


def test_two_visible_scopes_are_refused(page, guard):
    page.set_content(
        window("Note 300001", button("Assign")) + window("Note 300001", "<p>x</p>")
    )
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Assign", exact=True)

    assert refusal(guard, "assign_note", scope, target) == Refusal.SCOPE_AMBIGUOUS
    assert not clicked(target)


def test_hidden_copy_in_a_minimised_window_is_never_the_one_acted_on(page, guard):
    page.set_content(
        window("Note 300001", button("Assign", 'id="hidden"'), hidden=True)
        + window("Note 300001", button("Assign", 'id="shown"'))
    )
    scope = win(page, "Note 300001")
    target = scope.locator("button", has_text="Assign")  # matches both copies

    guard.act("assign_note", scope, target)

    assert clicked(page.locator("#shown"))
    assert not clicked(page.locator("#hidden"))


# --- action names and values ------------------------------------------------


def test_unknown_action_is_refused(page, guard):
    page.set_content(window("Note 300001", button("Assign")))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Assign", exact=True)

    assert refusal(guard, "press_assign", scope, target) == Refusal.UNKNOWN_ACTION
    assert not clicked(target)


@pytest.mark.parametrize(
    "action, value",
    [
        ("assign_note", "x"),
        ("tick_compaction_test", "x"),
        ("tick_base_cut_inspection", "x"),
        ("set_po_number", None),
        ("set_po_number", FAKE_PDF),
        ("select_note_user", None),
        ("upload_document", "fake_po.pdf"),
        ("upload_document", None),
    ],
)
def test_value_that_does_not_fit_the_action_is_refused(page, guard, action, value):
    page.set_content(window("Note 300001", button("Assign")))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Assign", exact=True)

    assert refusal(guard, action, scope, target, value) == Refusal.VALUE_MISMATCH
    assert not clicked(target)


def test_unknown_action_is_refused_without_touching_the_page(browser, guard):
    page = browser.new_page()
    scope = page.locator("section")
    target = scope.get_by_role("button", name="Assign", exact=True)
    page.close()  # any page call would now raise a Playwright error

    verdict = guard.vet("press_assign", scope, target)
    assert verdict == Refused(Refusal.UNKNOWN_ACTION)
    assert refusal(guard, "press_assign", scope, target) == Refusal.UNKNOWN_ACTION


# --- each kind acts on the element and reads back ---------------------------

CREATE_TASK_FORM = (
    '<label for="po">PO Number</label><input id="po" type="text">'
    '<label><input type="checkbox"> - Compaction Test</label>'
    '<label for="doc">PO Documents</label>'
    '<input id="doc" type="file" '
    'onchange="this.dataset.files=this.files[0].name">'
    + '<label for="cr">Creator</label>'
    '<select id="cr"><option>Project Creator</option>'
    "<option>Perth Scheduling</option></select>" + button("Submit")
)


def test_fill_check_select_and_upload_act_and_read_back(page, guard):
    page.set_content(window("Create New Task", CREATE_TASK_FORM))
    scope = win(page, "Create New Task")
    po = scope.get_by_label("PO Number", exact=True)
    compaction = scope.get_by_role("checkbox", name="- Compaction Test", exact=True)
    creator = scope.get_by_label("Creator", exact=True)
    upload = scope.get_by_label("PO Documents", exact=True)

    guard.act("set_po_number", scope, po, "2600001B/048")
    guard.act("tick_compaction_test", scope, compaction)
    guard.act("set_creator", scope, creator, "Perth Scheduling")
    guard.act("upload_document", scope, upload, FAKE_PDF)

    assert po.input_value() == "2600001B/048"
    assert compaction.is_checked()
    assert creator.input_value() == "Perth Scheduling"
    assert upload.get_attribute("data-files") == "fake_po.pdf"


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("- Base Cut Inspection", None),
        ("- Compaction Test", Refusal.WRONG_ELEMENT),
        ("- Base Cut Inspection & Survey", Refusal.WRONG_ELEMENT),
        ("Base Cut Inspection", Refusal.WRONG_ELEMENT),
    ],
)
def test_tick_base_cut_inspection_ticks_only_its_own_checkbox(
    page, guard, name, reason
):
    page.set_content(
        window(
            "Create New Task",
            f'<input type="checkbox" aria-label="{name}">' + button("Submit"),
        )
    )
    scope = win(page, "Create New Task")
    box = scope.get_by_role("checkbox")

    if reason is None:
        guard.act("tick_base_cut_inspection", scope, box)
    else:
        assert refusal(guard, "tick_base_cut_inspection", scope, box) == reason
    assert box.is_checked() is (reason is None)


def test_tick_base_cut_inspection_on_a_button_is_refused(page, guard):
    page.set_content(window("Create New Task", button("- Base Cut Inspection")))
    scope = win(page, "Create New Task")
    target = scope.get_by_role("button", name="- Base Cut Inspection", exact=True)

    reason = refusal(guard, "tick_base_cut_inspection", scope, target)

    assert reason == Refusal.WRONG_ELEMENT
    assert not clicked(target)


# --- vet() decides, act() acts ----------------------------------------------


def test_vet_refuses_without_clicking(page, guard):
    page.set_content(window("Note 300001", STATUS_BUTTONS))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Discard", exact=True)

    verdict = guard.vet("mark_solved", scope, target)

    assert verdict == Refused(Refusal.DENYLISTED)
    assert not clicked(target)
    assert guard.history == []


def test_vet_allows_without_clicking(page, guard):
    page.set_content(window("Note 300001", STATUS_BUTTONS))
    scope = win(page, "Note 300001")
    target = scope.get_by_role("button", name="Solved", exact=True)

    verdict = guard.vet("mark_solved", scope, target)

    assert isinstance(verdict, Allowed)
    assert not clicked(target)


# --- history and typed values -----------------------------------------------

LOGIN_FORM = (
    '<label for="u">Username</label><input id="u" type="text">'
    '<label for="p">Password</label><input id="p" type="password">' + button("Log in")
)


def test_history_records_action_and_outcome_only(page, guard):
    page.set_content(
        window("Login", LOGIN_FORM) + window("Note 300001", button("Unlink"))
    )
    login = win(page, "Login")
    note = win(page, "Note 300001")
    password = login.get_by_label("Password", exact=True)

    guard.act("login_password", login, password, PASSWORD)
    with pytest.raises(GuardRefusal):
        guard.act(
            "assign_note", note, note.get_by_role("button", name="Unlink", exact=True)
        )

    assert password.input_value() == PASSWORD
    assert guard.history == [
        ("login_password", "done"),
        ("assign_note", Refusal.DENYLISTED),
    ]


def test_typed_value_never_appears_in_history_verdict_or_error(page, guard):
    page.set_content(window("Login", LOGIN_FORM))
    login = win(page, "Login")
    password = login.get_by_label("Password", exact=True)
    missing = login.get_by_label("Passcode", exact=True)

    verdict = guard.vet("login_password", login, password, PASSWORD)
    guard.act("login_password", login, password, PASSWORD)
    with pytest.raises(GuardRefusal) as caught:
        guard.act("login_password", login, missing, PASSWORD)

    for text in (repr(verdict), repr(guard.history), str(caught.value)):
        assert PASSWORD not in text
    assert PASSWORD not in repr(caught.value.args)


# --- review fixes: untested refusals and Playwright error text --------------


def test_element_with_no_readable_name_is_refused(page, guard):
    page.set_content(window("Note 300001", button("Assign", 'aria-hidden="true"')))
    scope = win(page, "Note 300001")
    target = scope.locator("button")

    assert refusal(guard, "assign_note", scope, target) == Refusal.NAME_UNREADABLE
    assert not clicked(target)


@pytest.mark.parametrize(
    "action, value, locate",
    [
        ("set_pool_filter", "Pending", lambda s: s.locator("input")),
        ("search_note_pool", "300001", lambda s: s.locator("select")),
    ],
)
def test_select_kind_and_select_element_must_go_together(
    page, guard, action, value, locate
):
    page.set_content(
        window("Note Pool", '<input aria-label="Search" type="text">' + STATUS_SELECT)
    )
    scope = win(page, "Note Pool")

    assert refusal(guard, action, scope, locate(scope), value) == Refusal.WRONG_ELEMENT
    assert scope.locator("input").input_value() == ""
    assert scope.locator("select").input_value() == "Pending"


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: s.locator("label", has_text="Job 1"),
        lambda s: s.locator("div.row"),
    ],
    ids=["label", "row"],
)
def test_click_on_a_label_or_row_holding_a_hold_checkbox_is_refused(
    page, guard, locate
):
    page.set_content(
        window(
            "Hold Task: tsk_200001",
            '<div class="row"><label><input type="checkbox"> Job 1</label></div>'
            + button("Hold"),
        )
    )
    scope = win(page, "Hold Task: tsk_200001")

    refused = refusal(guard, "confirm_hold", scope, locate(scope))

    assert refused == Refusal.HOLD_CHECKBOX
    assert not scope.get_by_role("checkbox", name="Job 1", exact=True).is_checked()


def test_click_on_a_label_for_a_hold_checkbox_outside_it_is_refused(page, guard):
    # The label holds no checkbox, but a click on it still toggles one.
    page.set_content(
        window(
            "Hold Task: tsk_200001",
            '<label for="c">Job 1</label><input type="checkbox" id="c">'
            + button("Hold"),
        )
    )
    scope = win(page, "Hold Task: tsk_200001")
    label = scope.locator("label", has_text="Job 1")

    assert refusal(guard, "confirm_hold", scope, label) == Refusal.HOLD_CHECKBOX
    assert not scope.locator("#c").is_checked()


def test_failed_action_is_a_fixed_error_without_the_typed_value(page, guard):
    # Playwright's own message quotes the call: fill("<the password>").
    page.set_content(
        window(
            "Login",
            '<label for="p">Password</label><input id="p" type="password" disabled>',
        )
    )
    page.set_default_timeout(300)
    login = win(page, "Login")
    password = login.get_by_label("Password", exact=True)

    with pytest.raises(UnexpectedScreen) as caught:
        guard.act("login_password", login, password, PASSWORD)

    shown = "".join(traceback.format_exception(caught.value))
    assert PASSWORD not in shown
    assert caught.value.action == "login_password"
    assert guard.history == [("login_password", "failed")]


def test_page_error_while_vetting_is_a_fixed_error_without_page_text(browser, guard):
    # A scope found by a heading can quote an address; Playwright's message
    # quotes the locator.
    page = browser.new_page()
    scope = win(page, "pln_10001 B1 Homes 12 Sample Close")
    target = scope.get_by_role("button", name="Create New Task", exact=True)
    page.close()

    with pytest.raises(UnexpectedScreen) as caught:
        guard.vet("open_create_new_task", scope, target)

    assert "Sample" not in "".join(traceback.format_exception(caught.value))
    assert caught.value.action == "open_create_new_task"


# Joey, 28 Oct 2026: Enter runs the two project searches. PRESS allows only
# the key "Enter", only on those search boxes; everything else is refused.

PRESS_PAGE = (
    "<section><h2>Projects</h2>"
    "<input aria-label='Search...' "
    "onkeydown=\"if (event.key === 'Enter') this.dataset.entered = 'yes'\">"
    "<input aria-label='Search/filter'>"
    "<input aria-label='Note'><button>Search</button></section>"
)


@pytest.mark.parametrize(
    ("action", "name"),
    [("submit_project_search", "Search..."), ("submit_link_search", "Search/filter")],
)
def test_enter_is_allowed_on_its_search_box(page, guard, action, name):
    page.set_content(PRESS_PAGE)
    box = page.get_by_role("textbox", name=name, exact=True)
    guard.act(action, page.locator("section"), box, "Enter")
    if name == "Search...":
        assert box.get_attribute("data-entered") == "yes"


@pytest.mark.parametrize("key", ["Tab", "a", "Control+Enter", "enter", "", None])
def test_any_other_key_is_refused(page, guard, key):
    page.set_content(PRESS_PAGE)
    box = page.get_by_role("textbox", name="Search...", exact=True)
    assert refusal(
        guard, "submit_project_search", page.locator("section"), box, key
    ) == (Refusal.VALUE_MISMATCH)
    assert box.get_attribute("data-entered") is None


@pytest.mark.parametrize(
    ("action", "locate"),
    [
        ("submit_project_search", lambda p: p.get_by_role("textbox", name="Note")),
        (
            "submit_project_search",
            lambda p: p.get_by_role("textbox", name="Search/filter"),
        ),
        ("submit_project_search", lambda p: p.get_by_role("button", name="Search")),
        ("submit_link_search", lambda p: p.get_by_role("textbox", name="Search...")),
    ],
)
def test_enter_on_any_other_target_is_refused(page, guard, action, locate):
    page.set_content(PRESS_PAGE)
    target = locate(page)
    assert refusal(guard, action, page.locator("section"), target, "Enter") == (
        Refusal.WRONG_ELEMENT
    )


def test_enter_is_only_for_the_press_actions(page, guard):
    page.set_content(PRESS_PAGE)
    box = page.get_by_role("textbox", name="Search...", exact=True)
    # A fill may type the text "Enter" (it presses no key): allowed, as before.
    verdict = guard.vet("search_project", page.locator("section"), box, "Enter")
    assert isinstance(verdict, Allowed)
    # Any non-press action given "Enter" as a key is refused.
    assert refusal(guard, "open_note", page.locator("section"), box, "Enter") == (
        Refusal.VALUE_MISMATCH
    )


# Joey, 28 Oct 2026: move_pointer_off_menu moves the pointer (hover with
# force, so the cover layer can't stop it) onto the list's status line below
# the header, and does nothing else: no click, no key, no value.

MOVE_PAGE = """
<style>#cover { position: fixed; inset: 0; z-index: 10; }</style>
<header><span>Welcome Agent</span></header>
<main>
  <ul><li onmouseover="this.dataset.hovered = 'yes'"
          onclick="this.dataset.clicked = 'yes'">Page 1 of 1(3 Items)</li></ul>
  <p>No record could be found.</p>
  <a href="#">Page 1 of 1(3 Items) link</a>
  <button>Refresh</button>
</main>
<div id="cover" onmouseover="this.dataset.hovered = 'yes'"></div>
"""


def test_move_lands_on_the_footer_under_a_cover_and_never_clicks(page, guard):
    page.set_content(MOVE_PAGE)
    footer = page.get_by_text(re.compile(r"^Page 1 of 1\(3 Items\)$"))
    guard.act("move_pointer_off_menu", page.locator("body"), footer)
    # The pointer reached the footer's spot: the cover on top of it, the
    # topmost element there, got the mouseover. Nothing was clicked.
    assert page.locator("#cover").get_attribute("data-hovered") == "yes"
    assert not clicked(footer)


def test_move_may_land_on_an_empty_lists_status_line(page, guard):
    page.set_content(MOVE_PAGE)
    status = page.get_by_text("No record could be found.", exact=True)
    verdict = guard.vet("move_pointer_off_menu", page.locator("body"), status)
    assert isinstance(verdict, Allowed)


def test_move_takes_no_value(page, guard):
    page.set_content(MOVE_PAGE)
    footer = page.get_by_text(re.compile(r"^Page 1 of 1\(3 Items\)$"))
    assert refusal(
        guard, "move_pointer_off_menu", page.locator("body"), footer, "x"
    ) == (Refusal.VALUE_MISMATCH)


@pytest.mark.parametrize(
    "locate",
    [
        lambda p: p.get_by_text("Welcome Agent", exact=True),
        lambda p: p.get_by_role("button", name="Refresh"),
        lambda p: p.get_by_role("link"),
    ],
)
def test_move_onto_anything_but_a_status_line_is_refused(page, guard, locate):
    page.set_content(MOVE_PAGE)
    assert refusal(
        guard, "move_pointer_off_menu", page.locator("body"), locate(page)
    ) == (Refusal.WRONG_ELEMENT)


def test_move_onto_a_status_line_holding_a_control_is_refused(page, guard):
    page.set_content(
        "<main><div>No record found.<button aria-label='x'></button></div>"
        "<div>Page 1 of 1(3 Items)<a href='#' aria-label='y'></a></div></main>"
    )
    for target in (
        page.get_by_text("No record found.", exact=True),
        page.get_by_text(re.compile(r"^Page 1 of 1\(3 Items\)$")),
    ):
        assert refusal(
            guard, "move_pointer_off_menu", page.locator("body"), target
        ) == (Refusal.WRONG_ELEMENT)


def test_move_may_land_on_the_projects_empty_list_line(page, guard):
    page.set_content("<main><p>No record found.</p></main>")
    status = page.get_by_text("No record found.", exact=True)
    verdict = guard.vet("move_pointer_off_menu", page.locator("body"), status)
    assert isinstance(verdict, Allowed)


# Task 4.2 (row 19): W2's read-only actions each act on their one target
# only: the details-row click on a table cell, the select only back to
# "-- Select Task --", and the project's Documents and Tasks buttons by
# exact name. Anything else is refused before the page is touched.

DETAIL_PAGE = """
<section><h2>pln_10001 B1 Homes Sample Lane, Sampleville WA 6000</h2>
  <select onchange="this.dataset.changed = 'yes'">
    <option selected>-- Select Task --</option>
    <option>(tsk_200002) [Compaction Test]</option>
  </select>
  <button onclick="this.dataset.clicked='yes'">Tasks</button>
  <button onclick="this.dataset.clicked='yes'">Documents</button>
  <button onclick="this.dataset.clicked='yes'">Notes</button>
  <table><tbody><tr>
    <td>Agent 1 (MySys Only)</td>
    <td onclick="this.dataset.clicked='yes'">Perth Scheduling</td>
  </tr></tbody></table>
</section>
"""


@pytest.mark.parametrize(
    ("action", "locate", "value"),
    [
        (
            "open_new_task_detail",
            lambda p: p.get_by_role("cell", name="Perth Scheduling", exact=True),
            None,
        ),
        ("back_to_project", lambda p: p.locator("select"), "-- Select Task --"),
        (
            "open_project_documents",
            lambda p: p.get_by_role("button", name="Documents", exact=True),
            None,
        ),
        (
            "open_project_tasks",
            lambda p: p.get_by_role("button", name="Tasks", exact=True),
            None,
        ),
    ],
    ids=["details-cell", "select-back", "documents", "tasks"],
)
def test_w2_actions_are_allowed_on_their_target(page, guard, action, locate, value):
    page.set_content(DETAIL_PAGE)
    verdict = guard.vet(action, page.locator("section"), locate(page), value)
    assert isinstance(verdict, Allowed)


@pytest.mark.parametrize(
    ("action", "locate", "value", "reason"),
    [
        # The details-row click is a cell, never a button, link or row.
        (
            "open_new_task_detail",
            lambda p: p.get_by_role("button", name="Notes", exact=True),
            None,
            Refusal.WRONG_ELEMENT,
        ),
        (
            "open_new_task_detail",
            lambda p: p.get_by_role("row"),
            None,
            Refusal.WRONG_ELEMENT,
        ),
        # The select only goes back to the project, never to a task.
        (
            "back_to_project",
            lambda p: p.locator("select"),
            "(tsk_200002) [Compaction Test]",
            Refusal.VALUE_MISMATCH,
        ),
        # The project's Documents and Tasks buttons by exact name only.
        (
            "open_project_documents",
            lambda p: p.get_by_role("button", name="Notes", exact=True),
            None,
            Refusal.WRONG_ELEMENT,
        ),
        (
            "open_project_documents",
            lambda p: p.get_by_role("cell", name="Perth Scheduling", exact=True),
            None,
            Refusal.WRONG_ELEMENT,
        ),
        (
            "open_project_tasks",
            lambda p: p.get_by_role("button", name="Documents", exact=True),
            None,
            Refusal.WRONG_ELEMENT,
        ),
    ],
    ids=[
        "detail-on-button",
        "detail-on-row",
        "select-to-a-task",
        "documents-on-notes",
        "documents-on-cell",
        "tasks-on-documents",
    ],
)
def test_w2_actions_on_any_other_target_are_refused_without_acting(
    page, guard, action, locate, value, reason
):
    page.set_content(DETAIL_PAGE)
    target = locate(page)
    assert refusal(guard, action, page.locator("section"), target, value) == reason
    assert page.locator("[data-clicked], [data-changed]").count() == 0


# Agent 3's peek (Joey, 14 Dec 2026): the task view's "Stage Table" tab
# button, read only; never another tab button of the task view.

TASK_VIEW_PAGE = """
<section><h3>TSK_300002 PLN_20001 Fake Company Lot 1 Fake Street</h3>
  <select><option>-- Select Task --</option>
    <option selected>(tsk_300002) [Residential Analysis]</option></select>
  <button onclick="this.dataset.clicked='yes'">Certify Form</button>
  <button onclick="this.dataset.clicked='yes'">Stage Table</button>
  <button onclick="this.dataset.clicked='yes'">Communication</button>
  <button onclick="this.dataset.clicked='yes'">Documents</button>
  <table><tbody><tr>
    <td onclick="this.dataset.clicked='yes'">Stage Table</td>
  </tr></tbody></table>
</section>
"""


def test_open_stage_table_clicks_the_stage_table_button(page, guard):
    page.set_content(TASK_VIEW_PAGE)
    target = page.get_by_role("button", name="Stage Table", exact=True)

    guard.act("open_stage_table", page.locator("section"), target)

    assert clicked(target)
    assert guard.history == [("open_stage_table", "done")]


@pytest.mark.parametrize(
    "locate",
    [
        lambda p: p.get_by_role("button", name="Certify Form", exact=True),
        lambda p: p.get_by_role("button", name="Documents", exact=True),
        lambda p: p.get_by_role("cell", name="Stage Table", exact=True),
    ],
    ids=["certify-form", "documents", "a-cell-reading-stage-table"],
)
def test_open_stage_table_on_anything_but_its_button_is_refused(page, guard, locate):
    page.set_content(TASK_VIEW_PAGE)

    assert (
        refusal(guard, "open_stage_table", page.locator("section"), locate(page))
        == Refusal.WRONG_ELEMENT
    )
    assert page.locator("[data-clicked]").count() == 0


# The hold made again (Joey, 16 Dec 2026): the project window's Log tab, read
# only. Pinned to the one button named exactly "Log" (row 07).

PROJECT_TABS_PAGE = """
<section><h3>pln_10001 B1 Homes</h3>
  <button onclick="this.dataset.clicked='yes'">Tasks</button>
  <button onclick="this.dataset.clicked='yes'">Log</button>
  <button onclick="this.dataset.clicked='yes'">Log out</button>
  <button onclick="this.dataset.clicked='yes'">Documents</button>
  <a href="#" onclick="this.dataset.clicked='yes'">Log</a>
  <table><tr><td onclick="this.dataset.clicked='yes'">Log</td></tr></table>
</section>
"""


def test_open_project_log_clicks_the_log_button(page, guard):
    page.set_content(PROJECT_TABS_PAGE)
    target = page.get_by_role("button", name="Log", exact=True)

    guard.act("open_project_log", page.locator("section"), target)

    assert clicked(target)
    assert guard.history == [("open_project_log", "done")]


@pytest.mark.parametrize(
    "locate",
    [
        lambda p: p.get_by_role("button", name="Tasks", exact=True),
        lambda p: p.get_by_role("button", name="Documents", exact=True),
        lambda p: p.get_by_role("button", name="Log out", exact=True),
        lambda p: p.get_by_role("link", name="Log", exact=True),
        lambda p: p.get_by_role("cell", name="Log", exact=True),
    ],
    ids=["tasks", "documents", "log-out", "a-link-reading-log", "a-cell-reading-log"],
)
def test_open_project_log_on_anything_but_its_button_is_refused(page, guard, locate):
    page.set_content(PROJECT_TABS_PAGE)

    assert (
        refusal(guard, "open_project_log", page.locator("section"), locate(page))
        == Refusal.WRONG_ELEMENT
    )
    assert page.locator("[data-clicked]").count() == 0


# Task 4.4 (row 20): W4's select in Choose Project is the result's pln cell
# only, never the row (its name holds the Site Address), a link or a button
# (Joey, 4 Nov 2026).

CHOOSE_PAGE = """
<section><h3>Choose Project</h3>
  <table><tbody><tr onclick="this.dataset.clicked='yes'">
    <td onclick="this.dataset.clicked='yes'">pln_10001</td>
    <td><a href="#" onclick="this.dataset.clicked='yes'">pln_10002</a></td>
    <td><button onclick="this.dataset.clicked='yes'">pln_10003</button></td>
    <td>Sample Lane Sampleville</td>
  </tr></tbody></table>
</section>
"""


def test_link_select_is_allowed_on_the_pln_cell(page, guard):
    page.set_content(CHOOSE_PAGE)
    cell = page.get_by_role("cell", name="pln_10001", exact=True)
    verdict = guard.vet("link_select_project", page.locator("section"), cell)
    assert isinstance(verdict, Allowed)


@pytest.mark.parametrize(
    "locate",
    [
        lambda p: p.get_by_role("row"),
        lambda p: p.get_by_role("link", name="pln_10002", exact=True),
        lambda p: p.get_by_role("button", name="pln_10003", exact=True),
    ],
    ids=["row", "link", "button"],
)
def test_link_select_on_anything_but_a_cell_is_refused_without_acting(
    page, guard, locate
):
    page.set_content(CHOOSE_PAGE)
    scope = page.locator("section")
    assert refusal(guard, "link_select_project", scope, locate(page)) == (
        Refusal.WRONG_ELEMENT
    )
    assert page.locator("[data-clicked]").count() == 0


# Issue 289 (live B1, 8 Dec 2026, W4): Playwright finds the element, then
# reads its ARIA snapshot in a second step; a results table that re-renders
# in between gives "" (the old cell is gone), which the guard refused as
# NAME_UNREADABLE. A fake page can't time that gap, so these tests fake the
# snapshot read: "" while the cell settles, then Playwright's own read.


def snapshot_reads(monkeypatch, first: list[str], *, then_page: str | None = None):
    """Locator.aria_snapshot returns each of `first`, then the real read;
    `then_page` replaces the page right after the first read. Returns the
    list of every read's result."""
    real = Locator.aria_snapshot
    queued = list(first)
    reads: list[str] = []

    def fake(self: Locator, **kwargs) -> str:
        if queued:
            snapshot = queued.pop(0)
            if then_page is not None and not reads:
                self.page.set_content(then_page)
        else:
            snapshot = real(self, **kwargs)
        reads.append(snapshot)
        return snapshot

    monkeypatch.setattr(Locator, "aria_snapshot", fake)
    return reads


def test_link_select_reads_the_cell_again_after_an_empty_snapshot(
    page, guard, monkeypatch
):
    page.set_content(CHOOSE_PAGE)
    cell = page.get_by_role("cell", name="pln_10001", exact=True)
    reads = snapshot_reads(monkeypatch, [""])

    guard.act("link_select_project", page.locator("section"), cell)

    assert clicked(cell)
    assert reads == ["", '- cell "pln_10001"']
    assert guard.history == [("link_select_project", "done")]


def test_a_snapshot_that_stays_empty_is_refused_after_three_reads(
    page, guard, monkeypatch
):
    page.set_content(CHOOSE_PAGE)
    cell = page.get_by_role("cell", name="pln_10001", exact=True)
    reads = snapshot_reads(monkeypatch, ["", "", "", ""])

    assert refusal(guard, "link_select_project", page.locator("section"), cell) == (
        Refusal.NAME_UNREADABLE
    )
    assert reads == ["", "", ""]
    assert page.locator("[data-clicked]").count() == 0


@pytest.mark.parametrize(
    "snapshot",
    [" ", "\n", "- 'cell \"pln_10001: x\"'", 'cell "pln_10001"'],
    ids=["space", "newline", "quoted-key", "no-dash"],
)
def test_a_snapshot_that_is_not_empty_but_unreadable_is_refused_at_once(
    page, guard, monkeypatch, snapshot
):
    page.set_content(CHOOSE_PAGE)
    cell = page.get_by_role("cell", name="pln_10001", exact=True)
    reads = snapshot_reads(monkeypatch, [snapshot])

    assert refusal(guard, "link_select_project", page.locator("section"), cell) == (
        Refusal.NAME_UNREADABLE
    )
    assert reads == [snapshot]
    assert page.locator("[data-clicked]").count() == 0


def test_the_read_after_an_empty_snapshot_runs_every_check_again(
    page, guard, monkeypatch
):
    # While the first read was empty the table re-rendered with the pln
    # twice: the next read finds two cells and refuses, nothing clicked.
    twice = CHOOSE_PAGE.replace(
        "</tbody>", "<tr><td>pln_10001</td><td>Other Street</td></tr></tbody>"
    )
    page.set_content(CHOOSE_PAGE)
    cell = page.get_by_role("cell", name="pln_10001", exact=True)
    snapshot_reads(monkeypatch, [""], then_page=twice)

    assert refusal(guard, "link_select_project", page.locator("section"), cell) == (
        Refusal.TARGET_AMBIGUOUS
    )
    assert page.locator("[data-clicked]").count() == 0


# Live's stale-Note read (decisions, 10 Nov 2026, My Notes): the Project
# menu's "My Notes" item, by its exact text only, never another menu item.

MENU_PAGE = """
<ul><li><span>Project</span><div>
  <div onclick="this.dataset.clicked='yes'">Projects</div>
  <div onclick="this.dataset.clicked='yes'">My Notes</div>
  <div onclick="this.dataset.clicked='yes'">My Notes (old)</div>
  <div onclick="this.dataset.clicked='yes'">Note Pool</div>
</div></li></ul>
"""


def test_open_my_notes_is_allowed_on_the_my_notes_item(page, guard):
    page.set_content(MENU_PAGE)
    item = page.get_by_text("My Notes", exact=True)

    guard.act("open_my_notes", page.locator("li"), item)

    assert clicked(item)


@pytest.mark.parametrize("text", ["Note Pool", "Projects", "My Notes (old)"])
def test_open_my_notes_on_any_other_item_is_refused_without_acting(page, guard, text):
    page.set_content(MENU_PAGE)
    item = page.get_by_text(text, exact=True)

    assert refusal(guard, "open_my_notes", page.locator("li"), item) == (
        Refusal.WRONG_ELEMENT
    )
    assert page.locator("[data-clicked]").count() == 0


def test_set_user_filter_is_no_longer_allowed(page, guard):
    page.set_content(
        '<section><h2>Pool</h2><select name="filter_user_id">'
        "<option>All Users</option><option>Unassigned</option></select></section>"
    )
    scope = win(page, "Pool")
    assert refusal(
        guard, "set_user_filter", scope, scope.locator("select"), "Unassigned"
    ) == (Refusal.UNKNOWN_ACTION)


# --- Summit's Note Pool Source filter (task 9.6) ------------------------------
# SPEC -> Client 2 -> What is shared: one new action, the Note Pool panel's
# Source select (`filter_source`, screen-map rows 01 and 26), vetted as
# set_locked_filter is. The Note Pool panel has no heading: it is the panel
# holding button "New Note" and textbox "Search/filter" (screen-map).

NOTE_POOL_PANEL = (
    '<div id="user_note__1001">'
    + button("New Note")
    + '<input type="text" aria-label="Search/filter">'
    '<label for="src">Source</label><select id="src" name="filter_source">'
    "<option>All Sources</option><option>orders@example.test</option>"
    "<option>remove@example.test</option></select></div>"
)
NOTE_WINDOW_SOURCE = window(
    "Note 300001",
    '<select name="filter_source"><option>All Sources</option>'
    "<option>orders@example.test</option></select>",
)


def note_pool_panel(page: Page) -> Locator:
    return (
        page.locator("div")
        .filter(has=page.get_by_role("button", name="New Note", exact=True))
        .filter(has=page.get_by_role("textbox", name="Search/filter", exact=True))
    )


def test_source_filter_is_set_to_an_existing_option(page, guard):
    page.set_content(NOTE_POOL_PANEL)
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    guard.act("set_source_filter", scope, source, "orders@example.test")

    assert source.input_value() == "orders@example.test"


@pytest.mark.parametrize(
    "label, reason",
    [
        ("other@example.test", Refusal.OPTION_NOT_FOUND),
        ("orders@example", Refusal.OPTION_NOT_FOUND),  # part of a label
        ("remove@example.test", Refusal.DENYLISTED),  # the chosen label
    ],
)
def test_source_filter_refuses_a_missing_or_denylisted_option(
    page, guard, label, reason
):
    page.set_content(NOTE_POOL_PANEL)
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    assert refusal(guard, "set_source_filter", scope, source, label) == reason
    assert source.input_value() == "All Sources"


def test_source_filter_outside_the_note_pool_panel_is_refused(page, guard):
    page.set_content(NOTE_POOL_PANEL + NOTE_WINDOW_SOURCE)
    scope = note_pool_panel(page)
    outside = win(page, "Note 300001").locator('select[name="filter_source"]')

    refused = refusal(guard, "set_source_filter", scope, outside, "orders@example.test")

    assert refused == Refusal.TARGET_OUTSIDE_SCOPE
    assert outside.input_value() == "All Sources"
    assert scope.locator("select").input_value() == "All Sources"


# --- Opening the Source select (live S.2, 27 Nov 2026) --------------------------
# Live's Source select holds only "All Sources" until it is opened; opening
# it loads the mailboxes (Joey's DevTools checks, 27 Nov 2026). The one CLICK
# the guard allows on a select: open_source_filter, on the Note Pool panel's
# `filter_source` select only. Fake values.

LAZY_SOURCE = (
    "<script>const s=document.querySelector('select[name=filter_source]');"
    "s.addEventListener('mousedown',()=>{const o=document.createElement('option');"
    "o.text='orders@example.test';s.add(o);},{once:true});</script>"
)
LAZY_PANEL = (
    '<div id="user_note__1002">'
    + button("New Note")
    + '<input type="text" aria-label="Search/filter">'
    '<label>Source<select name="filter_source"><option>All Sources</option>'
    "</select></label>"
    '<label>Status<select name="filter_status"><option>All Status</option>'
    "<option selected>Pending</option></select></label></div>"
)


def test_open_source_filter_clicks_the_source_select_and_its_options_load(page, guard):
    page.set_content(LAZY_PANEL + LAZY_SOURCE)
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    guard.act("open_source_filter", scope, source)

    assert guard.history == [("open_source_filter", "done")]
    assert source.locator("option").all_text_contents() == [
        "All Sources",
        "orders@example.test",
    ]
    assert source.input_value() == "All Sources"  # opened, nothing chosen


@pytest.mark.parametrize(
    "target",
    [
        'select[name="filter_status"]',  # another select in the panel
        "button",  # not a select
        "input",
    ],
)
def test_open_source_filter_on_anything_but_the_source_select_is_refused(
    page, guard, target
):
    page.set_content(LAZY_PANEL)
    scope = note_pool_panel(page)

    refused = refusal(guard, "open_source_filter", scope, scope.locator(target))

    assert refused == Refusal.WRONG_ELEMENT


def test_any_other_click_on_the_source_select_is_still_refused(page, guard):
    page.set_content(LAZY_PANEL)
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    assert refusal(guard, "open_pool", scope, source) == Refusal.WRONG_ELEMENT


def test_open_source_filter_outside_the_note_pool_panel_is_refused(page, guard):
    page.set_content(LAZY_PANEL + NOTE_WINDOW_SOURCE)
    scope = note_pool_panel(page)
    outside = win(page, "Note 300001").locator('select[name="filter_source"]')

    refused = refusal(guard, "open_source_filter", scope, outside)

    assert refused == Refusal.TARGET_OUTSIDE_SCOPE


def test_open_source_filter_on_a_hidden_source_select_is_refused(page, guard):
    page.set_content(
        LAZY_PANEL.replace('name="filter_source"', 'name="filter_source" hidden')
    )
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    assert refusal(guard, "open_source_filter", scope, source) == (
        Refusal.TARGET_NOT_FOUND
    )


def test_open_source_filter_takes_no_value(page, guard):
    page.set_content(LAZY_PANEL)
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    refused = refusal(guard, "open_source_filter", scope, source, "All Sources")

    assert refused == Refusal.VALUE_MISMATCH


def test_the_only_select_opener_is_the_source_select():
    # Any widening (another action, another select) fails here.
    assert SELECT_OPENERS == {"open_source_filter": "filter_source"}


@pytest.mark.parametrize(
    "attrs",
    ['aria-label="Close sources"', 'title="Remove source"'],
)
def test_open_source_filter_on_a_denylisted_source_select_is_refused(
    page, guard, attrs
):
    page.set_content(
        LAZY_PANEL.replace('name="filter_source"', f'name="filter_source" {attrs}')
    )
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    assert refusal(guard, "open_source_filter", scope, source) == Refusal.DENYLISTED


def test_open_source_filter_ignores_a_denylisted_word_in_an_option(page, guard):
    # The opener chooses no option, so the options' texts are not its own.
    page.set_content(
        LAZY_PANEL.replace(
            "<option>All Sources</option>",
            "<option>All Sources</option><option>close-out@example.test</option>",
        )
    )
    scope = note_pool_panel(page)
    source = scope.locator('select[name="filter_source"]')

    guard.act("open_source_filter", scope, source)

    assert guard.history == [("open_source_filter", "done")]


# --- The Assignee block's Unlink (Summit's `---` return; Joey, 27 Nov 2026) ----
# The one Unlink the guard allows: `unlink_assignee`, on the visible button
# bound exactly to `click: unlinkUser, disable: !can_assign_note()`, text
# "Unlink", in the block of the Note window's one "Assignee:" label (the
# "Current Assignee Section", screen-map row 30), the one such binding in the
# window. The project's Unlink, `unlinkPool`, Change Project, Discard and a
# plain "Unlink" stay refused. Fake values; bindings other than unlinkUser
# and unlinkPool are made up.

USER_BINDING = "click: unlinkUser, disable: !can_assign_note()"
POOL_BINDING = "click: unlinkPool, disable: !can_assign_note()"


def unlink_button(binding: str, attrs: str = "", text: str = "Unlink") -> str:
    return (
        f'<button class="btn btn-danger btn-mini pull-right" data-bind="{binding}" '
        f"{attrs} onclick=\"this.dataset.clicked='yes'\">{text}</button>"
    )


def assignee_block(button_html: str, who: str = "Fake Agent (Fake Homes)") -> str:
    return (
        '<div class="well well-small"><!-- Current Assignee Section -->'
        f"<strong>Assignee:</strong> <span>{who}</span> {button_html}</div>"
    )


PROJECT_BLOCK = (
    "<div><strong>Project:</strong> "
    + button("pln_123456")
    + button("Change Project", 'data-bind="click: changeProject"')
    + button("Unlink", 'id="project-unlink" data-bind="click: unlinkProject"')
    + "</div>"
)
STATUS_BLOCK = (
    '<div role="group" aria-label="Status buttons">'
    + button("Pending", "disabled")
    + button("Solved")
    + button("Discard")
    + "</div>"
)


def unlink_note(assignee_html: str | None = None, extra: str = "") -> str:
    if assignee_html is None:
        assignee_html = assignee_block(unlink_button(USER_BINDING))
    return window(
        "Note 300001",
        assignee_html + PROJECT_BLOCK + STATUS_BLOCK + button("Assign") + extra,
    )


def note_scope(page: Page) -> Locator:
    return win(page, "Note 300001")


def user_unlink(scope: Locator) -> Locator:
    return scope.locator(f'button[data-bind="{USER_BINDING}"]')


def test_unlink_assignee_clicks_the_assignee_block_s_user_unlink(page, guard):
    page.set_content(unlink_note())
    scope = note_scope(page)
    target = user_unlink(scope)

    guard.act("unlink_assignee", scope, target)

    assert clicked(target)
    assert guard.history == [("unlink_assignee", "done")]


def test_the_pinned_binding_and_the_one_spared_denylist_word():
    # Any widening (another binding, another action, another word) fails here.
    assert UNLINK_USER_BINDING == USER_BINDING
    assert DENYLIST_SPARED == {"unlink_assignee": "unlink"}


@pytest.mark.parametrize(
    "locate",
    [
        lambda s: s.locator("#project-unlink"),  # the project's Unlink
        lambda s: s.get_by_role("button", name="Change Project", exact=True),
        lambda s: s.get_by_role("button", name="Discard", exact=True),
        lambda s: s.get_by_role("button", name="Solved", exact=True),
        lambda s: s.get_by_role("button", name="Assign", exact=True),
        lambda s: s.get_by_role("button", name="pln_123456", exact=True),
    ],
    ids=["project-unlink", "change-project", "discard", "solved", "assign", "pln"],
)
def test_unlink_assignee_on_any_other_note_window_button_is_refused(
    page, guard, locate
):
    page.set_content(unlink_note())
    scope = note_scope(page)
    target = locate(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)
    assert not clicked(user_unlink(scope))


def test_unlink_assignee_on_the_assignee_name_is_refused(page, guard):
    page.set_content(unlink_note())
    scope = note_scope(page)
    target = scope.get_by_text("Fake Agent (Fake Homes)", exact=True)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(user_unlink(scope))


def test_unlink_assignee_on_a_pool_s_unlink_is_refused(page, guard):
    # A pool assignee's Unlink (`unlinkPool`): never pressed.
    page.set_content(unlink_note(assignee_block(unlink_button(POOL_BINDING))))
    scope = note_scope(page)
    target = scope.locator(f'button[data-bind="{POOL_BINDING}"]')

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


@pytest.mark.parametrize(
    "binding",
    [
        "click: unlinkUser",  # a part of the binding
        "click: unlinkUser,  disable: !can_assign_note()",  # spacing differs
        "click: UnlinkUser, disable: !can_assign_note()",  # case differs
        USER_BINDING + ", visible: true",  # more than the binding
    ],
)
def test_unlink_assignee_on_a_binding_that_is_not_exact_is_refused(
    page, guard, binding
):
    page.set_content(unlink_note(assignee_block(unlink_button(binding))))
    scope = note_scope(page)
    target = scope.locator(".well button")

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


@pytest.mark.parametrize("text", ["Unlink all", "Unlink Project", "Assign"])
def test_unlink_assignee_on_a_button_whose_text_is_not_unlink_is_refused(
    page, guard, text
):
    page.set_content(
        unlink_note(assignee_block(unlink_button(USER_BINDING, text=text)))
    )
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_unlink_assignee_outside_the_assignee_block_is_refused(page, guard):
    # The exact binding, but in another block: not the Assignee Unlink.
    page.set_content(
        unlink_note(
            "<div><strong>Assignee:</strong> <span>---</span></div>"
            "<div><strong>Owner:</strong> " + unlink_button(USER_BINDING) + "</div>"
        )
    )
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_unlink_assignee_with_no_assignee_label_is_refused(page, guard):
    page.set_content(
        unlink_note(
            '<div class="well"><strong>Assigned:</strong> '
            + unlink_button(USER_BINDING)
            + "</div>"
        )
    )
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_unlink_assignee_with_two_assignee_labels_is_refused(page, guard):
    page.set_content(
        unlink_note(extra="<div><strong>Assignee:</strong> <span>x</span></div>")
    )
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_unlink_assignee_with_a_second_user_unlink_in_the_window_is_refused(
    page, guard
):
    # A hidden copy too: the binding must be the only one in the window.
    page.set_content(
        unlink_note(extra=f"<div hidden>{unlink_button(USER_BINDING)}</div>")
    )
    scope = note_scope(page)
    target = scope.locator(f'.well button[data-bind="{USER_BINDING}"]')

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)


def test_unlink_assignee_in_another_window_is_refused(page, guard):
    page.set_content(
        unlink_note()
        + window(
            "Note 300002", assignee_block(unlink_button(USER_BINDING, 'id="other"'))
        )
    )
    scope = note_scope(page)
    outside = page.locator("#other")

    refused = refusal(guard, "unlink_assignee", scope, outside)

    assert refused == Refusal.TARGET_OUTSIDE_SCOPE
    assert not clicked(outside)


def test_unlink_assignee_on_a_hidden_button_is_refused(page, guard):
    page.set_content(unlink_note(assignee_block(unlink_button(USER_BINDING, "hidden"))))
    scope = note_scope(page)

    refused = refusal(guard, "unlink_assignee", scope, user_unlink(scope))

    assert refused == Refusal.TARGET_NOT_FOUND


def test_unlink_assignee_on_a_disabled_button_is_refused(page, guard):
    # `disable: !can_assign_note()`: a disabled Unlink is never clicked.
    page.set_content(
        unlink_note(assignee_block(unlink_button(USER_BINDING, "disabled")))
    )
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert guard.history == [("unlink_assignee", "WRONG_ELEMENT")]


def test_unlink_assignee_takes_no_value(page, guard):
    page.set_content(unlink_note())
    scope = note_scope(page)
    target = user_unlink(scope)

    refused = refusal(guard, "unlink_assignee", scope, target, "---")

    assert refused == Refusal.VALUE_MISMATCH
    assert not clicked(target)


@pytest.mark.parametrize("attrs", ['aria-label="Unlink and close"', 'title="Delete"'])
def test_unlink_assignee_still_refuses_every_other_denylisted_word(page, guard, attrs):
    # Only "unlink" is spared, and only for this action.
    page.set_content(unlink_note(assignee_block(unlink_button(USER_BINDING, attrs))))
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.DENYLISTED
    assert not clicked(target)


@pytest.mark.parametrize("action", ["assign_note", "mark_solved", "open_hold"])
def test_any_other_action_on_the_assignee_unlink_is_still_denylisted(
    page, guard, action
):
    page.set_content(unlink_note())
    scope = note_scope(page)
    target = user_unlink(scope)

    assert refusal(guard, action, scope, target) == Refusal.DENYLISTED
    assert not clicked(target)


def test_a_plain_unlink_elsewhere_is_still_refused(page, guard):
    page.set_content(window("Note 300001", button("Unlink")))
    scope = note_scope(page)
    target = scope.get_by_role("button", name="Unlink", exact=True)

    assert refusal(guard, "assign_note", scope, target) == Refusal.DENYLISTED
    assert refusal(guard, "unlink_assignee", scope, target) == Refusal.WRONG_ELEMENT
    assert not clicked(target)
