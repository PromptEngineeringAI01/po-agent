"""The action guard: the only code that acts on a MySys page (task 1.4).

Every click, fill, tick, select, upload, key press (Enter on two search
boxes) or pointer move (onto a list status line) is a named action on the
allowlist, on exactly one visible element inside one visible window (the
scope), and is refused if the element's own name or text hits the denylist
(docs/specs/spec.md §5; SPEC.md -> MySys screen rules -> Guard additions).

`vet()` resolves the element and decides; it only reads the page. `act()`
calls `vet()`, raises `GuardRefusal` before any page interaction, and acts on
the element `vet()` resolved, never a second lookup (D3). scripts/guard_check.py
fails the build on a page action anywhere but in `act()`.

Refusal reasons and error details are fixed strings, never page text: a
denylisted name can be an address ("... Close"). Typed values (the password)
are never stored or logged. A Playwright error becomes a fixed
`UnexpectedScreen` without its message, which quotes the call (`fill("<the
password>")`) and the locator (a heading can hold an address).
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import cast

from playwright.sync_api import ElementHandle, FilePayload, Locator, Page
from playwright.sync_api import Error as PlaywrightError

from po_agent.core.errors import GuardRefusal, UnexpectedScreen


class Kind(StrEnum):
    CLICK = "click"
    FILL = "fill"
    CHECK = "check"
    UNCHECK = "uncheck"
    SELECT = "select"
    UPLOAD = "upload"
    # Only the key Enter, only on the search boxes in PRESS_TARGETS
    # (Joey, decisions 28 Oct 2026).
    PRESS = "press"
    # Moves the pointer onto one list status line; no click, no key
    # (Joey, decisions 28 Oct 2026).
    MOVE = "move"


# docs/specs/spec.md §5, SPEC -> Guard additions, tasks/plan.md Open question 3.
ALLOWLIST: dict[str, Kind] = {
    # Log in and module navigation
    "login_username": Kind.FILL,
    "login_password": Kind.FILL,
    "login_submit": Kind.CLICK,
    "open_project_tab": Kind.CLICK,
    "open_note_pool": Kind.CLICK,
    "open_projects_subtab": Kind.CLICK,
    # Live's stale-Note read: the agent's own My Notes tab, read only
    # (decisions, 10 Nov 2026, My Notes). Pinned to its text (TEXT_TARGETS).
    "open_my_notes": Kind.CLICK,
    # The pointer off the header after a Project menu choice: while it stays
    # there, the page takes no click below the header (decisions, 28 Oct).
    "move_pointer_off_menu": Kind.MOVE,
    # Note Pool
    "open_pool": Kind.CLICK,
    "set_pool_filter": Kind.SELECT,
    "set_locked_filter": Kind.SELECT,
    # Summit's Source filter, `filter_source` (SPEC -> Client 2, task 9.6).
    "set_source_filter": Kind.SELECT,
    # Live's Source select loads its options only when opened (decisions,
    # 27 Nov 2026, Source options load on open): pinned in SELECT_OPENERS.
    "open_source_filter": Kind.CLICK,
    "search_note_pool": Kind.FILL,
    "refresh_note_pool": Kind.CLICK,  # row 27 (decisions, 25 Oct 2026)
    "open_note": Kind.CLICK,
    # Note window
    "select_note_user": Kind.SELECT,
    "select_note_pool": Kind.SELECT,
    "assign_note": Kind.CLICK,
    # Summit's `---` return: the Assignee block's user Unlink, pinned below
    # (Joey, decisions 27 Nov 2026; CLAUDE.md Must never #2).
    "unlink_assignee": Kind.CLICK,
    "download_attachment": Kind.CLICK,
    "untick_send_email_notification": Kind.UNCHECK,
    "link_to_project": Kind.CLICK,
    "link_search_project": Kind.FILL,
    "submit_link_search": Kind.PRESS,  # Enter runs it (28 Oct 2026)
    "link_select_project": Kind.CLICK,
    "mark_solved": Kind.CLICK,
    # Projects and Create New Task
    "search_project": Kind.FILL,
    "submit_project_search": Kind.PRESS,  # Enter runs it (28 Oct 2026)
    "open_project": Kind.CLICK,
    "open_create_new_task": Kind.CLICK,
    "set_creator": Kind.SELECT,
    "tick_compaction_test": Kind.CHECK,
    # Agent 2's Base Cut Inspection (Joey, 17 Dec 2026): pinned below.
    "tick_base_cut_inspection": Kind.CHECK,
    "set_po_number": Kind.FILL,
    "upload_document": Kind.UPLOAD,
    "set_task_note": Kind.FILL,
    "submit_task": Kind.CLICK,
    # Hold
    "open_hold": Kind.CLICK,
    "set_hold_note": Kind.FILL,
    "confirm_hold": Kind.CLICK,
    # Task detail (read-only screen)
    "search_task": Kind.FILL,
    "open_task_detail": Kind.CLICK,
    # W2's read-back (row 19, task 4.2): each pinned to its one target below.
    "open_new_task_detail": Kind.CLICK,
    "back_to_project": Kind.SELECT,
    "open_project_documents": Kind.CLICK,
    "open_project_tasks": Kind.CLICK,
    # B1's lost hold (Joey, 16 Dec 2026): the project's Log tab, read for an
    # Un-Hold before the task is held again; pinned below.
    "open_project_log": Kind.CLICK,
    # Agent 3's Variation and stage owner (task 10.1; SPEC -> Agent 3 ->
    # Guard additions; screen-map rows 35-39), each pinned below.
    "open_variation_form": Kind.CLICK,
    "set_variation_po_number": Kind.FILL,
    "upload_variation_client_document": Kind.UPLOAD,
    "set_variation_note": Kind.FILL,
    "submit_variation": Kind.CLICK,
    "open_variation_detail": Kind.CLICK,
    "open_stage_owner": Kind.CLICK,  # its value: the owner it shows
    "select_stage_owner": Kind.SELECT,
    # A new Base Cut Inspection's owner pool (Joey, 17 Dec 2026).
    "select_stage_owner_pool": Kind.SELECT,
    "submit_stage_owner": Kind.CLICK,
    # Agent 3's peek (Joey, 14 Dec 2026; row 19): a target task's Stage Table
    # tab, read for its Certify Analysis person; pinned below.
    "open_stage_table": Kind.CLICK,
}

# Matched lowercased, as substrings: "cancel" also catches "Undo Cancellation",
# "close" every window Close, the PDF's remove cell and Task Client's clear,
# "complete" the Active Stage's Complete and the pool "Completed Layout" (Joey,
# decisions 1 Dec 2026, Agent 3 guard).
DENYLIST = (
    "discard",
    "unlink",
    "cancel",
    "un-hold",
    "change project",
    "unassign",
    "remove",
    "delete",
    "close",
    "complete",
)
# The one denylisted word an action may carry, after its pins (UNLINK_*).
DENYLIST_SPARED = {"unlink_assignee": "unlink"}
# `open_stage_owner`, after its pins (STAGE_OWNER_*), on an owner reading
# exactly one of these, the caller's value: a new stage's owner, "Unassigned"
# (screen-map rows 19, 38; Joey, decisions 3 Dec 2026, Agent 3 guard: stage
# owner and sub-row arrow) or the pool "Completed Layout" (live V.4;
# decisions 3 Dec 2026, Agent 3 V.4: V2 read-back and the stage owner). Only
# that whole phrase leaves the element's texts before the denylist check, so
# "Unassign", "Complete" or any other denylisted word still refuses it.
STAGE_OWNER_UNASSIGNED = "Unassigned"
STAGE_OWNER_COMPLETED_LAYOUT = "Completed Layout"
STAGE_OWNER_DEFAULTS = (STAGE_OWNER_UNASSIGNED, STAGE_OWNER_COMPLETED_LAYOUT)
# Attributes that can carry an element's name besides its accessible name.
NAME_ATTRIBUTES = ("aria-label", "title", "value", "alt")
HOLD_HEADING = re.compile(r"^Hold Task\b")
# First line of an ARIA snapshot: `- button "Assign"`, `- text: Close`.
# https://playwright.dev/python/docs/aria-snapshots
SNAPSHOT_HEAD = re.compile(r'- ([a-z]+)(?: "((?:[^"\\]|\\.)*)")?')
# Playwright finds the element, then reads its ARIA snapshot in a second
# step: an element that re-renders in between reads "" (live B1 W4, 8 Dec
# 2026, issue 289: Choose Project's results). Only that exact "" sends vet()
# back to its start, every check again, at most SNAPSHOT_READS reads,
# SNAPSHOT_SETTLE_MS apart; still "", or any other unreadable snapshot:
# NAME_UNREADABLE (decisions, 8 Dec 2026).
SNAPSHOT_READS = 3
SNAPSHOT_SETTLE_MS = 250
HANDLE_TIMEOUT_MS = 2000


class Refusal(StrEnum):
    UNKNOWN_ACTION = "UNKNOWN_ACTION"
    VALUE_MISMATCH = "VALUE_MISMATCH"
    SCOPE_NOT_FOUND = "SCOPE_NOT_FOUND"
    SCOPE_AMBIGUOUS = "SCOPE_AMBIGUOUS"
    TARGET_NOT_FOUND = "TARGET_NOT_FOUND"
    TARGET_AMBIGUOUS = "TARGET_AMBIGUOUS"
    TARGET_OUTSIDE_SCOPE = "TARGET_OUTSIDE_SCOPE"
    WRONG_ELEMENT = "WRONG_ELEMENT"
    NAME_UNREADABLE = "NAME_UNREADABLE"
    DENYLISTED = "DENYLISTED"
    PENDING_BUTTON = "PENDING_BUTTON"
    HOLD_CHECKBOX = "HOLD_CHECKBOX"
    OPTION_NOT_FOUND = "OPTION_NOT_FOUND"
    WRONG_SCOPE = "WRONG_SCOPE"


class _SnapshotEmpty(Exception):
    """_vet() read an element's ARIA snapshot as "": vet() reads again."""


