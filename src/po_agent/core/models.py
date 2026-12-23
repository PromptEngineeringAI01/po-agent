"""Shared models: what MySys shows and what the booker takes, for every
client (ADR-003 decisions 2-3; SPEC.md -> Code style: pydantic at every
boundary). A client's own rules (B1's /048 PO, its readings) stay in its
package (`b1/models.py`)."""

import re
from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated, Any, Final, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, StrictStr, model_validator


class NotePoolRow(BaseModel):
    """One Note Pool list row as read from the page, cells as shown.

    Cell text is untrusted page data: it never goes to run output.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    note_id: StrictStr = Field(min_length=1)  # the row's ID cell (row 05)
    subject_note: StrictStr  # title and body joined (row 01)
    project: StrictStr  # "---" when not linked
    assignee: StrictStr
    # The Source cell, the sender's bare address (row 01); None when the
    # read didn't ask for it (B1's reads; Summit's eligible read does, 9.11).
    source: StrictStr | None = None
    # The Date cell, as shown ("1 Dec 2026 09:15"): the email's received
    # time (Joey, decisions, 1 Dec 2026). Read beside Source when the list
    # has the column (task 10.5, Agent 3's latest sent); else None.
    date: StrictStr | None = None


class SkipReason(StrEnum):
    """Skip reasons: docs/specs/spec.md section 3 (no Claude reasons since
    decisions, 2 Nov 2026), Summit's three (SPEC.md -> Client 2, Decision
    checks; task 9.9) and Agent 3's (SPEC.md -> Agent 3, Decision checks;
    tasks 10.4, 10.7, 10.9). The trace's closed outcome set follows."""

    PROJECT_NOT_FOUND = "PROJECT_NOT_FOUND"
    NO_PDF = "NO_PDF"
    MULTIPLE_PDFS = "MULTIPLE_PDFS"
    PDF_UNREADABLE = "PDF_UNREADABLE"
    NOT_B1 = "NOT_B1"
    NOT_COMPACTION = "NOT_COMPACTION"
    PO_MISMATCH = "PO_MISMATCH"
    READERS_DISAGREE = "READERS_DISAGREE"
    PROJECT_AMBIGUOUS = "PROJECT_AMBIGUOUS"
    NOTE_ALREADY_LINKED = "NOTE_ALREADY_LINKED"
    ADDRESS_MISMATCH = "ADDRESS_MISMATCH"
    ADDRESS_UNVERIFIABLE = "ADDRESS_UNVERIFIABLE"
    DUPLICATE_TASK = "DUPLICATE_TASK"
    UNEXPECTED_SCREEN = "UNEXPECTED_SCREEN"  # before any write
    PARTIAL_WRITE = "PARTIAL_WRITE"  # after Submit; not a final skip
    COMPANY_UNKNOWN = "COMPANY_UNKNOWN"  # Summit: a name not in the table
    # No longer given (decisions, 17 Dec 2026); kept, older traces hold it.
    COMPANY_MISMATCH = "COMPANY_MISMATCH"
    CREATOR_UNKNOWN = "CREATOR_UNKNOWN"  # Summit: no creator to write
    NOT_RECERTIFICATION = "NOT_RECERTIFICATION"  # Agent 3: not case a, b or c
    TASK_NOT_FOUND = "TASK_NOT_FOUND"  # Agent 3: no single target task
    NO_VARIATION_BUTTON = "NO_VARIATION_BUTTON"  # Agent 3: no Variation button
    OWNER_UNKNOWN = "OWNER_UNKNOWN"  # Agent 3: Site Classification Owner
    NO_REQUEST_BODY = "NO_REQUEST_BODY"  # Agent 3: Note B's body empty or unreadable


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class NoteSnapshot(Frozen):
    """The Note window as read: page text, untrusted, never in run output."""

    note_id: str = Field(min_length=1)
    title: str
    body: str
    attachment_names: tuple[str, ...]
    project_linked: bool  # False only when the window shows Link to Project
    # "Assignee:" as read on opening: the original assignee Summit's peek
    # keeps (task 9.12); "" where the run doesn't keep it (B1's).
    assignee: str = ""


