"""Agent 3, Summit variations, as the run loop's client (`core/client.py`;
SPEC.md -> Agent 3: Summit variations). Built so far: its Note Pool filters
(Summit's: Source and Unlocked, each read back) and its jobs, Note A and
Note B paired at the list (task 10.5, `summit_variation/eligibility.py`).
The peek, decision and writes come with 10.7, 10.9 and 10.10; until then
the CLI never builds this client (`--client summit_variation` stops ALERT
CONFIG "client not built", task 10.2). Pure, no browser code, as `summit/`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from po_agent.core.client import Job
from po_agent.core.config import VariationProfile
from po_agent.core.models import NotePoolFilters, NotePoolRow
from po_agent.summit_variation import eligibility


@dataclass(frozen=True)
class VariationClient:
    """Agent 3's answers, from its client file (`profile`)."""

    profile: VariationProfile

    def filters(self) -> NotePoolFilters:
        # Summit's filters; Assigned Pool stays at its default.
        return NotePoolFilters(
            source=self.profile.source_filter, locked=self.profile.locked_filter
        )

    def jobs(self, rows: Sequence[NotePoolRow]) -> tuple[Job, ...]:
        # One job per pair, latest sent Note A first: the run's eligible
        # count counts pairs.
        return tuple(
            Job(note=pair.po_note, request_note=pair.request_note)
            for pair in eligibility.pairs(
                rows,
                sender=self.profile.sender,
                request_domain=self.profile.request_sender_domain,
            )
        )
