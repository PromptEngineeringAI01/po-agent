"""The booker: W1-W5 with read-back (SPEC.md -> MySys screen rules;
docs/specs/spec.md §6). Tasks 4.1-4.4 build them.

`book()` takes only a `Proceed` from the decision engine, for the Note in
hand. It reuses the demo's proven steps (mysys/booking.py) but never its
snapshots (page text on disk) or its retried opening clicks for a committing
click. Every page action goes through the guard.

W1: `before_write(note_id, "W1")` (the assignee check reloads, so step 10's
project window is gone) -> the project reopened by its pln and checked again
-> Create New Task: the Proceed's Creator, - Compaction Test, PO Number,
the PDF to Documents from memory (D2; the task's own Client Documents,
decisions, 12 Nov 2026), Note = the email body -> the full read-back.
Nothing is submitted in W1: any problem once the form is open closes the
browser context, which abandons the form (the upload is saved only by
Submit, M0b.2), and is WriteNotStarted.

W2: `before_write(note_id, "W2")` (no assignee check, D7; a stop here closes
the context, nothing submitted) -> Submit, the partial-write line -> the one
new Compaction Test task (row 10) -> its detail screen, opened from its own
details row and read back (row 19) -> back to the project, its Documents
section for the new task -> Tasks. From the Submit click on, every error is
PartialWrite (a Ctrl+C or other BaseException too), except AccuracyBreach
and GuardRefusal, which keep their type; each carries step W2. With one
of those three types, step W2 tells the run loop the task may exist (4.5:
never returned to the pool); W2's `before_write` errors also say W2 but
come before the click.

W3: `before_write(note_id, "W3")` (no assignee check, D7; a kill switch here
is already PartialWrite, 3.5) -> Hold in the new task's own header row -> the
dialog headed `Hold Task: <new task>` -> the note typed, no checkbox touched
-> every check read (row 11) -> the dialog's own Hold, once -> the row read
back with Un-Hold and an On-hold Status holding the note (row 12). Every
error closes the browser context (an open dialog is abandoned unconfirmed)
and is PartialWrite, except AccuracyBreach and GuardRefusal, which keep their
type; each carries step W3.

A Summit PO can order a Base Cut Inspection besides the compaction, or alone
(Joey, 17 Dec 2026; SPEC.md -> Client 2, Base Cut Inspection): the
Proceed's `new_tasks`, in order. The first is made in W1 and W2 whatever it
is; only a compaction has a W3. A Base Cut Inspection made second has C1 (all
of W1 again, for it) and C2 (all of W2). Either way C3 then checks, or
assigns, its owner pool (`mysys/stage_pool.py`); another owner there calls
`on_owner_mismatch` and stops nothing. C1-C3 come after a Submit, so every
stop in them closes the browser context and is PartialWrite, except
AccuracyBreach and GuardRefusal, which keep their type.

W4: `before_write(note_id, "W4")` (the assignee check, D7: any failure is
PartialWrite) -> back to the Note window as row 25 maps it (reload, the Note
ID under All Pools, the row whose ID equals it, opened: Send Email is ticked
again) -> Send Email unticked and read back -> Link to Project -> Choose
Project: the pln searched (Enter) -> Send Email read back again -> the one
cell named exactly the pln, once (row 20) -> the project button reads the
pln (another pln: AccuracyBreach) and Status still starts Pending.

W5: `before_write(note_id, "W5")` (no assignee check, D7) -> Send Email
read back unticked -> Solved, once -> "Solved by <agent>", Solved disabled,
a new "Status changed ... Pending to Solved" log line (row 14) -> the Note
ID searched again under Status Pending: no row whose ID equals it.

W4 and W5 errors close the browser context and carry their step:
PartialWrite, except AccuracyBreach and GuardRefusal, which keep their type.
Pending, Discard, Change Project and Unlink are never targeted.
"""

from collections.abc import Callable
from typing import NoReturn

from playwright.sync_api import Locator, Page