class OneIframeBody(Frozen):
    """A body rule (Summit's; SPEC.md -> Client 2, The take and the booking:
    Email body): the Note's body is the one iframe in its window whose
    body text is not empty, waited for up to the load wait; none, still
    empty after it, or more than one -> UNEXPECTED_SCREEN. B1's rule is a
    pattern its body ends with (`b1/decision.body_rule`)."""


# Which text in the Note window is its body: B1's pattern or Summit's iframe.
BodyRule = re.Pattern[str] | OneIframeBody


class SearchRow(Frozen):
    """One Projects search row, cells as shown. `status`: its Status cell
    ("" when the column isn't shown); Summit's Agent 2 drops a Cancelled
    row (decisions, 4 Dec 2026)."""

    pln: str
    client_ref_no: str
    company: str
    status: str = ""


COMPACTION_TEST: Final = "Compaction Test"  # MySys's task name (row 07)
BASE_CUT: Final = "Base Cut Inspection"  # Summit only (decisions, 17 Dec 2026)


class CompactionTask(Frozen):
    """One Compaction Test task on the project, as the task table shows it."""

    task_no: str
    status: str


class TaskPo(Frozen):
    """A live task's PO Number (a Compaction Test's, or a Base Cut
    Inspection's for a Summit PO that orders one) as its detail shows it
    (screen-map row 19), whitespace collapsed. A task with no TaskPo was not
    read, or shows none (decisions, 15 Dec 2026)."""

    task_no: str = Field(pattern=r"^tsk_[0-9]+$")
    po_number: str = Field(min_length=1)


# The tasks the shared booker can make.
type TaskName = Literal["Compaction Test", "Base Cut Inspection"]


class NewTask(Frozen):
    """One task the booker is to make, and the project's tasks of that name
    the decision saw: `existing_task_nos`, all of them (the new one is none
    of these), and `other_pos`, the live ones, each read with another PO (the
    recheck before its form allows no other live one)."""

    name: TaskName
    existing_task_nos: tuple[Annotated[str, Field(pattern=r"^tsk_[0-9]+$")], ...] = ()
    other_pos: tuple[TaskPo, ...] = ()

    @model_validator(mode="after")
    def _other_po_tasks_exist(self) -> Self:
        if not {po.task_no for po in self.other_pos} <= set(self.existing_task_nos):
            raise ValueError("other_pos are not of existing_task_nos")
        return self


class ProjectTask(Frozen):
    """One task of any name on the project, as the Tasks table shows it:
    its header row "(tsk_<n>) | <name>" and its details row's Task Creator
    and Status cells (row 07; task 9.8). Cells as shown ("---" or empty
    too): a client judges them."""

    task_no: str = Field(pattern=r"^tsk_[0-9]+$")
    name: str
    status: str
    task_creator: str


class CreatorRow(Frozen):
    """One task or Variation, with or without a Task Name in its header, as
    Summit's previous-task rule reads it (Joey, 23 Dec 2026): its number and
    its details row's Lodged By, Task Creator and Status cells as shown. All
    three empty: its details row was not readable."""

    task_no: str = Field(pattern=r"^tsk_[0-9]+$")
    lodged_by: str
    task_creator: str
    status: str


class VariationSubRow(Frozen):
    """One Variation under a task, as the Tasks table shows it: its header
    row "(tsk_<n> Variation)" and its details row's Lodged By and Task
    Creator cells (screen-map row 35; task 10.6). Empty when its details
    row is missing (unknown)."""

    task_no: str = Field(pattern=r"^tsk_[0-9]+$")
    lodged_by: str
    task_creator: str


class StageCertifier(Frozen):
    """A target task's Stage Table read at Agent 3's peek (Joey, 14 Dec
    2026; screen-map row 19): the Completed By of its "Certify Analysis"
    row, whitespace collapsed; "" when it has no such row or the cell is
    blank."""

    task_no: str = Field(pattern=r"^tsk_[0-9]+$")
    completed_by: str


class TaskWithVariations(ProjectTask):
    """A top-level task as Agent 3 reads it (SPEC.md -> Agent 3, Decision
    checks, V1, V2; task 10.6): its details row's Owner (empty: unknown),
    whether its header shows a Variation button, and its Variation sub-rows
    in table order."""

    owner: str
    variation_button: bool
    variations: tuple[VariationSubRow, ...]


