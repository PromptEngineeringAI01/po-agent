"""The client interface (task 9.4; ADR-003 decision 2; SPEC.md -> Client 2:
What is shared with B1, and what is Summit's).

`core/run.py` asks the run's client for every value that differs between
clients and imports no client package: `b1/client.py` implements it for
B1, `summit/client.py` for Summit (filled by tasks 9.9-9.14).
The CLI picks the client (`--client`, task 9.3). One member per difference
SPEC lists, nothing for a client not yet known (ADR-003's rule of three):

- the Note Pool filters to set, each read back (`filters`);
- the jobs, from list eligibility on the Note Pool rows (`jobs`; Summit's
  reads the Source cell once the driver reads it, 9.11): a job of one Note
  for B1 and Summit, of two for Agent 3 (`Job`, task 10.3), in the order
  the run works them; and the PO a NOTE line shows (`po_number`);
- the body rule (`body_rule`);
- the project rule: `mysys/` reads the Projects search, the project and its
  Tasks, the client judges them (`project_rule`);
- the decision, pure: its `Proceed` carries the Creator and the Documents
  file name (`decide`); the W2 Documents Type (`document_type`);
- where a Note taken and stopped before Submit goes back, given the
  assignee read before the take (`return_target`);
- the write path (`write_path`, task 10.3): B1's and Summit's the shared
  W1-W5 booker (`mysys/booker.py`), Agent 3's the Variation booker (10.10).
  The client names it; `core/run.py`, which imports `mysys/`, runs it.

A client whose jobs are two Notes (Agent 3, task 10.9) is a
`TwoNoteClient`: its decision takes both Notes (`decide_job`) and names
the target tasks the peek's project read settles on (`target_tasks`).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from po_agent.core.models import (
    Attachment,
    BodyRule,
    MySysLookup,
    NotePoolFilters,
    NotePoolRow,
    NoteSnapshot,
    Proceed,
    ProjectLookup,
    ProjectRule,
    Skip,
    TaskWithVariations,
    Upload,
)


@dataclass(frozen=True)
class EligibleNote:
    """A Note Pool row the client's list eligibility kept: its Note ID and
    the number its project is searched by. `title`: the row's Subject/Note
    cell, for a client whose decision reads the title there (Summit, task
    9.12; B1's step 0 reads it at the list and keeps ""). Untrusted page
    text: never printed, and not part of what names the Note."""

    note_id: str
    internal_no: str
    title: str = field(default="", compare=False, repr=False)


# The write paths (task 10.3): "task" is Create New Task, W1-W5, on the
# shared booker; "variation" is a Variation per target task, V1-V5 (SPEC.md
# -> Agent 3, The take and the writes; 10.10).
WritePath = Literal["task", "variation"]
TASK: WritePath = "task"
VARIATION: WritePath = "variation"


@dataclass(frozen=True)
class Job:
    """What the run works on as one: the Note its NOTE line names and its
    writes book (`note`: B1's and Summit's only Note; Agent 3's Note A, the
    PO) and, for a job of two Notes, the other one (`request_note`: Agent 3's
    Note B, the amended report request; SPEC.md -> Agent 3, Two Notes per
    job). Never the same Note twice. `older_copies` (Agent 3): the
    Note IDs of the job's older copies on the list, which the run remembers
    before it books the job and ignores from then on, then Links and Solves after it
    (Joey, 15 Dec 2026); `older_requests`: those that are request Notes;
    `solve_copies`: False when one may belong to another PO.
    `two_jobs` (Agent 3): a different older job may be listed beside it; the
    run opens neither and prints one NOTE line for a person."""

    note: EligibleNote
    request_note: EligibleNote | None = None
    older_copies: tuple[str, ...] = ()
    older_requests: tuple[str, ...] = ()
    solve_copies: bool = False
    two_jobs: bool = False

    def __post_init__(self) -> None:
        if (
            self.request_note is not None
            and self.request_note.note_id == self.note.note_id
        ):
            raise ValueError("a job's request is another Note")


def newest_first(found: Sequence[EligibleNote], cap: int) -> tuple[EligibleNote, ...]:
    """By Note ID as a number (a longer ID is newer), newest first, at most
    `cap`. With no state between runs, an old Note that always skips (e.g.
    PROJECT_NOT_FOUND) would otherwise take every run's cap; newest first,
    it is retried each run after the newer ones (decisions, 10 Nov 2026,
    newest first)."""
    ordered = sorted(
        found, key=lambda note: (len(note.note_id), note.note_id), reverse=True
    )
    return tuple(ordered[:cap])


def one_note_jobs(found: Sequence[EligibleNote]) -> tuple[Job, ...]:
    """B1's and Summit's jobs: one per eligible Note, newest first."""
    return tuple(Job(note) for note in newest_first(found, len(found)))


class Client(Protocol):
    """What the run loop asks a client (module docstring)."""

    def filters(self) -> NotePoolFilters:
        """The Note Pool filters the run sets and reads back."""
        ...

    def jobs(self, rows: Sequence[NotePoolRow]) -> tuple[Job, ...]:
        """List eligibility on every row, no click: the jobs in the order the
        run works them, which the run keeps (B1's older Notes take turns:
        `controls.run_order`)."""
        ...

    def po_number(self, note: EligibleNote) -> str:
        """The PO a NOTE line shows for this Note."""
        ...

    def body_rule(self, file_name: str) -> BodyRule:
        """Which text in the Note window is the email body, given the PDF's
        file name."""
        ...

    def project_rule(self) -> ProjectRule:
        """The match rule for the driver's project reads and W1's reopen."""
        ...

    def decide(
        self,
        snapshot: NoteSnapshot,
        note: EligibleNote,
        pdf: bytes | None,
        lookup: ProjectLookup,
    ) -> Skip | Proceed:
        """Every check on what the Note window showed, the PDF's bytes (None
        when none was downloaded) and the project `lookup` (called at most
        once, only when the Note and PDF checks pass). Pure: no browser."""
        ...

    def document_type(self) -> str:
        """W2's read-back: the Type of the new task's Documents row."""
        ...

    def return_target(self, original: str) -> str:
        """Where a Note taken and then skipped or stopped before Submit goes
        back, given `original`, "Assignee:" as read before the take: B1's
        pool whatever it read; Summit's original assignee as read (task
        9.13; the driver matches it against the Note window's lists)."""
        ...

    def write_path(self) -> WritePath:
        """Which booker writes a PROCEED: `TASK`, the shared W1-W5 booker, or
        "variation", Agent 3's (not built until 10.10)."""
        ...


