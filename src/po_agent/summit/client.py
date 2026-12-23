"""Summit Home as the run loop's client (task 9.4; `core/client.py`; SPEC.md
-> Client 2: Summit Home). Built: its Note Pool filters and list eligibility
(task 9.11, `summit/eligibility.py`); what the peek needs (task 9.12): the PO
a NOTE line shows, the one-iframe body rule, the project rule and the
decision (`summit/decision.py`) on what the peek read, with the Note's
original assignee; where a Note taken and stopped before Submit goes back
(task 9.13: its original assignee); the W2 Documents Type (task 9.14: the
client file's `project_document_type`). Pure, no browser code, as `b1/`."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from po_agent.b1 import readers
from po_agent.core.client import TASK, EligibleNote, Job, WritePath, one_note_jobs
from po_agent.core.config import Config, SummitProfile
from po_agent.core.models import (
    NotePoolFilters,
    NotePoolRow,
    NoteSnapshot,
    OneIframeBody,
    Proceed,
    ProjectLookup,
    ProjectRule,
    Skip,
)
from po_agent.summit import decision, eligibility


@dataclass(frozen=True)
class SummitClient:
    """Summit's answers to `core.client.Client`, from its client file
    (`profile`) and the site's profile (`config`: the other agent account's
    user name and the time zone). `started`: the run's start, from
    `controls.now`, for the assignee rule."""

    config: Config
    profile: SummitProfile
    started: datetime

    def filters(self) -> NotePoolFilters:
        # Assigned Pool stays at its default: Summit has no pool.
        return NotePoolFilters(
            source=self.profile.source_filter, locked=self.profile.locked_filter
        )

    def eligible(self, rows: Sequence[NotePoolRow]) -> tuple[EligibleNote, ...]:
        first_run = eligibility.first_run(
            self.started, self.profile.any_assignee_before, self.config.run_window.tz
        )
        return eligibility.eligible_notes(
            rows,
            sender=self.profile.sender,
            # Agent 2 (this client's), Agent 1 (B1's, the site's) and Agent 3
            # (Summit variations; SPEC.md -> Agent 3, Two Notes per job).
            agents=(
                self.profile.agent_user_name,
                self.config.agent_user_name,
                *eligibility.OTHER_AGENTS,
            ),
            any_assignee=first_run,
        )

    def jobs(self, rows: Sequence[NotePoolRow]) -> tuple[Job, ...]:
        return one_note_jobs(self.eligible(rows))  # one Note each, newest first

    def po_number(self, note: EligibleNote) -> str:
        # The title's full PO; its list eligibility kept only titles with one.
        return eligibility.title_po(note.title) or note.internal_no

    def body_rule(self, file_name: str) -> OneIframeBody:
        # The email iframe, whatever the PDF's name (SPEC: Email body).
        return OneIframeBody()

    def project_rule(self) -> ProjectRule:
        return decision.SummitProjectRule.agent_2(
            self.profile.company, self.profile.agent_user_name
        )

    def decide(
        self,
        snapshot: NoteSnapshot,
        note: EligibleNote,
        pdf: bytes | None,
        lookup: ProjectLookup,
    ) -> Skip | Proceed:
        """SPEC's Summit table on the peek's reads: the snapshot holds the
        Note Pool row's title and "Assignee:" as read (the original
        assignee). No PDF downloaded: no text, and the attachment checks
        decide before any reader result is used."""
        texts = (
            readers.read(pdf)
            if pdf is not None
            else readers.PdfTexts(plumber="", pypdf="", data=b"")
        )
        return decision.decide(
            snapshot,
            snapshot.assignee,
            texts,
            lookup,
            companies=self.profile.company,
            agent=self.profile.agent_user_name,
        )

    def document_type(self) -> str:
        # Client Documents (S4, confirmed in S.0).
        return self.profile.project_document_type

    def return_target(self, original: str) -> str:
        # SPEC: Return to the original assignee, as the peek read it; the
        # driver strips it and finds it in exactly one of the Note window's
        # lists, `---` by the Assignee Unlink (decisions, 27 Nov 2026), else
        # the Note stays with Agent 2 (task 9.13).
        return original

    def write_path(self) -> WritePath:
        return TASK  # the shared W1-W5 booker (task 9.14)