from po_agent.core import output
from po_agent.core.controls import Controls
from po_agent.core.errors import (
    AccuracyBreach,
    GuardRefusal,
    PartialWrite,
    PoAgentError,
    TaskFormDiffers,
    WriteNotStarted,
    cause,
)
from po_agent.core.models import (
    BASE_CUT,
    COMPACTION_TEST,
    NewTask,
    Proceed,
    ProjectRule,
)
from po_agent.core.runlog import RunLog
from po_agent.mysys import booking, driver, stage_pool
from po_agent.mysys.guard import ActionGuard

# The steps built so far; `stop_after` must name one of them.
BUILT = ("W1", "W2", "W3", "C1", "C2", "C3", "W4", "W5")


def book(
    proceed: Proceed,
    *,
    note_id: str,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    project_rule: ProjectRule,
    document_type: str,
    stop_after: str,
    log: RunLog | None = None,
    on_held: Callable[[str], None] | None = None,
    base_cut_owner_pool: str | None = None,
    on_owner_mismatch: Callable[[], None] | None = None,
) -> str | None:
    """Books the Note `note_id` (the one the run loop holds) as `proceed`
    decided, up to and including `stop_after` (a step this booking doesn't
    have: up to the one before it). Returns the new task number once W2 has
    run; with two tasks, both joined by "/", the compaction's first. With
    `log`, W4's and W5's Send Email read-backs are
    `email_notification_unticked` events (5.2). `on_held` is called with the
    compaction's number once W3 has read it back On Hold; an error in it is
    a PartialWrite at W3. `base_cut_owner_pool` is a new Base Cut
    Inspection's owner (needed to make one); `on_owner_mismatch` is called
    when C3 doesn't end with it. `project_rule` is the client's project match
    rule for W1's and C1's reopen; `document_type` is W2's and C2's expected
    Type in the project's Documents tab (from the profile). The Creator and
    the expected Documents file name come from the Proceed."""
    if not isinstance(proceed, Proceed):
        raise TypeError("book() takes only a Proceed from decide()")
    if stop_after not in BUILT:
        raise ValueError("stop_after must be W1-W5 or C1-C3")
    if proceed.note_id != note_id:
        raise WriteNotStarted("decision is for another Note", step="W1")
    first, *more = proceed.new_tasks  # the base cut last
    base_cut = proceed.new_tasks[-1].name == BASE_CUT
    if base_cut and base_cut_owner_pool is None:
        raise WriteNotStarted("no owner pool for the Base Cut", step="W1")

    def past(step: str) -> bool:
        """The booking goes on into `step`."""
        return BUILT.index(stop_after) >= BUILT.index(step)

    project, form = _w1(proceed, first, guard, page, login, controls, project_rule)
    _flush(log, note_id, "W1")
    if not past("W2"):
        return None
    task_no = _w2(
        proceed, first, guard, page, controls, agent, project, form, document_type
    )
    _flush(log, note_id, "W2")
    made = [task_no]
    if first.name == COMPACTION_TEST and past("W3"):
        _w3(proceed, guard, page, controls, task_no)
        try:
            _flush(log, note_id, "W3")
            if on_held is not None:
                on_held(task_no)
        except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
            _stop_after_submit(page, error, note_id, "W3")
    for task in more:
        if not past("C1"):
            break
        step = "C1"
        try:
            project, form = _w1(
                proceed, task, guard, page, login, controls, project_rule, step
            )
            _flush(log, note_id, step)
            if not past("C2"):
                break
            step = "C2"
            made.append(
                _w2(
                    proceed,
                    task,
                    guard,
                    page,
                    controls,
                    agent,
                    project,
                    form,
                    document_type,
                    step,
                )
            )
            _flush(log, note_id, step)
        except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
            _stop_after_submit(page, error, note_id, step)
    if base_cut and base_cut_owner_pool is not None and past("C3"):
        try:
            controls.before_write(note_id, "C3")
            project = booking.project_window(page, proceed.pln)
            is_pool = stage_pool.set_owner_pool(
                guard,
                page,
                project,
                made[-1],
                creator=proceed.creator,
                pool=base_cut_owner_pool,
            )
            _flush(log, note_id, "C3")
            if not is_pool and on_owner_mismatch is not None:
                on_owner_mismatch()
        except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
            _stop_after_submit(page, error, note_id, "C3")
    numbers = "/".join(made)
    if not past("W4"):
        return numbers
    window = _w4(proceed, guard, page, login, controls, log)
    _flush(log, note_id, "W4")
    if not past("W5"):
        return numbers
    _w5(proceed, guard, page, login, controls, agent, window, log)
    _flush(log, note_id, "W5")
    return numbers


