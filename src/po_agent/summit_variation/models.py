"""Agent 3's own models (task 10.7; SPEC.md -> Agent 3: Summit variations,
Decision checks and skip reasons, The take and the writes)."""

import mimetypes
import re
from typing import Literal, Self

from pydantic import Field, model_validator

from po_agent.core.models import Attachment, Frozen, TaskWithVariations, Upload
from po_agent.mysys.tasks import CANCELLED
from po_agent.summit.models import PO_PATTERN, filed_names
from po_agent.summit_variation.reader_rules import Case

# The target tasks' exact names (SPEC.md -> Agent 3, Decision checks).
RESIDENTIAL_ANALYSIS = "Residential Analysis"
SITE_CLASSIFICATION = "Site Classification & Footing Details"
# A file's type from its name by Python's own table, never the machine's
# (Windows adds its registry's to the module-level one).
_TYPES = mimetypes.MimeTypes()
_PDF_TYPE = "application/pdf"
_ANY_TYPE = "application/octet-stream"
# What MySys may file an upload's name as: every character but a letter,
# digit, "_" or "." as "_". Inferred, not proven (live, 18 Dec 2026): a
# staff-uploaded plan showed as `PLANS__<n>_.pdf`, what `PLANS (<n>).pdf`
# becomes so; the - / _ rule is proven on the PDF.
_NOT_FILED = re.compile(r"[^A-Za-z0-9_.]")


def request_filed_names(file_name: str) -> tuple[str, ...]:
    """The names MySys may show one of Note B's files as: its own, Summit's
    - / _ rule (`filed_names`), or every character but a letter, digit,
    "_" or "." as "_"; each once, in that order."""
    names = (*filed_names(file_name), _NOT_FILED.sub("_", file_name))
    return tuple(dict.fromkeys(names))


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
    then), the owner its new Variation's Active Stage should have (Joey,
    14 Dec 2026) and what V3 does with it (`owner_step`): "check", read it
    (the MySys admin sets it); "assign", set it (Summit Homes Display);
    "alert", nothing pressed or read, an OWNER_MISMATCH alert (Display's
    Stage Table not read: `stage_owner` is ""). Checked again here, so a
    malformed target can't reach a write."""

    task: TaskWithVariations
    stage_owner: str
    owner_step: Literal["check", "assign", "alert"] = "check"

    @model_validator(mode="after")
    def _bookable(self) -> Self:
        task = self.task
        if task.name not in (SITE_CLASSIFICATION, RESIDENTIAL_ANALYSIS):
            raise ValueError("not a target task")
        if not task.status.strip() or task.status.strip() == CANCELLED:
            raise ValueError("task status unknown or Cancelled")
        if not task.variation_button:
            raise ValueError("task shows no Variation button")
        if self.owner_step == "alert":
            if self.stage_owner != "":
                raise ValueError("an alert names no stage owner")
        elif not self.stage_owner.strip():
            raise ValueError("stage owner names nobody")
        return self


class VariationProceed(Frozen):
    """Agent 3's PROCEED, the only input its Variation writes take (V1-V5):
    built only by `summit_variation/decision.py`, every value checked again
    here. Not the shared `core.models.Proceed`: Agent 3 creates no task, so
    a `VariationProceed` can never reach the shared W1-W5 booker (`book()`
    takes only a `Proceed`)."""

    note_id: str = Field(min_length=1)  # Note A, the PO: Linked and Solved
    # Note B: assigned (V5); case c, Linked and Solved as Note A.
    request_note_id: str = Field(min_length=1)
    case: Case
    pln: str = Field(pattern=r"^pln_[0-9]+$")
    internal_no: str = Field(pattern=r"^[0-9]{6}$")  # the client ref
    po_number: str = Field(pattern=PO_PATTERN)  # the full PO: V1's PO Number
    # Note B's body as read (line breaks kept): each Variation's Note.
    request_body: str = Field(min_length=1, repr=False)
    # Note A's PDF: each Variation's Client Documents, first.
    pdf_file_name: str = Field(pattern=r"^.+\.(?i:pdf)$")
    pdf_bytes: bytes = Field(min_length=1, repr=False)
    # Note B's files as downloaded, in its window's order, any type: each
    # Variation's Client Documents after the PDF (Joey, 17-18 Dec 2026:
    # "The attachments in the email must be uploaded, no need to check").
    request_files: tuple[Attachment, ...] = Field(min_length=1)
    targets: tuple[VariationTarget, ...]  # in write order
    # V5: the client file's `request_note_assignee`, the user Note B goes
    # to in cases a and b (case c's Note B is Solved, never assigned).
    request_assignee: str = Field(min_length=1)

    @property
    def solve_request_note(self) -> bool:
        """V5 Links and Solves Note B as V4 does Note A, and leaves it with
        the agent: case c only (Joey, 9 Dec 2026: "admin told me to solve
        this. no need to leave it because it's site report")."""
        return self.case is Case.C

    @property
    def document_names(self) -> tuple[str, ...]:
        """The names Client Documents may show the PDF as: Summit's - / _
        rule (V1's read-back, V2's detail)."""
        return filed_names(self.pdf_file_name)

    @property
    def uploads(self) -> tuple[Upload, ...]:
        """Each Variation's Client Documents in upload order: Note A's PDF,
        then each of Note B's files with the type its name gives (any other:
        octet-stream) and the names MySys may file it as."""
        pdf = Upload(
            name=self.pdf_file_name,
            mime_type=_PDF_TYPE,
            data=self.pdf_bytes,
            filed_as=self.document_names,
        )
        return (
            pdf,
            *(
                Upload(
                    name=file.name,
                    mime_type=_TYPES.guess_type(file.name)[0] or _ANY_TYPE,
                    data=file.data,
                    filed_as=request_filed_names(file.name),
                )
                for file in self.request_files
            ),
        )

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
        return self
