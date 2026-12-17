"""Summit's own models (task 9.9; SPEC.md -> Client 2: Summit Home)."""

from typing import Self

from pydantic import Field, model_validator

from po_agent.core.models import BASE_CUT, COMPACTION_TEST, NewTask, Proceed

# Three groups of digits joined by "/" (fake example 123456/020/01).
PO_PATTERN = r"^[0-9]+/[0-9]+/[0-9]+$"


def filed_names(file_name: str) -> tuple[str, ...]:
    """The names MySys may show an uploaded PDF as: its own, or with every
    "-" as "_": MySys was seen filing a staff upload's "-" as "_" (S.0; the
    agent's own upload is unproven, so both are accepted, nothing else;
    advisor, 26 Nov 2026)."""
    filed = file_name.replace("-", "_")
    if filed == file_name:
        return (file_name,)
    return (file_name, filed)


class SummitProceed(Proceed):
    """Summit's step 11: the shared `Proceed` with Summit's PO checked again,
    the Note's original assignee (the take's recheck and the return, 9.13)
    and, for a Project Creator row, the Project Creator (W1's recheck;
    decisions, 4 Dec 2026), so a malformed decision can't reach a write.

    `compaction` and `base_cut` say which tasks to make (Joey, 17 Dec 2026;
    SPEC.md -> Client 2, Base Cut Inspection): an item the PO doesn't order,
    or whose task is already made, is not made."""

    internal_no: str = Field(pattern=r"^[0-9]+$")  # the Client Ref No.
    po_number: str = Field(pattern=PO_PATTERN)
    pdf_file_name: str = Field(pattern=r"^.+\.(?i:pdf)$")
    original_assignee: str = Field(min_length=1)
    project_creator: str | None = None
    compaction: bool = True
    base_cut: NewTask | None = None

    @property
    def new_tasks(self) -> tuple[NewTask, ...]:
        """The compaction first, then the base cut (Joey, 17 Dec 2026)."""
        return (
            *((self._compaction_task(),) if self.compaction else ()),
            *((self.base_cut,) if self.base_cut is not None else ()),
        )

    @property
    def settle_names(self) -> tuple[str, ...]:
        if self.base_cut is None:
            return (COMPACTION_TEST,)
        return (COMPACTION_TEST, BASE_CUT)

    @property
    def document_names(self) -> tuple[str, ...]:
        """The PDF's name, or that name with every "-" as "_" (`filed_names`)."""
        return filed_names(self.pdf_file_name)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.po_number.split("/")[0] != self.internal_no:
            raise ValueError("internal_no is not the PO before its first /")
        if not self.original_assignee.strip():
            raise ValueError("blank original assignee")
        if self.creator.strip() in ("", "---"):
            raise ValueError("creator names nobody")
        if self.project_creator not in (None, self.creator):
            raise ValueError("creator is not the Project Creator")
        if not self.new_tasks:
            raise ValueError("no task to make")
        if self.base_cut is not None and self.base_cut.name != BASE_CUT:
            raise ValueError("base_cut is another task")
        return self
