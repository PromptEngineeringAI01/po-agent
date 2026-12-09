"""Agent 3's own models (task 10.7; SPEC.md -> Agent 3: Summit variations,
Decision checks and skip reasons, The take and the writes)."""

from typing import Self

from pydantic import Field, model_validator

from po_agent.core.models import Frozen, TaskWithVariations
from po_agent.mysys.tasks import CANCELLED
from po_agent.summit.models import PO_PATTERN, filed_names
from po_agent.summit_variation.reader_rules import Case

# The target tasks' exact names (SPEC.md -> Agent 3, Decision checks).
RESIDENTIAL_ANALYSIS = "Residential Analysis"
SITE_CLASSIFICATION = "Site Classification & Footing Details"
# Each case's target tasks in write order (Joey's: Site Classification
# first, then Residential Analysis; case c, Joey, 9 Dec 2026: "create
# variation under Site Classification & Footing Details").
TARGETS_BY_CASE: dict[Case, tuple[str, ...]] = {
    Case.A: (SITE_CLASSIFICATION, RESIDENTIAL_ANALYSIS),
    Case.B: (RESIDENTIAL_ANALYSIS,),
    Case.C: (SITE_CLASSIFICATION,),
}


class VariationTarget(Frozen):
    """One task a Variation is booked on: the task exactly as the peek read
    it (number, name, status, Task Creator, Owner, Variation button and its
    Variation sub-rows; V1 rechecks them, V2 looks for a sub-row not there
    then) and the stage owner its new Variation's Active Stage goes to (V3).
    `keep_stage_owner`: the stage owner is a pool, the Site Classification
    task's own Owner, and V3 only reads it, pressing nothing (Joey, 8 Dec
    2026: "A 留給 pool"). Checked again here, so a malformed target can't
    reach a write."""

    task: TaskWithVariations
    stage_owner: str = Field(min_length=1)
    keep_stage_owner: bool = False

    @model_validator(mode="after")
    def _bookable(self) -> Self:
        task = self.task
        if task.name not in (SITE_CLASSIFICATION, RESIDENTIAL_ANALYSIS):
            raise ValueError("not a target task")
        if not task.status.strip() or task.status.strip() == CANCELLED:
            raise ValueError("task status unknown or Cancelled")
        if not task.variation_button:
            raise ValueError("task shows no Variation button")
        if not self.stage_owner.strip():
            raise ValueError("stage owner names nobody")
        if task.name == SITE_CLASSIFICATION and self.stage_owner != task.owner:
            raise ValueError("Site Classification's stage owner is not its Owner")
        if self.keep_stage_owner and task.name != SITE_CLASSIFICATION:
            raise ValueError("only Site Classification's stage owner is kept")
        return self


class VariationProceed(Frozen):
    """Agent 3's PROCEED, the only input its Variation writes take (V1-V5):
    built only by `summit_variation/decision.py`, every value checked again
    here. Not the shared `core.models.Proceed`: Agent 3 creates no task, so
    a `VariationProceed` can never reach the shared W1-W5 booker (`book()`
    takes only a `Proceed`)."""

    note_id: str = Field(min_length=1)  # Note A, the PO: Linked and Solved
    request_note_id: str = Field(min_length=1)  # Note B: assigned (V5)
    case: Case
    pln: str = Field(pattern=r"^pln_[0-9]+$")
    internal_no: str = Field(pattern=r"^[0-9]{6}$")  # the client ref
    po_number: str = Field(pattern=PO_PATTERN)  # the full PO: V1's PO Number
    # Note B's body as read (line breaks kept): each Variation's Note.
    request_body: str = Field(min_length=1, repr=False)
    # Note A's PDF: each Variation's Client Documents.
    pdf_file_name: str = Field(pattern=r"^.+\.(?i:pdf)$")
    pdf_bytes: bytes = Field(min_length=1, repr=False)
    targets: tuple[VariationTarget, ...]  # in write order
    # V5: who Note B goes to. Cases a and b: the client file's
    # `request_note_assignee`, a user. Case c: its Site Classification
    # task's Owner as peeked (Joey, 9 Dec 2026: "depend on previous owner of
    # the Site Classification & Footing Details"); a pool Owner, that pool
    # in the Pool list (Joey: "same as that").
    request_assignee: str = Field(min_length=1)
    request_assignee_is_pool: bool = False

    @property
    def document_names(self) -> tuple[str, ...]:
        """The names Client Documents may show the PDF as: Summit's - / _
        rule (V1's read-back, V2's detail)."""
        return filed_names(self.pdf_file_name)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.request_note_id == self.note_id:
            raise ValueError("Note B is Note A")
        if self.po_number.split("/")[0] != self.internal_no:
            raise ValueError("internal_no is not the PO before its first /")
        names = tuple(target.task.name for target in self.targets)
        if names != TARGETS_BY_CASE[self.case]:
            raise ValueError("targets are not the case's, in write order")
        if len({target.task.task_no for target in self.targets}) != len(names):
            raise ValueError("one task twice")
        if self.request_assignee.strip() != self.request_assignee:
            raise ValueError("Note B's assignee has spaces around it")
        if self.case is Case.C:
            (site,) = self.targets
            if self.request_assignee != site.task.owner:
                raise ValueError("case c's Note B is not to the task's Owner")
            if self.request_assignee_is_pool != site.keep_stage_owner:
                raise ValueError("case c's Note B pool is not the kept owner's")
        elif self.request_assignee_is_pool:
            raise ValueError("cases a and b give Note B to a user")
        return self
