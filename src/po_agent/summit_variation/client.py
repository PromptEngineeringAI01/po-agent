"""Agent 3, Summit variations, as the run loop's client (`core/client.py`;
SPEC.md -> Agent 3: Summit variations). Its Note Pool filters (Summit's:
Source and Unlocked, each read back) and its jobs, Note A and Note B paired
at the list (task 10.5, `summit_variation/eligibility.py`); what the peek
needs (task 10.9): the PO a NOTE line shows, Summit's one-iframe body rule
and project rule, the target tasks its Tasks read settles on, and the
decision on both Notes (`summit_variation/decision.py`, 10.7); a Note
taken and stopped before the first Submit goes back to its original
assignee, `---`. Its write path is the Variation booker (10.10). It is a
`TwoNoteClient`: the one-Note decision and the W2 Documents Type are
B1's and Summit's, refused here. Pure, no browser code, as `summit/`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from po_agent.b1 import readers
from po_agent.core.client import VARIATION, EligibleNote, Job, WritePath
from po_agent.core.config import Company, VariationProfile
from po_agent.core.errors import ConfigError
from po_agent.core.models import (
    Attachment,
    MySysLookup,
    NotePoolFilters,
    NotePoolRow,
    NoteSnapshot,
    OneIframeBody,
    Proceed,
    ProjectRule,
    Skip,
)
from po_agent.summit.decision import SummitProjectRule
from po_agent.summit.eligibility import title_po
from po_agent.summit_variation import decision, eligibility
from po_agent.summit_variation.models import TARGETS_BY_CASE, VariationProceed
from po_agent.summit_variation.reader_rules import Case


@dataclass(frozen=True)
class VariationClient:
    """Agent 3's answers, from its client file (`profile`) and Summit's
    company table (`companies`, read from Summit's file, never copied;
    empty, every PO is COMPANY_UNKNOWN)."""

    profile: VariationProfile
    companies: tuple[Company, ...] = ()

    def filters(self) -> NotePoolFilters:
        # Summit's filters; Assigned Pool stays at its default.
        return NotePoolFilters(
            source=self.profile.source_filter, locked=self.profile.locked_filter
        )

    def jobs(self, rows: Sequence[NotePoolRow]) -> tuple[Job, ...]:
        # One job per pair, latest sent Note A first: the run's eligible
        # count counts pairs.
        return tuple(
            Job(
                note=pair.po_note,
                request_note=pair.request_note,
                older_copies=pair.older_copies,
                older_requests=pair.older_requests,
                solve_copies=pair.solve_copies,
                two_jobs=pair.two_jobs,
            )
            for pair in eligibility.pairs(
                rows,
                sender=self.profile.sender,
                request_domain=self.profile.request_sender_domain,
            )
        )

    def po_number(self, note: EligibleNote) -> str:
        # Note A's full PO from its title (SPEC.md -> The separate run).
        return title_po(note.title) or note.internal_no

    def body_rule(self, file_name: str) -> OneIframeBody:
        # Note B's email iframe, all its text (SPEC.md -> The peek, step 1).
        return OneIframeBody()

    def project_rule(self) -> ProjectRule:
        # Summit's project rule on Summit's table (SPEC.md -> Decision checks).
        return SummitProjectRule(self.companies)

    def target_tasks(self) -> tuple[str, ...]:
        # Every task a case can need: case a's are both (case b's and
        # case c's are one of them).
        return TARGETS_BY_CASE[Case.A]

    def request_assignee(self) -> str:
        # V5: Note B to the client file's user (SPEC.md -> The take and the writes).
        return self.profile.request_note_assignee

    def same_pdf(self, one: bytes, other: bytes) -> bool:
        a, b = readers.read(one), readers.read(other)
        texts = [(a.plumber, b.plumber), (a.pypdf, b.pypdf)]
        return all(x.split() and x.split() == y.split() for x, y in texts)

    def decide(
        self,
        snapshot: NoteSnapshot,
        note: EligibleNote,
        pdf: bytes | None,
        lookup: Callable[[], MySysLookup],
    ) -> Skip | Proceed:
        raise ConfigError("a job of one Note is not Agent 3's")

    def decide_job(
        self,
        note: NoteSnapshot,
        request: NoteSnapshot,
        job: Job,
        pdf: bytes | None,
        lookup: Callable[[], MySysLookup],
        *,
        request_files: Sequence[Attachment],
    ) -> Skip | VariationProceed:
        """SPEC's Agent 3 table on the peek's reads of Note A (`note`) and
        Note B (`request`, its files as downloaded: `request_files`), with
        Note B's client ref as the list paired it. No PDF downloaded: no
        text, and the attachment checks decide before any reader result is
        used."""
        texts = (
            readers.read(pdf)
            if pdf is not None
            else readers.PdfTexts(plumber="", pypdf="", data=b"")
        )
        client_ref = job.request_note.internal_no if job.request_note else ""
        return decision.decide(
            note,
            request,
            client_ref,
            texts,
            lookup,
            companies=self.companies,
            profile=self.profile,
            request_files=request_files,
        )

    def document_type(self) -> str:
        raise ConfigError("a job of one Note is not Agent 3's")

    def return_target(self, original: str) -> str:
        # SPEC.md -> Agent 3, Stops: back to `---` by Summit's
        # `unlink_assignee` return; the peek read `---` on both Notes.
        return original

    def write_path(self) -> WritePath:
        return VARIATION  # the Variation booker (mysys/variation.py)