@dataclass(frozen=True)
class Allowed:
    # repr=False: a handle's preview can show page text.
    element: ElementHandle = field(repr=False)


@dataclass(frozen=True)
class Refused:
    reason: Refusal


Value = str | FilePayload | None


# A PRESS action's one target: a textbox with exactly this accessible name.
PRESS_TARGETS = {
    "submit_project_search": "Search...",  # the Projects panel's search
    "submit_link_search": "Search/filter",  # Choose Project's search
}
PRESS_KEY = "Enter"
# W2's read-only clicks (row 19) and W4's select (row 20): the role, and the
# exact name (None: any), of the one kind of element each may click or tick.
CLICK_TARGETS: dict[str, tuple[str, str | None]] = {
    "open_new_task_detail": ("cell", None),  # a cell of the details row
    "open_project_documents": ("button", "Documents"),
    "open_project_tasks": ("button", "Tasks"),
    "open_project_log": ("button", "Log"),
    # W4's select (row 20): the result's pln cell, never its row (whose name
    # holds the Site Address), a link or a button (Joey, 4 Nov 2026).
    "link_select_project": ("cell", None),
    # Agent 3 (rows 35-39): a named task header's Variation (its cell is
    # checked too: VARIATION_HEADER), the form's and the dialog's Submit, and
    # a cell of a Variation's own details row (VARIATION_SUBROW).
    "open_variation_form": ("button", "Variation"),
    "submit_variation": ("button", "Submit"),
    "open_variation_detail": ("cell", None),
    "submit_stage_owner": ("button", "Submit"),
    "open_stage_table": ("button", "Stage Table"),
    # Create New Task's own checkbox for the task (row 08).
    "tick_base_cut_inspection": ("checkbox", "- Base Cut Inspection"),
}
# A CLICK action whose one target's whole text (whitespace collapsed) is
# exactly this: a Project menu item has no role or name of its own.
TEXT_TARGETS = {"open_my_notes": "My Notes", "open_variation_form": "Variation"}
# `open_variation_form`'s button sits in the header cell of a top-level task
# with one of SPEC's two names: "(tsk_200001) | Residential Analysis", then
# only its buttons (row 35). Never a Variation sub-row "(tsk_200101
# Variation)", a named test-site header or any other task.
VARIATION_ACTION = "open_variation_form"
VARIATION_HEADER = re.compile(
    r"\(tsk_[0-9]+\) \| (?:Residential Analysis|Site Classification & Footing Details)"
)
# `open_variation_detail`'s cell is in the row right under a Variation
# sub-row's header, whose first cell starts "(tsk_200101 Variation)" (after
# live's "↳ " text, row 35, and its "Variation" badge): never the Notes
# table, a task's details or a header.
VARIATION_DETAIL_ACTION = "open_variation_detail"
VARIATION_SUBROW = re.compile(r"(?:↳ ?)?(?:Variation )?\(tsk_[0-9]+ Variation\)")
# The window an action may act in: exactly one visible heading matching this
# inside the scope (the New Variation form, row 36; the Assign Stage Owner
# dialog, row 39).
NEW_VARIATION_HEADING = re.compile(r"^New Variation$")
ASSIGN_STAGE_HEADING = re.compile(r"^Assign Stage Owner for Stage: ")
SCOPE_HEADINGS = {
    "set_variation_po_number": NEW_VARIATION_HEADING,
    "upload_variation_client_document": NEW_VARIATION_HEADING,
    "set_variation_note": NEW_VARIATION_HEADING,
    "submit_variation": NEW_VARIATION_HEADING,
    "select_stage_owner": ASSIGN_STAGE_HEADING,
    "select_stage_owner_pool": ASSIGN_STAGE_HEADING,
    "submit_stage_owner": ASSIGN_STAGE_HEADING,
}
# A field action's one target: the only `control` (CSS) in the window's one
# innermost block holding the exact label text and such a control, as the
# driver's label_block finds it (rows 09, 36, 39). Client Documents, never PO
# Documents; on live its file input is Fine Uploader's, opacity 0 inside the
# visible Upload button, which Playwright counts as visible (flag 6). The
# stage owner's user select, never the Pool select (`--- Select Pool ---`),
# which is `select_stage_owner_pool`'s only target.
STAGE_USER_PLACEHOLDER = "--- Select User ---"
STAGE_POOL_PLACEHOLDER = "--- Select Pool ---"
LABEL_TARGETS = {
    "set_variation_po_number": ("PO Number", "input"),
    "upload_variation_client_document": ("Client Documents", 'input[type="file"]'),
    "set_variation_note": ("Note", "textarea"),
    "select_stage_owner": (
        "Assign Stage to",
        f'select:has(option:text-is("{STAGE_USER_PLACEHOLDER}"))',
    ),
    "select_stage_owner_pool": (
        "Assign Stage to",
        f'select:has(option:text-is("{STAGE_POOL_PLACEHOLDER}"))',
    ),
}
# A SELECT action that may never choose this option: the placeholder would
# leave the stage with no owner on Submit (10.1 review).
SELECT_NEVER = {
    "select_stage_owner": STAGE_USER_PLACEHOLDER,
    "select_stage_owner_pool": STAGE_POOL_PLACEHOLDER,
}
# `open_stage_owner` (row 38; Joey's DevTools look, 1 Dec 2026): a span bound
# exactly to this, whose text is exactly the owner the caller read (its
# value), the only element so bound in the one innermost block holding the
# window's one visible "Active Stage" heading. Never the due date or Complete.
STAGE_OWNER_ACTION = "open_stage_owner"
STAGE_OWNER_BINDING = (
    "attr: { title: task.owner_display_name }, style: { color: "
    "task.has_allocation_pool ? '#007bff' : '' }, click: $root.assignTask, "
    "clickBubble: false"
)
ACTIVE_STAGE_HEADING = "Active Stage"
# The only CLICKs allowed on a select: each action opens only the select
# with this `name` attribute, choosing nothing (decisions, 27 Nov 2026).
SELECT_OPENERS = {"open_source_filter": "filter_source"}
# The only Unlink the guard allows (Joey, decisions 27 Nov 2026; screen-map
# row 30): `unlink_assignee`, on the button bound exactly to this, whose text
# is exactly "Unlink", in the block of the scope's one "Assignee:" label (the
# "Current Assignee Section"), the scope's only element with this binding. A
# pool's Unlink (`unlinkPool`) and the project's Unlink never match.
UNLINK_ACTION = "unlink_assignee"
UNLINK_USER_BINDING = "click: unlinkUser, disable: !can_assign_note()"
UNLINK_TEXT = "Unlink"
ASSIGNEE_LABEL = re.compile(r"^\s*Assignee:\s*$")
# A SELECT action that may choose only this one option.
SELECT_VALUES = {"back_to_project": "-- Select Task --"}
# A MOVE's only target: a list's status line, its footer or its empty text.
MOVE_TARGET = re.compile(
    r"Page \d+ of \d+\s*\(\d+ Items?\)|No record (?:could be )?found\."
)
MOVE_ROLES = frozenset({"generic", "listitem", "paragraph", "text"})


