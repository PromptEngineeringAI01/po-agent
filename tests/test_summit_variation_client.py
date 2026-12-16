"""Agent 3's client: its Note Pool filters and jobs (task 10.5; SPEC.md ->
Agent 3: Summit variations, Two Notes per job; task 10.3's `Job`).

Agent 3's own client file (config/clients/summit_variation.toml) gives the
filters (Summit's: Source and Unlocked) and both senders. A job is one
Note A and its Note B: the run counts jobs, so a pair counts once. The
addresses' local parts, POs, client refs and titles are fake; the sender
address and domain are the file's (committable, SPEC.md -> Agent 3 real
data).
"""

import argparse
import tomllib

from fakes.mysys import FakeMySys, install

from po_agent.core import output, run
from po_agent.core.client import EligibleNote, Job
from po_agent.core.config import CONFIG_DIR, load_client, load_config, parse_client
from po_agent.core.models import (
    NotePoolFilters,
    NotePoolRow,
    SearchRow,
    Skip,
    SkipReason,
)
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


def test_a_job_sent_twice_is_one_job_with_its_older_copies():
    # Joey, 15 Dec 2026: "just book the latest one, ignore the duplicate one".
    rows = [
        row("500001", TITLE_A, "noreply@summithomesgroup.com.au", "1 Dec 2026 08:30"),
        row("500002", TITLE_B, "jane.doe@summithomes.com.au", "1 Dec 2026 08:40"),
        row("500003", TITLE_A, "noreply@summithomesgroup.com.au", "1 Dec 2026 09:00"),
        row("500004", TITLE_B, "jane.doe@summithomes.com.au", "1 Dec 2026 09:10"),
    ]

    jobs = client().jobs(rows)

    assert [(j.note.note_id, set(j.older_copies)) for j in jobs] == [
        ("500003", {"500001", "500002"})
    ]
    assert jobs[0].older_requests == ("500002",)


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


def test_the_spike_counts_a_pair_as_one_eligible_job(monkeypatch, tmp_path, capsys):
    # The run loop's spike with Agent 3's client; MySys is the offline fake.
    # Two pairs, a repeated Note B (one job still) and a lone Note A: 6 rows,
    # 2 jobs. The CLI still refuses summit_variation (10.2), so the run loop
    # is called directly.
    a = "noreply@summithomesgroup.com.au"
    b = "jane.doe@summithomes.com.au"
    other = TITLE_A.replace("123456/020/03", "654321/020/01")
    rows = (
        row("500006", TITLE_A, a, "1 Dec 2026 09:00"),
        row("500005", TITLE_B, b, "1 Dec 2026 09:10"),
        row("500004", TITLE_B, b, "1 Dec 2026 08:10"),
        row("500003", other, a, "1 Dec 2026 07:00"),
        row("500002", TITLE_B.replace("123456", "654321"), b, "1 Dec 2026 07:05"),
        row(
            "500001",
            TITLE_A.replace("123456/020/03", "777777/020/01"),
            a,
            "1 Dec 2026 06:00",
        ),
    )
    fake = install(
        monkeypatch,
        FakeMySys(notes={}, rows=rows, logs_dir=tmp_path / "logs"),
        booker=False,
    )
    config = load_config("live")
    agent_3 = client()
    _, username, password = run.account(config, agent_3.profile)
    report = output.RunSummary(
        run_id="20261201T010000Z-abcd",
        site="live",
        client="summit_variation",
        mode="spike",
    )

    code = run.spike(
        config,
        agent_3,
        {username: "fake-user", password: "fake-password"},
        argparse.Namespace(headed=False, slow_mo=0),
        report,
        agent_3.profile,
    )

    assert code == 0
    assert "read with source" in fake.calls
    assert (report.seen, report.eligible) == (6, 2)
    out = capsys.readouterr().out
    assert "INFO  note pool read: 6 rows, 2 eligible" in out
    # Agent 3 also names the rows it read, by Note id only (decisions, 11 Dec
    # 2026, pool Note ids), in the list's order, after the counts.
    ids = '"500006", "500005", "500004", "500003", "500002", "500001"'
    ids_line = 'POOL  {"note_ids": [' + ids + "]}"
    assert ids_line in out
    assert out.index("note pool read") < out.index(ids_line)


# --- Summit's rules of 4 Dec 2026 stay Agent 2's (safe side, Joey to confirm)


def test_agent_3_s_project_rule_still_counts_a_cancelled_search_row():
    rows = (
        SearchRow(
            pln="pln_30009",
            client_ref_no="123456",
            company="Summit Homes Group",
            status="Cancelled",
        ),
        SearchRow(
            pln="pln_30001",
            client_ref_no="123456",
            company="Summit Homes Group",
            status="Active",
        ),
    )

    # Summit's company table, as the command builds Agent 3's client.
    agent_3 = VariationClient(client().profile, load_client("summit", "live").company)

    assert agent_3.project_rule().match(rows, False, "123456") == Skip(
        reason=SkipReason.PROJECT_AMBIGUOUS
    )


def test_agent_3_s_project_rule_does_not_read_the_project_creator():
    assert client().project_rule().reads_project_creator is False
    assert client().project_rule().reads_task_pos is False