def _close_context(page: Page) -> None:
    """Abandons whatever is open; a failed close never hides the error the
    caller is about to raise."""
    try:
        page.context.close()
    except Exception:  # noqa: BLE001 - e.g. a dead event loop
        pass


def _w1(
    proceed: Proceed,
    task: NewTask,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    project_rule: ProjectRule,
    step: str = "W1",
) -> tuple[Locator, Locator]:
    """W1 for `task`; C1 is the same for the second one. On a Note that
    makes a Base Cut Inspection a form not as expected is TaskFormDiffers,
    which skips only that Note (Joey, 17 Dec 2026; C1's becomes a partial
    write in `book`)."""
    skips = any(each.name == BASE_CUT for each in proceed.new_tasks)
    note_id = proceed.note_id
    controls.before_write(note_id, step)
    project = driver.reopen_project(
        guard, page, *login, proceed, project_rule, task=task
    )
    try:
        form = booking.open_task_form(guard, page, project)
        booking.fill_task_form(
            guard,
            form,
            proceed.po_number,
            proceed.email_body,
            proceed.pdf_file_name,
            proceed.pdf_bytes,
            creator=proceed.creator,
            filed_as=proceed.document_names,
            name=task.name,
            look_first=skips,
        )
    except Exception as error:
        _close_context(page)  # abandons the form: nothing is saved
        if isinstance(error, GuardRefusal):
            raise
        if skips:
            known = error if isinstance(error, PoAgentError) else None
            raise TaskFormDiffers(
                "task form not as expected, Note skipped",
                action=known.action if known else None,
                field=known.field if known else None,
                reason=cause(error),
                note_id=note_id,
                step=step,
            ) from error
        if isinstance(error, WriteNotStarted):
            raise
        raise WriteNotStarted(
            "Create New Task not filled", note_id=note_id, step=step
        ) from error
    return project, form


def _w2(
    proceed: Proceed,
    task: NewTask,
    guard: ActionGuard,
    page: Page,
    controls: Controls,
    agent: str,
    project: Locator,
    form: Locator,
    document_type: str,
    step: str = "W2",
) -> str:
    """W2 for `task`; C2 is the same for the second one."""
    note_id = proceed.note_id
    try:
        controls.before_write(note_id, step)
    except Exception:
        _close_context(page)  # abandons the filled form: nothing submitted
        raise
    # The partial-write line: from here on the task may exist in MySys.
    try:
        booking.submit_task(guard, form)
        task_no = booking.new_task_after_submit(
            form, project, set(task.existing_task_nos), name=task.name
        )
        details = booking.check_new_task_row(
            project, task_no, agent, creator=proceed.creator, name=task.name
        )
        booking.open_task_detail(guard, project, details, creator=proceed.creator)
        window = booking.check_task_detail(
            page,
            task_no,
            proceed.po_number,
            proceed.email_body,
            agent,
            creator=proceed.creator,
            name=task.name,
        )
        # Read here, before leaving the task detail; it counts only if the
        # project's Documents tab shows nothing (issue 268).
        task_documents = booking.task_documents_shown(
            page,
            window,
            proceed.pdf_file_name,
            document_type,
            filed_as=proceed.document_names,
        )
        booking.back_to_project(guard, page, window, proceed.pln)
        fallback = booking.check_project_document(
            guard,
            page,
            proceed.pln,
            task_no,
            proceed.pdf_file_name,
            document_type,
            filed_as=proceed.document_names,
            task_documents=task_documents,
            name=task.name,
        )
        if fallback:  # one line, no identifier (decisions, 7 Dec 2026)
            output.info(
                "W2: document read on the task's own block (Documents tab empty)"
            )
        return task_no
    except GuardRefusal as error:
        raise GuardRefusal(
            "guard refused the action",
            action=error.action,
            reason=error.reason,
            note_id=note_id,
            step=step,
        ) from error
    except AccuracyBreach as error:
        raise AccuracyBreach(
            "wrong value on read-back", field=error.field, note_id=note_id, step=step
        ) from error
    except PoAgentError as error:
        raise PartialWrite(
            "task not read back after Submit",
            reason=error.reason,
            note_id=note_id,
            step=step,
        ) from error
    except BaseException as error:  # Ctrl+C too: the task may exist
        raise PartialWrite(
            "task not read back after Submit", note_id=note_id, step=step
        ) from error