def _value_fits(action: str, kind: Kind, value: Value) -> bool:
    if action == STAGE_OWNER_ACTION:
        return isinstance(value, str) and bool(value.strip())
    if action in SELECT_VALUES:
        return value == SELECT_VALUES[action]
    if action in SELECT_NEVER and value == SELECT_NEVER[action]:
        return False
    if kind == Kind.PRESS:
        return value == PRESS_KEY
    if kind in (Kind.CLICK, Kind.CHECK, Kind.UNCHECK, Kind.MOVE):
        return value is None
    if kind in (Kind.FILL, Kind.SELECT):
        return isinstance(value, str)
    return (
        isinstance(value, dict)
        and set(value) == {"name", "mimeType", "buffer"}
        and isinstance(value["buffer"], bytes)
    )


def _count_refusal(count: int, none: Refusal, many: Refusal) -> Refusal | None:
    if count == 0:
        return none
    if count > 1:
        return many
    return None


class ActionGuard:
    def __init__(self) -> None:
        # (action name, "done", "failed" or the refusal reason); never a value.
        self.history: list[tuple[str, str]] = []

    def vet(
        self, action: str, scope: Locator, target: Locator, value: Value = None
    ) -> Allowed | Refused:
        """Resolve the one element `action` would act on, and allow or refuse.

        Reads the page only. Checks, in order: the action is allowlisted and
        the value fits it; the scope is exactly one visible window; the target
        is exactly one visible element, inside that window; a pinned action's
        element has its one role and name (PRESS_TARGETS, CLICK_TARGETS),
        text (TEXT_TARGETS), select name (SELECT_OPENERS), window heading
        (SCOPE_HEADINGS), label block (LABEL_TARGETS) or, for
        `unlink_assignee`, the Assignee block's user Unlink (UNLINK_*), for
        `open_variation_form` a named task header (VARIATION_HEADER), for
        `open_variation_detail` a Variation's details row (VARIATION_SUBROW),
        for `open_stage_owner` the Active Stage owner (STAGE_OWNER_*); the
        element's own name and text (for a select: its name plus the chosen
        option) miss the denylist, but for the one word DENYLIST_SPARED gives
        that action and the phrase "Unassigned" or "Completed Layout" on the
        stage owner reading exactly that (STAGE_OWNER_DEFAULTS); it isn't the
        Pending button;
        it isn't a checkbox while a Hold Task window is open. An element whose
        ARIA snapshot reads "" is vetted again from the start
        (SNAPSHOT_READS).
        """
        try:
            for read in range(SNAPSHOT_READS):
                if read:
                    scope.page.wait_for_timeout(SNAPSHOT_SETTLE_MS)
                try:
                    return self._vet(action, scope, target, value)
                except _SnapshotEmpty:
                    continue
            return Refused(Refusal.NAME_UNREADABLE)
        except PlaywrightError:
            raise UnexpectedScreen(
                "guard could not read the page", action=action
            ) from None

    def _vet(
        self, action: str, scope: Locator, target: Locator, value: Value
    ) -> Allowed | Refused:
        kind = ALLOWLIST.get(action)
        if kind is None:
            return Refused(Refusal.UNKNOWN_ACTION)
        if not _value_fits(action, kind, value):
            return Refused(Refusal.VALUE_MISMATCH)

        # Locator.visible matches visible elements only, checked when used:
        # https://playwright.dev/python/docs/api/class-locator#locator-visible
        window = scope.visible
        if reason := _count_refusal(
            window.count(), Refusal.SCOPE_NOT_FOUND, Refusal.SCOPE_AMBIGUOUS
        ):
            return Refused(reason)
        if reason := _count_refusal(
            target.visible.count(), Refusal.TARGET_NOT_FOUND, Refusal.TARGET_AMBIGUOUS
        ):
            return Refused(reason)
        # and_ matches both locators; window.locator("*") is every element in
        # the window: https://playwright.dev/python/docs/api/class-locator#locator-and
        resolved = target.visible.and_(window.locator("*"))
        if resolved.count() != 1:
            return Refused(Refusal.TARGET_OUTSIDE_SCOPE)
        if action in SCOPE_HEADINGS:
            headings = window.get_by_role("heading", name=SCOPE_HEADINGS[action])
            if headings.visible.count() != 1:
                return Refused(Refusal.WRONG_SCOPE)

        page = scope.page
        is_select = resolved.and_(page.locator("select")).count() == 1
        if action in SELECT_OPENERS:
            opens = page.locator(f'select[name="{SELECT_OPENERS[action]}"]')
            if resolved.and_(opens).count() != 1:
                return Refused(Refusal.WRONG_ELEMENT)
        elif (kind == Kind.SELECT) != is_select:
            return Refused(Refusal.WRONG_ELEMENT)

        # Pin the element now: act() uses this handle, never a second lookup.
        # https://playwright.dev/python/docs/api/class-locator#locator-element-handle
        element = resolved.element_handle(timeout=HANDLE_TIMEOUT_MS)

        # Role and accessible name from the ARIA snapshot's first line; a
        # select's options are on the lines below and are skipped (D5).
        # https://playwright.dev/python/docs/api/class-locator#locator-aria-snapshot
        snapshot = resolved.aria_snapshot()
        if snapshot == "":
            raise _SnapshotEmpty
        head = SNAPSHOT_HEAD.match(snapshot)
        if head is None:
            return Refused(Refusal.NAME_UNREADABLE)
        role, name = head.group(1), head.group(2) or ""
        if kind == Kind.PRESS and (role != "textbox" or name != PRESS_TARGETS[action]):
            return Refused(Refusal.WRONG_ELEMENT)
        if action in CLICK_TARGETS:
            want_role, want_name = CLICK_TARGETS[action]
            if role != want_role or want_name not in (None, name):
                return Refused(Refusal.WRONG_ELEMENT)
        if action in TEXT_TARGETS and (
            " ".join((element.text_content() or "").split()) != TEXT_TARGETS[action]
        ):
            return Refused(Refusal.WRONG_ELEMENT)
        if action == UNLINK_ACTION and not self._is_assignee_unlink(
            window, resolved, element, role
        ):
            return Refused(Refusal.WRONG_ELEMENT)
        if action == VARIATION_ACTION and not self._in_task_header(resolved):
            return Refused(Refusal.WRONG_ELEMENT)
        if action == VARIATION_DETAIL_ACTION and not self._in_variation_details(
            resolved
        ):
            return Refused(Refusal.WRONG_ELEMENT)
        if action in LABEL_TARGETS and not self._in_label_block(
            window, resolved, *LABEL_TARGETS[action]
        ):
            return Refused(Refusal.WRONG_ELEMENT)
        if action == STAGE_OWNER_ACTION and not self._is_stage_owner(
            window, resolved, element, str(value)
        ):
            return Refused(Refusal.WRONG_ELEMENT)
        if kind == Kind.MOVE and (
            role not in MOVE_ROLES
            or not MOVE_TARGET.fullmatch(
                " ".join((element.text_content() or "").split())
            )
            # Plain text only: no control inside it either.
            or resolved.get_by_role("link").count() > 0
            or resolved.get_by_role("button").count() > 0
        ):
            return Refused(Refusal.WRONG_ELEMENT)
        texts = [name, *(element.get_attribute(a) or "" for a in NAME_ATTRIBUTES)]
        if is_select:
            # The chosen option, never the others; an opener chooses none.
            texts.append(value if isinstance(value, str) else "")
        else:
            texts.append(element.text_content() or "")
        own_text = " ".join(texts).lower()
        if action == STAGE_OWNER_ACTION and value in STAGE_OWNER_DEFAULTS:
            phrase = re.escape(str(value).lower())
            own_text = re.sub(rf"\b{phrase}\b", " ", own_text)

        spared = DENYLIST_SPARED.get(action)
        if any(word in own_text for word in DENYLIST if word != spared):
            return Refused(Refusal.DENYLISTED)
        if role == "button" and "pending" in own_text:
            return Refused(Refusal.PENDING_BUTTON)
        if self._hold_window_open(page) and (
            kind in (Kind.CHECK, Kind.UNCHECK)
            or role == "checkbox"
            or resolved.get_by_role("checkbox").count() > 0
            or resolved.and_(page.locator("label")).count() > 0
        ):
            return Refused(Refusal.HOLD_CHECKBOX)
        if kind == Kind.SELECT and not self._has_option(resolved, str(value)):
            return Refused(Refusal.OPTION_NOT_FOUND)
        return Allowed(element)

    def act(
        self, action: str, scope: Locator, target: Locator, value: Value = None
    ) -> None:
        """vet(), then act on the element vet() resolved.

        Raises GuardRefusal on a refusal, before any page interaction, and
        UnexpectedScreen (fixed detail) if Playwright fails.

        The only place a page action is called (scripts/guard_check.py).
        """
        try:
            verdict = self.vet(action, scope, target, value)
        except UnexpectedScreen:
            self.history.append((action, "failed"))
            raise
        if isinstance(verdict, Refused):
            self.history.append((action, verdict.reason))
            raise GuardRefusal(
                "guard refused the action", action=action, reason=verdict.reason
            )
        element = verdict.element
        # The casts only tell mypy what vet() checked (_value_fits): FILL and
        # SELECT get a str, PRESS only Enter, UPLOAD a dict with exactly the
        # keys name, mimeType and buffer, and a bytes buffer.
        # ElementHandle actions on the pinned element; Playwright prefers
        # Locators, but a Locator would look the element up again (spec §5).
        # https://playwright.dev/python/docs/api/class-elementhandle
        try:
            match ALLOWLIST[action]:
                case Kind.CLICK:
                    element.click()
                case Kind.FILL:
                    element.fill(cast(str, value))
                case Kind.CHECK:
                    element.check()
                case Kind.UNCHECK:
                    element.uncheck()
                case Kind.SELECT:
                    element.select_option(label=cast(str, value))
                case Kind.UPLOAD:
                    # A FilePayload uploads from memory, never from a path (D2).
                    element.set_input_files(cast(FilePayload, value))
                case Kind.PRESS:
                    element.press(cast(str, value))  # only Enter (_value_fits)
                case Kind.MOVE:
                    # force: skip the actionability checks, whose
                    # "receives events" check is what the cover fails;
                    # hover only moves page.mouse to the element's centre.
                    # https://playwright.dev/python/docs/actionability#forcing-actions
                    # https://playwright.dev/python/docs/api/class-elementhandle#element-handle-hover
                    element.hover(force=True)
        except PlaywrightError:
            self.history.append((action, "failed"))
            raise UnexpectedScreen("guard action failed", action=action) from None
        self.history.append((action, "done"))

    @staticmethod
    def _is_assignee_unlink(
        window: Locator, resolved: Locator, element: ElementHandle, role: str
    ) -> bool:
        """The Assignee block's user Unlink (UNLINK_USER_BINDING): an enabled
        button, bound exactly so, text exactly "Unlink", the window's only
        element with that binding, in the block (the label's parent) of the
        window's one visible "Assignee:" label."""
        bound = window.locator(f'[data-bind="{UNLINK_USER_BINDING}"]')
        labels = window.locator("strong").filter(has_text=ASSIGNEE_LABEL).visible
        if (
            role != "button"
            or resolved.and_(window.page.locator("button")).count() != 1
            # https://playwright.dev/python/docs/api/class-elementhandle#element-handle-is-enabled
            or not element.is_enabled()
            or element.get_attribute("data-bind") != UNLINK_USER_BINDING
            or " ".join((element.text_content() or "").split()) != UNLINK_TEXT
            or bound.count() != 1
            or labels.count() != 1
        ):
            return False
        # https://playwright.dev/python/docs/locators#locate-by-css-or-xpath
        block = labels.locator("xpath=..")
        return resolved.and_(block.locator("button")).count() == 1

    @staticmethod
    def _in_task_header(resolved: Locator) -> bool:
        """In a table cell whose text (whitespace collapsed), less its
        buttons' texts at the end, is exactly a named task header
        (VARIATION_HEADER)."""
        # https://playwright.dev/python/docs/locators#locate-by-css-or-xpath
        cell = resolved.locator("xpath=ancestor::td[1]")
        if cell.count() != 1:
            return False
        text = " ".join(cell.inner_text().split())
        buttons = cell.get_by_role("button").all_inner_texts()
        for label in reversed(buttons):
            text = text.removesuffix(" ".join(label.split())).rstrip()
        return VARIATION_HEADER.fullmatch(text) is not None

    @staticmethod
    def _in_variation_details(resolved: Locator) -> bool:
        """In a row right under a Variation sub-row's header: the previous
        row's first cell starts "(tsk_<n> Variation)", after an optional
        "↳ " and the badge (VARIATION_SUBROW)."""
        row = resolved.locator("xpath=ancestor::tr[1]")
        above = row.locator("xpath=preceding-sibling::tr[1]/td[1]")
        if row.count() != 1 or above.count() != 1:
            return False
        text = " ".join(above.inner_text().split())
        return VARIATION_SUBROW.match(text) is not None

    @staticmethod
    def _in_label_block(
        window: Locator, resolved: Locator, label: str, control: str
    ) -> bool:
        """The window's one innermost block holding the exact `label` text and
        a `control` holds exactly one `control`: the resolved element. Built
        from the page root, as driver.label_block: a has_not locator is
        evaluated inside each candidate."""
        page = window.page
        found = (
            page.locator("*")
            .filter(has=page.get_by_text(label, exact=True))
            .filter(has=page.locator(control))
        )
        block = window.locator("*").and_(found.filter(has_not=found))
        if block.count() != 1:
            return False
        controls = block.locator(control)
        return controls.count() == 1 and resolved.and_(controls).count() == 1

    @staticmethod
    def _is_stage_owner(
        window: Locator, resolved: Locator, element: ElementHandle, owner: str
    ) -> bool:
        """The Active Stage owner (STAGE_OWNER_BINDING): a span bound exactly
        so, its text exactly `owner`, the only element so bound in the one
        innermost block holding the window's one visible "Active Stage"
        heading and such an element."""
        page = window.page
        heading = page.get_by_role("heading", name=ACTIVE_STAGE_HEADING, exact=True)
        bound = f'[data-bind="{STAGE_OWNER_BINDING}"]'
        if (
            resolved.and_(page.locator("span")).count() != 1
            or element.get_attribute("data-bind") != STAGE_OWNER_BINDING
            or " ".join((element.text_content() or "").split()) != owner
            or window.locator("*").and_(heading).visible.count() != 1
        ):
            return False
        found = page.locator("*").filter(has=heading).filter(has=page.locator(bound))
        panel = window.locator("*").and_(found.filter(has_not=found))
        if panel.count() != 1:
            return False
        owners = panel.locator(bound)
        return owners.count() == 1 and resolved.and_(owners).count() == 1

    @staticmethod
    def _hold_window_open(page: Page) -> bool:
        # Any visible Hold Task window on the page, whatever the scope.
        heading = page.get_by_role("heading", name=HOLD_HEADING)
        return heading.visible.count() > 0

    @staticmethod
    def _has_option(select: Locator, label: str) -> bool:
        exact = re.compile(rf"^{re.escape(label)}$")
        return select.locator("option").filter(has_text=exact).count() == 1
