"""Agent 3's Variation writes, V1-V5 (task 10.10; SPEC.md -> Agent 3: The
take and the writes, Stops; docs/screen-map.md rows 35-39, 02-04).

`book()` takes only Agent 3's PROCEED (`core.client.JobProceed`; never the
shared `Proceed`), once the run loop holds both Notes. Every page action goes
through the guard; everything else here only reads. Per target task, in the
PROCEED's order (case a: Site Classification & Footing Details, then
Residential Analysis; case b: Residential Analysis; case c: Site
Classification & Footing Details), `variation()`:

V1: `before_variation(V1)` (the kill switch) -> the project reopened by its
pln and its Tasks read settled on the target tasks -> the target task as the
peek read it, whole (number, name, status, Task Creator, Owner, Variation
button, its sub-rows), the only live task of its name, else WriteNotStarted
-> its Variation -> New Variation: the Creator default must be the task's
Task Creator (else CREATOR_UNKNOWN); PO Number = the full PO, the PDF and
then each of Note B's files to Client Documents from memory, each its own
upload (decisions, 18 Dec 2026), Note = Note B's body; everything else
untouched -> every field read back.
V2: `before_variation(V2)` -> Submit, once -> the form closed, the project
reopened from a fresh page as in V1 (V.4, 3 Dec 2026) -> exactly one new
Variation sub-row under the task (none at the peek), Lodged By the agent, Task Creator
the task's -> its detail, opened from its own details row: PO Number, Note B's
body (whitespace collapsed) and each uploaded file once in Client
Documents, nothing else there. A value not as booked, or no new sub-row or
two, is AccuracyBreach.
V3: `before_variation(V3)` -> the new Variation's Active Stage owner read
and checked against the target's `stage_owner`, the owner the MySys admin
should have set (Joey, 14 Dec 2026); nothing is pressed. Not that owner
(another name, a pool, empty or unreadable): the task's name goes to
`state.owner_mismatches` and the job carries on; the run loop alerts
OWNER_MISMATCH for it and Joey sets the owner by hand.

Then V4, Note A: found again, "Assignee:" still the agent, Linked to the pln
and Solved with B1's W4/W5 read-backs. V5, Note B: found again, "Assignee:"
still the agent, assigned to the request user (`driver.assign_to_user`),
then found again, "Assignee:" that user, and Linked to the pln, never
Solved (decisions, 10 Dec 2026); case c, Linked and Solved as Note A at V4
and left with the agent (decisions, 9 Dec 2026). V6, once the job is booked:
the run loop calls `solve_note` on each older copy of either Note it took
(decisions, 15 Dec 2026).

Stops: before the first Submit, the browser context is closed (the form is
abandoned: nothing saved) and the error is WriteNotStarted step V1 (a
KillSwitch, GuardRefusal or ConfigError keeps its type): the run returns both
Notes. From the first Submit on (`state.submitted`), every error is
PartialWrite with its step, except AccuracyBreach and GuardRefusal, which
keep their type: both Notes stay with the agent, never retried.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NoReturn

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import FilePayload, Locator, Page

from po_agent.core.client import JobProceed, VariationTarget
from po_agent.core.controls import Controls, KillSwitch
from po_agent.core.errors import (
    AccuracyBreach,
    ConfigError,
    GuardRefusal,
    PartialWrite,
    PoAgentError,
    WriteNotStarted,
    cause,
)
from po_agent.core.models import Proceed, ProjectRule, TaskWithVariations, Upload
from po_agent.core.models import VariationSubRow as SubRow
from po_agent.core.runlog import RunLog
from po_agent.mysys import booking, driver, wait
from po_agent.mysys import tasks as task_table
from po_agent.mysys.guard import (
    LABEL_TARGETS,
    STAGE_OWNER_BINDING,
    STAGE_OWNER_DEFAULTS,
    ActionGuard,
    Refused,
)

COPY_STEP = "V6"  # an older copy of a booked job's Note
NEW_VARIATION = "New Variation"
SAME_AS_PROJECT = "Same as Project"
NOT_CHOSEN = booking.NOT_CHOSEN  # "Choose...": PO Contact untouched
# Creator values that name nobody (row 36): never the task's Task Creator.
NOT_A_CREATOR = ("", "---", "Same as Task Creator")
DETAIL_FIELDS = ("po_number", "notes", "documents")  # V2's detail read-back
CLIENT_DOCUMENTS = "Client Documents"  # the detail's block V2 reads (row 37)
# Case c's one target: only then is Note B Solved (decisions, 9 Dec 2026).
SITE_CLASSIFICATION = "Site Classification & Footing Details"
# V3's Assign Stage Owner dialog (row 39), Summit Homes Display only.
ASSIGN_STAGE = re.compile(r"^Assign Stage Owner for Stage: ")
STAGE_USERS = LABEL_TARGETS["select_stage_owner"]  # ("Assign Stage to", select)
STAGE_POOL = "--- Select Pool ---"
_shows = driver._shows
_field = driver.field_by_label


@dataclass
class VariationState:
    """Kept by the run loop across a stop: whether the first Submit was
    pressed (from then on both Notes stay with the agent), the new
    Variations' numbers and the target task names whose new Variation's
    owner V3 did not read as expected, each in booking order."""

    submitted: bool = False
    variations: list[str] = field(default_factory=list)
    owner_mismatches: list[str] = field(default_factory=list)


def book(
    proceed: JobProceed,
    *,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    request_assignee: str,
    project_rule: ProjectRule,
    state: VariationState,
    log: RunLog,
) -> tuple[str, ...]:
    """V1-V3 per target, then V4 on Note A and V5 on Note B. Returns the new
    Variations' numbers. `request_assignee`: the client file's user, the
    PROCEED's `request_assignee` Note B goes to; case c (its one target
    Site Classification) Solves Note B instead (decisions, 9 Dec 2026).
    Anything else: nothing is written."""
    if isinstance(proceed, Proceed):
        raise TypeError("the Variation booker takes only Agent 3's PROCEED")
    if not proceed.targets:  # never V4/V5 with no Variation booked
        raise WriteNotStarted("no target task", step="V1", field="targets")
    names = tuple(target.task.name for target in proceed.targets)
    if not _note_b_known(proceed, names, request_assignee):
        raise WriteNotStarted("Note B's V5 unknown", step="V1", field="assignee")
    for target in proceed.targets:
        variation(
            proceed,
            target,
            guard=guard,
            page=page,
            login=login,
            controls=controls,
            agent=agent,
            project_rule=project_rule,
            names=names,
            state=state,
            log=log,
        )
    _solve_note(proceed.note_id, proceed, guard, page, login, controls, agent, log)
    _note_b(proceed, guard, page, login, controls, agent, log)
    return tuple(state.variations)


def _note_b_known(proceed: JobProceed, names: Sequence[str], user: str) -> bool:
    """Note B is Solved exactly in case c, Site Classification the one
    target (Joey, 9 Dec 2026); otherwise it goes to the client file's
    `user`."""
    case_c = tuple(names) == (SITE_CLASSIFICATION,)
    if proceed.solve_request_note != case_c:
        return False
    # Case c never reads `request_assignee` (V5 assigns nothing), so it is
    # not checked; wire it back into case c and this check must change.
    return case_c or proceed.request_assignee == user


def variation(
    proceed: JobProceed,
    target: VariationTarget,
    *,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    project_rule: ProjectRule,
    names: Sequence[str],
    state: VariationState,
    log: RunLog | None = None,
) -> str:
    """V1-V3 on one `target` (its task as the peek read it); returns the new
    Variation's number. V3 by its `owner_step`: "check", the owner read and
    another recorded in `state.owner_mismatches`, never changed; "assign",
    the owner set (Summit Homes Display); "alert", nothing pressed or read,
    the task recorded in `state.owner_mismatches`."""
    task, stage_owner = target.task, target.stage_owner
    note_id = proceed.note_id
    step = "V1"
    try:
        controls.before_variation(note_id, step, submitted=state.submitted)
        project, tasks = driver.reopen_variation_project(
            guard, page, *login, proceed.pln, proceed.internal_no, project_rule, names
        )
        recheck(tasks, task)
        check_sub_rows(guard, project, task)
        form = open_variation_form(guard, page, project, task.task_no)
        creator = variation_creator(form)
        if creator != task.task_creator or creator.strip() in NOT_A_CREATOR:
            raise WriteNotStarted(
                "Creator is not the task's Task Creator", reason="CREATOR_UNKNOWN"
            )
        fill_variation_form(
            guard, form, proceed.po_number, proceed.request_body, proceed.uploads
        )
        check_variation_form(
            form,
            creator=creator,
            po_number=proceed.po_number,
            body=proceed.request_body,
            uploads=proceed.uploads,
        )
        _flush(log, note_id, step)
        step = "V2"
        controls.before_variation(note_id, step, submitted=state.submitted)
        state.submitted = True  # from the click on, nothing is returned
        submit_variation(guard, form)
        project = reopen_after_submit(
            guard, page, login, form, proceed, project_rule, names
        )
        before = {sub.task_no for sub in task.variations}
        row = new_variation(
            form, project, task.task_no, before, agent=agent, creator=task.task_creator
        )
        state.variations.append(row.task_no)
        window = open_variation_detail(
            guard, page, project, row.task_no, task.task_creator
        )
        check_variation_detail(
            window,
            row.task_no,
            proceed.po_number,
            proceed.request_body,
            proceed.uploads,
        )
        _flush(log, note_id, step)
        step = "V3"
        controls.before_variation(note_id, step, submitted=True)
        if target.owner_step == "assign":
            set_stage_owner(guard, page, window, stage_owner)
            _flush(log, note_id, step)
        else:
            ok = target.owner_step == "check" and (
                read_stage_owner(page, window, stage_owner) == stage_owner
            )
            if not ok:
                state.owner_mismatches.append(task.name)
            _owner_checked(log, note_id, ok)
    except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
        _stop(page, error, note_id, step, submitted=state.submitted)
    return row.task_no


def recheck(tasks: Sequence[TaskWithVariations], task: TaskWithVariations) -> None:
    """V1's recheck: the target task read again exactly as the peek read it,
    and still the only task of its name not Cancelled, every status read
    (as the decision's rule); else WriteNotStarted."""
    same = [each for each in tasks if each.task_no == task.task_no]
    named = [each.status.strip() for each in tasks if each.name == task.name]
    live = [status for status in named if status != task_table.CANCELLED]
    if same != [task] or len(live) != 1 or not all(named):
        raise WriteNotStarted("project tasks changed since the peek", field="task")


# V1: New Variation (row 36)


def variation_form(page: Page) -> Locator:
    """Row 36: the window holding the heading, its Submit (top right, maybe
    in the heading's own bar) and a file input, so never the bar alone."""
    return driver._innermost(
        page,
        page.get_by_role("heading", name=NEW_VARIATION, exact=True),
        page.get_by_role("button", name="Submit", exact=True),
        page.locator('input[type="file"]'),
    )


def _rows(project: Locator, header: str) -> Locator:
    """The Tasks table's rows whose text starts with `header` (a regex)."""
    return project.locator("tbody tr").filter(has_text=re.compile(rf"^\s*{header}"))


def open_variation_form(
    guard: ActionGuard, page: Page, project: Locator, task_no: str
) -> Locator:
    """The Variation button in the task's own header row, `(tsk_<n>) | `."""
    header = _rows(project, rf"\({re.escape(task_no)}\)\s*\|")
    if header.count() != 1:
        raise WriteNotStarted("task row not found once", field="task")
    button = header.get_by_role("button", name="Variation", exact=True)
    guard.act("open_variation_form", project, button)
    form = variation_form(page)
    if not _shows(form, wait.LOAD_TIMEOUT_MS):
        raise WriteNotStarted("New Variation did not open")
    return form


def variation_creator(form: Locator) -> str:
    """The Creator option as the form preselects it, never changed."""
    select = _field(form, "Creator", "select")
    try:
        if select.count() != 1:
            raise WriteNotStarted("Creator not found once", field="creator")
        return booking._chosen(select)
    except PlaywrightError:
        raise WriteNotStarted("Creator not readable", field="creator") from None


def fill_variation_form(
    guard: ActionGuard,
    form: Locator,
    po_number: str,
    body: str,
    uploads: Sequence[Upload],
) -> None:
    """PO Number, each of `uploads` in order to Client Documents from memory
    (never PO Documents), each its own upload (the PDF, then Note B's
    files: decisions, 18 Dec 2026), Note; nothing else is set. No file to
    upload, or no PO Number (the test site's form) -> WriteNotStarted
    before any field is set."""
    if not uploads:
        raise WriteNotStarted("nothing to upload", field="documents")
    po_box = _field(form, "PO Number", "input")
    if po_box.count() != 1:
        raise WriteNotStarted("PO Number not found once", field="po_number")
    guard.act("set_variation_po_number", form, po_box, po_number)
    for upload in uploads:
        payload: FilePayload = {
            "name": upload.name,
            "mimeType": upload.mime_type,
            "buffer": upload.data,
        }
        # Found again each time: Fine Uploader may swap its input after a
        # file is chosen.
        target = _field(form, "Client Documents", 'input[type="file"]')
        guard.act("upload_variation_client_document", form, target, payload)
    guard.act("set_variation_note", form, _field(form, "Note", "textarea"), body)


def check_variation_form(
    form: Locator,
    *,
    creator: str,
    po_number: str,
    body: str,
    uploads: Sequence[Upload],
) -> None:
    """Every field read back before Submit; a mismatch -> WriteNotStarted
    with its field. Client Documents: once every upload shows there as one
    of its `filed_as` names (within LOAD_TIMEOUT_MS), one row per upload,
    each upload's file once, and none of them anywhere else in the form
    (PO Documents)."""
    documents = driver.label_block(form, "Client Documents", 'input[type="file"]')
    expected = [upload.filed_as for upload in uploads]
    names = tuple(dict.fromkeys(name for filed in expected for name in filed))

    def shown() -> tuple[str, ...]:
        """Each element in Client Documents reading exactly a name filed."""
        return tuple(
            name
            for name in names
            for _ in range(documents.get_by_text(name, exact=True).count())
        )

    if not wait.until(wait.within(form.page), lambda: files_shown(shown(), expected)):
        raise WriteNotStarted("New Variation not as expected", field="documents")
    try:
        files = shown()
        copies = sum(form.get_by_text(name, exact=True).count() for name in names)
        rows = documents.locator("tr").count()
        checks = {
            "creator": booking._chosen(_field(form, "Creator", "select")) == creator,
            "task_name": form.get_by_role(
                "textbox", name="Task Name", exact=True
            ).input_value()
            == "",
            "task_client": SAME_AS_PROJECT
            in driver.label_block(form, "Task Client", "button").inner_text(),
            "po_number": _field(form, "PO Number", "input").input_value() == po_number,
            "po_contact": booking._chosen(_field(form, "PO Contact", "select"))
            == NOT_CHOSEN,
            "ticked": form.get_by_role("checkbox", checked=True).count() == 0,
            "documents": rows == copies == len(files) == len(uploads)
            and files_shown(files, expected),
            "note": _field(form, "Note", "textarea").input_value() == body,
        }
    except PlaywrightError:
        raise WriteNotStarted("New Variation not readable") from None
    for name, ok in checks.items():
        if not ok:
            raise WriteNotStarted("New Variation not as expected", field=name)


def files_shown(
    shown: Sequence[str], expected: Sequence[Sequence[str]], *, prefix: bool = False
) -> bool:
    """Each expected file (the names it may be filed as) has its own shown
    file text, one of those names (`prefix`: starting with one; a detail's
    text can say more), no text for two files. Shown texts left over are
    the caller's to count. A matching by augmenting paths, so the order of
    files that share a name doesn't matter."""

    def fits(text: str, names: Sequence[str]) -> bool:
        return text.startswith(tuple(names)) if prefix else text in names

    holder: dict[int, int] = {}  # shown text -> the expected file it is

    def place(file: int, tried: set[int]) -> bool:
        for index, text in enumerate(shown):
            if index in tried or not fits(text, expected[file]):
                continue
            tried.add(index)
            if index not in holder or place(holder[index], tried):
                holder[index] = file
                return True
        return False

    return all(place(file, set()) for file in range(len(expected)))


# V2: Submit, the new sub-row and its detail (rows 35, 37)


def submit_variation(guard: ActionGuard, form: Locator) -> None:
    submit = form.get_by_role("button", name="Submit", exact=True)
    guard.act("submit_variation", form, submit)


def reopen_after_submit(
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    form: Locator,
    proceed: JobProceed,
    project_rule: ProjectRule,
    names: Sequence[str],
) -> Locator:
    """The form closes (else PartialWrite), then the project is reopened
    from a fresh page as V1 reopens it (reload, search, open, its Tasks
    read settled) and its window returned for the new sub-row's read.
    V.4 (3 Dec 2026, live): the window held from before the Submit never
    showed the new sub-row within 15 s, though MySys held it; a freshly
    opened window's read is the one the peek and V1 proved on live. No
    write (a new login if asked); a project no longer the decided one ->
    PartialWrite."""
    if not booking._gone(form):
        raise PartialWrite("New Variation did not close")
    project, _ = driver.reopen_variation_project(
        guard, page, *login, proceed.pln, proceed.internal_no, project_rule, names
    )
    return project


def new_variation(
    form: Locator,
    project: Locator,
    task_no: str,
    before: set[str],
    *,
    agent: str,
    creator: str,
) -> SubRow:
    """The form closes (else PartialWrite); then, once two reads in a row
    agree, the task's sub-rows not in `before` with their details read:
    exactly one, Lodged By `agent`, Task Creator `creator`. None within the
    wait, two, or another value -> AccuracyBreach."""
    if not booking._gone(form):
        raise PartialWrite("New Variation did not close")

    def read() -> tuple[SubRow, ...] | None:
        try:
            tasks = task_table.tasks_with_variations(driver.task_rows(project))
        except PoAgentError:
            return None
        mine = [task for task in tasks if task.task_no == task_no]
        if len(mine) != 1:
            return None
        return tuple(sub for sub in mine[0].variations if sub.task_no not in before)

    def whole(new: tuple[SubRow, ...]) -> bool:
        return bool(new) and all(sub.lodged_by and sub.task_creator for sub in new)

    new = wait.settled(wait.within(project.page), read, whole)
    if new is None or len(new) != 1:
        raise AccuracyBreach("not one new Variation", field="variation")
    (row,) = new
    if row.lodged_by != agent:
        raise AccuracyBreach("new Variation not as booked", field="lodged_by")
    if row.task_creator != creator:
        raise AccuracyBreach("new Variation not as booked", field="task_creator")
    return row


def variation_detail_window(page: Page, variation_no: str) -> Locator:
    """Row 37: the window headed `TSK_<n> ` with the section `Variation
    tsk_<n> Variation [<task>]`, for this number only."""
    number = variation_no.removeprefix("tsk_")
    section = rf"^Variation {re.escape(variation_no)} Variation \["
    return driver._innermost(
        page,
        page.get_by_role("heading", name=re.compile(rf"^TSK_{number} ")),
        page.get_by_role("heading", name=re.compile(section)),
    )


def _detail_cell(
    project: Locator, variation_no: str, creator: str
) -> tuple[Locator, Locator]:
    """A Variation sub-row's header row and its details row's Task Creator
    cell, the one V2 opens."""
    # Live's header text starts "↳ " (screen-map row 35, 3 Dec 2026).
    header = _rows(
        project, rf"(?:↳\s*)?(?:Variation\s+)?\({re.escape(variation_no)} Variation\)"
    )
    details = header.locator("xpath=following-sibling::tr[1]")
    return header, details.get_by_role("cell", name=creator, exact=True)


def check_sub_rows(
    guard: ActionGuard, project: Locator, task: TaskWithVariations
) -> None:
    """Before the form opens: each sub-row the task already has (its details
    read) is found once and its detail cell allowed by the guard (read
    only), as V2 will find and open the new one; else WriteNotStarted.
    Safe side (review of 10.10): a sub-row's text the guard can't read stops
    here, not after the Submit; live's leading "↳ " text is read (screen-map
    row 35; decisions, 3 Dec 2026)."""
    for sub in task.variations:
        if not sub.task_creator:
            continue  # details unread: nothing for V2 to compare
        header, cell = _detail_cell(project, sub.task_no, sub.task_creator)
        if header.count() != 1 or isinstance(
            guard.vet("open_variation_detail", project, cell), Refused
        ):
            raise WriteNotStarted("Variation row not as V2 reads it", field="task")


def open_variation_detail(
    guard: ActionGuard, page: Page, project: Locator, variation_no: str, creator: str
) -> Locator:
    """The Task Creator cell of the Variation's own details row (never its
    header row, which holds Cancel and Hold); returns its detail window."""
    header, cell = _detail_cell(project, variation_no, creator)
    if header.count() != 1:
        raise PartialWrite("Variation row not found once")
    guard.act("open_variation_detail", project, cell)
    window = variation_detail_window(page, variation_no)
    if not _shows(window, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("Variation detail not as mapped")
    return window


def check_variation_detail(
    window: Locator,
    variation_no: str,
    po_number: str,
    body: str,
    uploads: Sequence[Upload],
) -> None:
    """PO Number and Notes in the Variation's section, and each of `uploads`
    once in the window's own Client Documents block as W2's fallback reads
    a task's (`booking.documents_block`: heading "Client Documents (<n>)",
    n the uploads, one file per upload in its table, each text starting
    with one of its upload's `filed_as`, nothing else; issues 296 and 298;
    decisions, 18 Dec 2026), read until two reads in a row are
    equal and all as booked, within LOAD_TIMEOUT_MS: the window can show
    before its values (issue 256's pattern, Summit W2, 3 Dec 2026). Never
    as booked -> AccuracyBreach naming the last read's first wrong field;
    never readable -> PartialWrite. Nothing here is clicked."""
    page = window.page
    section = booking._section(
        window,
        page.get_by_role(
            "heading",
            name=re.compile(rf"^Variation {re.escape(variation_no)} Variation \["),
        ),
        booking._bold(page, "PO Number:"),
    )
    documents = booking.documents_block(
        page, window, CLIENT_DOCUMENTS, count=len(uploads)
    )
    expected = [upload.filed_as for upload in uploads]
    notes = " ".join(body.split())
    last: list[tuple[str, str, booking.DocumentsRead]] = []

    def read() -> tuple[str, str, booking.DocumentsRead] | None:
        try:
            got_po = driver._labelled(section, "PO Number:")
            got_notes = driver._labelled(section, "Notes")
        except (PoAgentError, PlaywrightError):
            return None
        shown = documents()
        if shown is None:
            return None
        last[:] = [(got_po, got_notes, shown)]
        return last[0]

    def as_booked(value: tuple[str, str, booking.DocumentsRead]) -> tuple[bool, ...]:
        got_po, got_notes, (headings, counted, files) = value
        return (
            got_po == po_number,
            got_notes == notes,
            headings == counted == 1
            and len(files) == len(expected)
            and files_shown(files, expected, prefix=True),
        )

    if wait.settled(wait.within(page), read, lambda value: all(as_booked(value))):
        return
    if not last:
        raise PartialWrite("Variation detail not readable")
    for name, right in zip(DETAIL_FIELDS, as_booked(last[0]), strict=True):
        if not right:
            raise AccuracyBreach("Variation detail not as booked", field=name)
    raise AccuracyBreach("Variation detail not settled", field="detail")


# V3: the stage owner, read, or set for Summit Homes Display (rows 38-39)


def owner_option(options: Sequence[str], owner: str) -> str:
    """The one option "Name (Role)" whose name, the text before its last
    " (", is exactly `owner` (names can hold brackets, roles can be empty;
    row 39), as the page shows it. None or two -> PartialWrite."""
    found = [text for text in options if _option_name(text) == owner]
    if len(found) != 1:
        raise PartialWrite("stage owner not one option", reason="OWNER_UNKNOWN")
    return found[0]


def _option_name(text: str) -> str | None:
    text = " ".join(text.split())
    if " (" not in text or not text.endswith(")"):
        return None
    return text[: text.rindex(" (")]


def _stage_owner(window: Locator) -> Locator:
    return window.locator(f'span[data-bind="{STAGE_OWNER_BINDING}"]')


def _owner_reads(window: Locator, owner: str) -> bool:
    shown = _stage_owner(window)
    return shown.count() == 1 and " ".join(shown.inner_text().split()) == owner


def stage_dialog(page: Page) -> Locator:
    """Row 39: the window holding the heading, Submit and the user select."""
    return driver._innermost(
        page,
        page.get_by_role("heading", name=ASSIGN_STAGE),
        page.get_by_role("button", name="Submit", exact=True),
        page.locator(STAGE_USERS[1]),
    )


def set_stage_owner(
    guard: ActionGuard, page: Page, window: Locator, owner: str
) -> None:
    """The Active Stage owner, as it reads now, opens Assign Stage Owner;
    the owner's one option chosen and read back, the Pool at its
    placeholder, Submit; the dialog closes and the owner reads `owner`
    (else AccuracyBreach). Attach client file and Note are left as they
    are (row 39). An owner already reading `owner`: nothing pressed (14
    Dec 2026). Only a new stage's default owner, exactly one of
    STAGE_OWNER_DEFAULTS, is replaced; any other -> PartialWrite
    OWNER_NOT_DEFAULT, nothing opened (safe side, Joey to confirm;
    decisions, 3 Dec 2026, Agent 3 V.4). Summit Homes Display only (Joey,
    14 Dec 2026)."""
    shown = _stage_owner(window)
    if shown.count() != 1:
        raise PartialWrite("stage owner not found once")
    current = " ".join(shown.inner_text().split())
    if current == owner:
        return
    if current not in STAGE_OWNER_DEFAULTS:
        raise PartialWrite("stage owner not a new stage's", reason="OWNER_NOT_DEFAULT")
    guard.act("open_stage_owner", window, shown, current)
    dialog = stage_dialog(page)
    if not _shows(dialog, wait.LOAD_TIMEOUT_MS):
        raise PartialWrite("Assign Stage Owner did not open")
    users = _field(dialog, *STAGE_USERS)
    placeholder = page.locator("option").filter(has_text=driver._exact(STAGE_POOL))
    pool = dialog.locator("select").filter(has=placeholder)
    try:
        option = owner_option(users.locator("option").all_text_contents(), owner)
        if pool.count() != 1 or booking._chosen(pool) != STAGE_POOL:
            raise PartialWrite("stage pool not at its placeholder", field="stage_pool")
        guard.act("select_stage_owner", dialog, users, option)
        if booking._chosen(users) != option.strip():
            raise PartialWrite("stage owner not chosen", field="stage_owner")
    except PlaywrightError:
        raise PartialWrite("Assign Stage Owner not readable") from None
    submit = dialog.get_by_role("button", name="Submit", exact=True)
    guard.act("submit_stage_owner", dialog, submit)
    if not booking._gone(dialog):
        raise PartialWrite("Assign Stage Owner did not close")
    if not wait.until(wait.within(page), lambda: _owner_reads(window, owner)):
        raise AccuracyBreach("stage owner not as set", field="stage_owner")


def read_stage_owner(page: Page, window: Locator, expected: str) -> str:
    """The new Variation's Active Stage owner as shown, whitespace
    collapsed, read until two reads in a row are `expected`, within
    LOAD_TIMEOUT_MS (the window can show before its values, as V2's
    detail). Never so: the last value read, "" if the owner was never
    found once or never readable. Nothing is pressed: the MySys admin sets
    the owner (Joey, 14 Dec 2026)."""
    last = [""]

    def read() -> str | None:
        try:
            shown = _stage_owner(window)
            if shown.count() != 1:
                return None
            value = " ".join(shown.inner_text().split())
        except (PoAgentError, PlaywrightError):
            return None
        last[0] = value
        return value

    found = wait.settled(wait.within(page), read, lambda value: value == expected)
    return found if found is not None else last[0]


def _owner_checked(log: RunLog | None, note_id: str, ok: bool) -> None:
    """V3's trace: its read-back event; a write that fails never stops the
    booking (as `_flush`)."""
    if log is None:
        return
    try:
        log.event("read_back", note_id=note_id, step="V3", ok=ok, field="stage_owner")
    except OSError:
        pass


# V4 and V5: the two Notes


def solve_note(
    note_id: str,
    pln: str,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    log: RunLog,
    step: str = "V4",
) -> None:
    """V4 (Note A; case c's V5, Note B; V6, an older copy the run loop took
    after the booking): the Note found again and still the
    agent's, then B1's W4 and W5 on it: Linked to the pln, Solved, each
    with its read-backs; it stays with the agent. At V6 nothing is written for
    the copy before its Link, so a stop until then gives it back."""
    submitted = step != COPY_STEP
    try:
        controls.before_variation(note_id, step, submitted=submitted)
        window = _still_held(guard, page, login, agent, note_id)
        submitted = True
        booking.link_project(
            guard, page, window, pln, log=log, note_id=note_id, step=step
        )
        before = driver.log_line_count(window)
        booking.mark_solved(guard, window, agent, log=log, note_id=note_id, step=step)
        booking.check_solved_log(window, before)
        driver.gone_from_pending(guard, page, *login, note_id)
        _flush(log, note_id, step)
    except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
        _stop(page, error, note_id, step, submitted=submitted)


def _solve_note(
    note_id: str,
    proceed: JobProceed,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    log: RunLog,
    step: str = "V4",
) -> None:
    """`solve_note` on one of the job's own two Notes, to its project."""
    solve_note(note_id, proceed.pln, guard, page, login, controls, agent, log, step)


def _note_b(
    proceed: JobProceed,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    log: RunLog,
) -> None:
    """V5: Note B found again and still the agent's, assigned to the
    PROCEED's `request_assignee`, a user; then found again in a fresh
    window, "Assignee:" that user, and Linked to the pln with V4's link
    read-backs; never Solved (Joey, 10 Dec 2026: "I need to link to the
    project after I assign to Benson for the residential analysis
    variation"). Case c, Linked and Solved as V4 does Note A, never assigned
    (Joey, 9 Dec 2026: "admin told me to solve this. no need to leave it
    because it's site report")."""
    note_id = proceed.request_note_id
    if proceed.solve_request_note:
        _solve_note(note_id, proceed, guard, page, login, controls, agent, log, "V5")
        return
    to = proceed.request_assignee
    try:
        controls.before_variation(note_id, "V5", submitted=True)
        window = _still_held(guard, page, login, agent, note_id)
        driver.assign_to_user(guard, window, agent, to, log, note_id, "V5")
        window = _still_held(guard, page, login, to, note_id)
        booking.link_project(
            guard, page, window, proceed.pln, log=log, note_id=note_id, step="V5"
        )
        _flush(log, note_id, "V5")
    except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
        _stop(page, error, note_id, "V5", submitted=True)


def _still_held(
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    holder: str,
    note_id: str,
) -> Locator:
    """The Note found again (a fresh window: an open one does not refresh,
    row 23); "Assignee:" must read `holder` (the agent; V5's link, the user
    Note B was just assigned to), else nothing is written on it."""
    window = driver.find_note_again(guard, page, *login, note_id)
    if driver.read_assignee(window) != holder:
        raise PartialWrite("Note no longer with its holder", reason="NOTE_TAKEN")
    return window


# Stops


def _close_context(page: Page) -> None:
    """Abandons whatever is open; a failed close never hides the error."""
    try:
        page.context.close()
    except Exception:  # noqa: BLE001 - e.g. a dead event loop
        pass


def _stop(
    page: Page, error: BaseException, note_id: str, step: str, *, submitted: bool
) -> NoReturn:
    """Closes the browser context, then raises: before the first Submit,
    WriteNotStarted step V1, or before an older copy's Link, step V6
    (KillSwitch, GuardRefusal, ConfigError and a Ctrl+C keep their type);
    from it on, PartialWrite with `step`, the error's action and its cause
    (core/errors.py), except AccuracyBreach and
    GuardRefusal, which keep their type."""
    _close_context(page)
    if not submitted:
        if isinstance(error, KillSwitch | GuardRefusal | ConfigError):
            raise error
        if not isinstance(error, Exception):
            raise error  # nothing written; the run's stop path names the job
        known = error if isinstance(error, PoAgentError) else None
        reason = known.reason if known else None
        field = known.field if known else None
        if step == COPY_STEP:
            raise WriteNotStarted(
                "older copy not linked",
                reason=reason,
                field=field,
                note_id=note_id,
                step=step,
            ) from error
        raise WriteNotStarted(
            "Variation not started",
            reason=reason,
            field=field,
            note_id=note_id,
            step="V1",
        ) from error
    if isinstance(error, PartialWrite) and error.step == step:
        raise error  # before_variation's, already named
    if isinstance(error, GuardRefusal):
        raise GuardRefusal(
            "guard refused the action",
            action=error.action,
            reason=error.reason,
            note_id=note_id,
            step=step,
        ) from error
    if isinstance(error, AccuracyBreach):
        raise AccuracyBreach(
            "wrong value on read-back", field=error.field, note_id=note_id, step=step
        ) from error
    known = error if isinstance(error, PoAgentError) else None
    action = known.action if known else None
    reason = cause(error)
    field = known.field if known else None
    if step == COPY_STEP:  # the job itself is booked
        raise PartialWrite(
            "older copy not finished",
            action=action,
            reason=reason,
            field=field,
            note_id=note_id,
            step=step,
        ) from error
    raise PartialWrite(
        "Variation job not finished",
        action=action,
        reason=reason,
        field=field,
        note_id=note_id,
        step=step,
    ) from error


def _flush(log: RunLog | None, note_id: str, step: str) -> None:
    """Writes a finished step's guard actions with its own step name (the
    safe trace); a write that fails never stops the booking."""
    if log is None:
        return
    try:
        log.flush(note_id=note_id, step=step)
    except OSError:
        pass