def _w3(
    proceed: Proceed,
    guard: ActionGuard,
    page: Page,
    controls: Controls,
    task_no: str,
) -> None:
    note_id = proceed.note_id
    try:
        controls.before_write(note_id, "W3")  # PartialWrite here (3.5)
        project = booking.project_window(page, proceed.pln)
        dialog = booking.open_hold(guard, page, project, task_no)
        booking.fill_hold(guard, dialog)
        booking.confirm_hold(guard, page, dialog)
        booking.check_on_hold(project, task_no)
    except BaseException as error:  # Ctrl+C too
        _close_context(page)  # an open Hold dialog is abandoned unconfirmed
        if isinstance(error, GuardRefusal):
            raise GuardRefusal(
                "guard refused the action",
                action=error.action,
                reason=error.reason,
                note_id=note_id,
                step="W3",
            ) from error
        if isinstance(error, AccuracyBreach):
            raise AccuracyBreach(
                "wrong value on read-back",
                field=error.field,
                note_id=note_id,
                step="W3",
            ) from error
        if isinstance(error, PoAgentError):
            raise PartialWrite(
                "task not held",
                reason=error.reason,
                field=error.field,
                note_id=note_id,
                step="W3",
            ) from error
        raise PartialWrite("task not held", note_id=note_id, step="W3") from error


def _stop_after_submit(
    page: Page, error: BaseException, note_id: str, step: str
) -> NoReturn:
    """C1-C3, W4 and W5, and after W3's read-back: closes the browser context
    (an open form or Choose Project is abandoned), then raises the error with
    its step: PartialWrite, except AccuracyBreach and GuardRefusal, which
    keep their type. A PartialWrite that already names the step
    (before_write's) is raised as it is. The new PartialWrite names the
    error's action and its cause (core/errors.py)."""
    _close_context(page)
    if isinstance(error, PartialWrite) and error.step == step:
        raise error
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
    if step in ("C1", "C2"):
        raise PartialWrite(
            "Base Cut not made after the compaction",
            action=known.action if known else None,
            reason=cause(error),
            field=known.field if known else None,
            note_id=note_id,
            step=step,
        ) from error
    raise PartialWrite(
        "Note not linked and solved",
        action=known.action if known else None,
        reason=cause(error),
        field=known.field if known else None,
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


def _w4(
    proceed: Proceed,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    log: RunLog | None,
) -> Locator:
    note_id = proceed.note_id
    try:
        controls.before_write(note_id, "W4")  # the assignee check (D7)
        window = driver.find_note_again(guard, page, *login, note_id)  # row 25
        booking.link_project(guard, page, window, proceed.pln, log=log, note_id=note_id)
        return window
    except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
        _stop_after_submit(page, error, note_id, "W4")


def _w5(
    proceed: Proceed,
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    controls: Controls,
    agent: str,
    window: Locator,
    log: RunLog | None,
) -> None:
    note_id = proceed.note_id
    try:
        controls.before_write(note_id, "W5")  # no assignee check (D7)
        before = driver.log_line_count(window)
        booking.mark_solved(guard, window, agent, log=log, note_id=note_id)
        booking.check_solved_log(window, before)
        driver.gone_from_pending(guard, page, *login, note_id)
    except BaseException as error:  # noqa: BLE001 - Ctrl+C too; this raises
        _stop_after_submit(page, error, note_id, "W5")
