"""Agent 3's client: its Note Pool filters and jobs (task 10.5; SPEC.md ->
Agent 3: Summit variations, Two Notes per job; task 10.3's `Job`).

Agent 3's own client file (config/clients/summit_variation.toml) gives the
filters (Summit's: Source and Unlocked) and both senders. A job is one
Note A and its Note B: the run counts jobs, so a pair counts once. The
addresses' local parts, POs, client refs and titles are fake; the sender
address and domain are the file's (committable, SPEC.md -> Agent 3 real
data).
"""

import tomllib

from po_agent.core.client import EligibleNote, Job
from po_agent.core.config import CONFIG_DIR, parse_client
from po_agent.core.models import NotePoolFilters, NotePoolRow
from po_agent.summit_variation.client import VariationClient

VARIATION_TOML = CONFIG_DIR / "clients" / "summit_variation.toml"
TITLE_A = "Fake Builder Homes - Lot 12 No. 3 Sample Street - PO: 123456/020/03 - ISSUED"
TITLE_B = "AMENDED REPORT - 123456 - Lot 12 No. 3 Sample Street SAMPLEVILLE WA 6000"


def client() -> VariationClient:
    with VARIATION_TOML.open("rb") as f:
        return VariationClient(parse_client(tomllib.load(f)))


def row(note_id: str, title: str, source: str, date: str) -> NotePoolRow:
    return NotePoolRow(
        note_id=note_id,
        subject_note=title,
        project="---",
        assignee="---",
        source=source,
        date=date,
    )


def test_agent_3_filters_by_summit_s_source_and_unlocked():
    assert client().filters() == NotePoolFilters(
        source="support@prompteng.com.au", locked="Unlocked"
    )


def test_a_note_a_and_its_note_b_from_the_file_s_senders_are_one_job():
    rows = [
        row("500002", TITLE_A, "noreply@summithomesgroup.com.au", "1 Dec 2026 09:00"),
        row("500001", TITLE_B, "jane.doe@summithomes.com.au", "1 Dec 2026 09:10"),
    ]

    assert client().jobs(rows) == (
        Job(
            note=EligibleNote(note_id="500002", internal_no="123456"),
            request_note=EligibleNote(note_id="500001", internal_no="123456"),
        ),
    )


def test_two_unpaired_notes_are_no_job():
    rows = [
        row("500002", TITLE_A, "noreply@summithomesgroup.com.au", "1 Dec 2026 09:00"),
        row(
            "500001",
            TITLE_B.replace("123456", "654321"),
            "jane.doe@summithomes.com.au",
            "1 Dec 2026 09:10",
        ),
    ]

    assert client().jobs(rows) == ()