class MySysLookup(Frozen):
    """The read-only project lookup (steps 8-10), values as MySys shows them.

    The project fields are empty when no single project was opened.
    """

    search_rows: tuple[SearchRow, ...]
    more_pages: bool  # a second results page exists
    project_internal_no: str = ""  # the project's Client Internal No.
    address: str = ""  # the project's one Address string, unparsed
    # The Client block's Project Creator, and every task and Variation with
    # its creator (None: not read, or not all the task select lists), read
    # only for a rule that asks (ProjectRule.reads_project_creator: Summit's
    # Agent 2, 4 and 23 Dec 2026).
    project_creator: str = ""
    creator_rows: tuple[CreatorRow, ...] | None = None
    # Every task in table order (task 9.8); `tasks` are its Compaction Test
    # ones (B1's duplicate check), derived when left out.
    project_tasks: tuple[ProjectTask, ...] = ()
    tasks: tuple[CompactionTask, ...] = ()
    # The PO Number each live one shows on its detail (`mysys.task_po`), read
    # only for a rule that asks (ProjectRule.reads_task_pos: Summit's Agent
    # 2), for the task names the decision asked for; a live task not here was
    # not read. Empty for W1's reopen.
    task_pos: tuple[TaskPo, ...] = ()
    # Agent 3's Tasks read of the same table (task 10.6,
    # `mysys.tasks.tasks_with_variations`), which its decision judges (10.7);
    # empty for B1 and Summit, and for Agent 3 until its peek fills it (10.9).
    variation_tasks: tuple[TaskWithVariations, ...] = ()
    # Agent 3's peek: each target task's Certify Analysis person, read from
    # its Stage Table (`mysys.stage_table`); a target task not here was not
    # read. Empty for B1 and Summit.
    certified_by: tuple[StageCertifier, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _compaction_from_every_task(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("project_tasks") and "tasks" not in data:
            every = [ProjectTask.model_validate(t) for t in data["project_tasks"]]
            return {**data, "tasks": _compaction(every)}
        return data

    @model_validator(mode="after")
    def _same_rows(self) -> Self:
        if self.project_tasks and self.tasks != _compaction(self.project_tasks):
            raise ValueError("tasks are not the Compaction Test project_tasks")
        return self


def _compaction(project_tasks: Sequence[ProjectTask]) -> tuple[CompactionTask, ...]:
    """The Compaction Test tasks, one per number (the last row's status), as
    the task number -> status read before 9.8."""
    statuses = {t.task_no: t.status for t in project_tasks if t.name == COMPACTION_TEST}
    return tuple(CompactionTask(task_no=n, status=s) for n, s in statuses.items())


# A part of the site address a booking may differ in from MySys's.
AddressField = Literal["lot", "street_number"]


class Proceed(Frozen):
    """Step 11: the only input the booker takes. Every value is checked here
    again, so a malformed decision can't reach a write. MySys's own formats
    are checked here; a client's PO and file-name rules in its subclass
    (`b1.models.B1Proceed`), and only a client's decision engine builds one.

    `creator` is the Create New Task form's Creator, set at W1 and read back
    at W1 and W2 (ADR-003 decision 3; a client rule, never a constant in
    `mysys/`)."""

    note_id: str = Field(min_length=1)
    internal_no: str = Field(min_length=1)
    pln: str = Field(pattern=r"^pln_[0-9]+$")
    po_number: str = Field(min_length=1)
    email_body: str = Field(min_length=1, repr=False)  # the Note's body
    pdf_file_name: str = Field(min_length=1)
    pdf_bytes: bytes = Field(min_length=1, repr=False)
    # The project's Compaction Test task numbers at step 10, for W2.
    existing_task_nos: tuple[Annotated[str, Field(pattern=r"^tsk_[0-9]+$")], ...]
    # Those of them not Cancelled at step 10, each with the other PO read on
    # it: the only ones W1 may find live, and it reads each PO again
    # (decisions, 15 Dec 2026). None for B1.
    other_pos: tuple[TaskPo, ...] = ()
    creator: str = Field(min_length=1)
    # The creator is one the project showed, not the client file's (Summit's
    # previous-task rows; B1: never). It may be someone who left, so W1 skips
    # only this Note when the form doesn't offer it (decisions, 23 Dec 2026).
    creator_from_project: bool = False
    # What the PDF's address differs in from the project's, for the run to
    # print (B1; decisions, 17 Dec 2026). Always empty for Summit.
    address_differs: tuple[AddressField, ...] = ()

    @model_validator(mode="after")
    def _other_po_tasks_exist(self) -> Self:
        if not set(self.other_po_task_nos) <= set(self.existing_task_nos):
            raise ValueError("other_pos are not of existing_task_nos")
        return self

    @property
    def other_po_task_nos(self) -> tuple[str, ...]:
        return tuple(po.task_no for po in self.other_pos)

    @property
    def new_tasks(self) -> tuple[NewTask, ...]:
        """The tasks to make, in order: the one Compaction Test. A client
        that makes others overrides it (`SummitProceed`)."""
        return (self._compaction_task(),)

    def _compaction_task(self) -> NewTask:
        return NewTask(
            name=COMPACTION_TEST,
            existing_task_nos=self.existing_task_nos,
            other_pos=self.other_pos,
        )

    @property
    def settle_names(self) -> tuple[str, ...]:
        """The task names whose rows must match the task select before the
        Tasks table counts as read (`driver.settled_project_tasks`)."""
        return (COMPACTION_TEST,)

    @property
    def document_names(self) -> tuple[str, ...]:
        """The names the Documents block (W1) and the task's own document
        block (W2) may show the uploaded PDF as: its own name only. A client
        whose uploads MySys renames widens it (`SummitProceed`)."""
        return (self.pdf_file_name,)


class ProjectLookup(Protocol):
    """The project read in MySys a client's decision may ask for: the live
    tasks of `task_names` get their PO Numbers read (for a rule that
    `reads_task_pos`)."""

    def __call__(self, task_names: Sequence[str] = ...) -> MySysLookup: ...


class NotePoolFilters(Frozen):
    """The Note Pool filters a client's run sets, each read back; every
    other filter stays at its default (screen-map rows 01, 27). A client
    value (ADR-003 decision 3): `mysys/` holds none. B1 sets its pool;
    Summit sets Source and leaves Assigned Pool at its default (task 9.11).
    With `source` set, the run's read takes the Source column too. `search`:
    text typed into Search/filter after the filters, read back before any
    row (B1 on live: /048; decisions, 7 Dec 2026)."""

    pool: str | None = Field(None, min_length=1)  # Assigned Pool; None: default
    source: str | None = Field(None, min_length=1)  # Source; None: default
    locked: Literal["Locked", "Unlocked"]  # Locked/Unlocked
    search: str | None = Field(None, min_length=1)  # Search/filter; None: empty


class Skip(Frozen):
    reason: SkipReason

    @property
    def retryable(self) -> bool:
        """Section 3: only PROJECT_NOT_FOUND is retried (final in the MVP)."""
        return self.reason is SkipReason.PROJECT_NOT_FOUND


class ProjectRule(Protocol):
    """A client's project match rule (ADR-003 decision 3): `mysys/` reads
    the Projects search and the project, the client judges them."""

    @property
    def reads_project_creator(self) -> bool:
        """The project reads also fill `MySysLookup.project_creator` and
        `MySysLookup.creator_rows`."""
        ...

    @property
    def reads_task_pos(self) -> bool:
        """Step 10's lookup also fills `MySysLookup.task_pos`, and W1's
        reopen reads the same tasks' PO Numbers again."""
        ...

    def match(
        self, rows: Sequence[SearchRow], more_pages: bool, internal_no: str
    ) -> Skip | str:
        """Step 8: the pln to open from page 1's search rows, else a Skip
        (nothing is opened)."""
        ...

    def judge(self, lookup: MySysLookup, internal_no: str) -> Skip | str:
        """The opened project still passes: its pln, else a Skip."""
        ...

    def recheck(self, lookup: MySysLookup, proceed: Proceed) -> bool:
        """W1's reopen: the opened project still gives what the decision
        took from it beyond its pln and Compaction Test tasks (Summit: a
        previous-task row's creator; B1: nothing more)."""
        ...