class VariationTarget(Protocol):
    """One task a Variation is booked on: the task as the peek read it, the
    owner its Variation's Active Stage should have and what V3 does with
    it, "check", "assign" or "alert" (Agent 3's `VariationTarget`; Joey,
    14 Dec 2026)."""

    @property
    def task(self) -> TaskWithVariations: ...

    @property
    def stage_owner(self) -> str: ...

    @property
    def owner_step(self) -> str: ...


class JobProceed(Protocol):
    """A job of two Notes' PROCEED as the run loop and the Variation booker
    (`mysys/variation.py`, task 10.10) read it (Agent 3's
    `VariationProceed`, built only by its decision engine): the Note its
    NOTE line names, the other Note, the project and what each Variation
    is booked with: its Note (Note B's body) and its Client Documents
    (`uploads`: Note A's PDF, then each of Note B's files; decisions,
    18 Dec 2026). Never the shared `Proceed`, so it never reaches the
    W1-W5 booker."""

    @property
    def note_id(self) -> str: ...

    @property
    def request_note_id(self) -> str: ...

    @property
    def pln(self) -> str: ...

    @property
    def internal_no(self) -> str: ...

    @property
    def po_number(self) -> str: ...

    @property
    def request_body(self) -> str: ...

    @property
    def uploads(self) -> tuple[Upload, ...]: ...

    @property
    def targets(self) -> Sequence[VariationTarget]: ...

    @property
    def request_assignee(self) -> str: ...  # V5: who Note B goes to

    @property
    def solve_request_note(self) -> bool: ...  # V5: Note B Linked and Solved


@runtime_checkable
class TwoNoteClient(Client, Protocol):
    """A client whose jobs are two Notes (Agent 3, task 10.9; SPEC.md ->
    Agent 3, The peek): what the peek's project read settles on, and the
    decision on both Notes."""

    def target_tasks(self) -> tuple[str, ...]:
        """The task names the peek's Tasks read settles on and reads with
        their Variations (`driver.settled_variation_tasks`)."""
        ...

    def request_assignee(self) -> str:
        """The user the other Note goes to once the job is booked (V5)."""
        ...

    def same_pdf(self, one: bytes, other: bytes) -> bool:
        """Two PDFs that say the same, by every reader's text; False when
        one can't be read (an older copy of the job's Note, V6)."""
        ...

    def decide_job(
        self,
        note: NoteSnapshot,
        request: NoteSnapshot,
        job: Job,
        pdf: bytes | None,
        lookup: Callable[[], MySysLookup],
        *,
        request_files: Sequence[Attachment],
    ) -> Skip | JobProceed:
        """Every check on both Note windows as read (`note`: the job's Note,
        `request`: its other Note), the PDF's bytes (None when none was
        downloaded), the project `lookup` (called at most once) and the
        other Note's files as downloaded (none when none was). Pure."""
        ...
