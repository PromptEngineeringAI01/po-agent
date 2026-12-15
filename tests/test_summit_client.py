"""Summit's client members the peek uses (task 9.12; core/client.py; SPEC.md
-> Client 2: Summit Home, The peek, Decision checks).

Pure, no browser: the PO a NOTE line shows (the title's full PO), the
project rule the driver's reads use (one row whose Client Ref No. is the PO
before its first "/" under a table company; the opened project's Client
Internal No. equal again), and the decision on what the peek read, with
the Note's original assignee recorded as read: a staff user, a pool or
`---` (9.13 returns a taken Note to it). The body rule is pinned on a page
in tests/test_summit_note_window.py. Values are fake; company names and
creators are the committed client file's.
"""

from datetime import UTC, datetime

import pytest
from fakes.mysys import (
    SUMMIT_BODY,
    SUMMIT_SENDER,
    summit_file,
    summit_lookup,
    summit_pdf,
    summit_row,
    summit_titled,
)

from po_agent.core.client import EligibleNote
from po_agent.core.config import CONFIG_DIR, load_client, load_config
from po_agent.core.models import (
    MySysLookup,
    NoteSnapshot,
    SearchRow,
    Skip,
    SkipReason,
)
from po_agent.summit.client import SummitClient
from po_agent.summit.models import SummitProceed

AT_0759_PERTH = datetime(2026, 11, 24, 23, 59, tzinfo=UTC)  # the first run


def summit() -> SummitClient:
    profile = load_client("summit", "live", CONFIG_DIR).model_copy(
        update={"sender": SUMMIT_SENDER}
    )
    return SummitClient(load_config("live", CONFIG_DIR), profile, AT_0759_PERTH)


def listed(assignee: str = "---") -> EligibleNote:
    """The Note as list eligibility keeps it from its Note Pool row."""
    (note,) = summit().eligible(
        [summit_row("462001", title=summit_titled(), assignee=assignee)]
    )
    return note


def snapshot(assignee: str, names: tuple[str, ...] = (summit_file(),)) -> NoteSnapshot:
    return NoteSnapshot(
        note_id="462001",
        title=summit_titled(),
        body=SUMMIT_BODY,
        attachment_names=names,
        project_linked=False,
        assignee=assignee,
    )


def test_a_note_line_shows_the_title_s_full_po():
    assert summit().po_number(listed()) == "123456/020/01"


@pytest.mark.parametrize("original", ["---", "PO Allocation Pool", "Fake Admin"])
def test_the_decision_keeps_the_original_assignee_as_read(original):
    decision = summit().decide(
        snapshot(original), listed(original), summit_pdf(), summit_lookup
    )

    assert isinstance(decision, SummitProceed)
    assert decision.original_assignee == original
    assert (decision.po_number, decision.pln, decision.creator) == (
        "123456/020/01",
        "pln_20001",
        "Compactions",
    )
    assert decision.email_body == SUMMIT_BODY


def test_no_pdf_downloaded_decides_without_a_project_lookup():
    def lookup() -> MySysLookup:
        raise AssertionError("no project lookup for a Note without its PDF")

    decision = summit().decide(snapshot("---", names=()), listed(), None, lookup)

    assert decision == Skip(reason=SkipReason.NO_PDF)


def test_the_project_rule_matches_the_client_ref_under_a_table_company():
    rows = (
        SearchRow(
            pln="pln_20009", client_ref_no="123456", company="Fake Other Builder"
        ),
        SearchRow(
            pln="pln_20001", client_ref_no=" 123456 ", company="Summit Homes Group"
        ),
    )

    assert summit().project_rule().match(rows, False, "123456") == "pln_20001"


def test_the_project_rule_finds_none_without_a_table_company():
    rows = (
        SearchRow(
            pln="pln_20009", client_ref_no="123456", company="Fake Other Builder"
        ),
    )

    assert summit().project_rule().match(rows, False, "123456") == Skip(
        reason=SkipReason.PROJECT_NOT_FOUND
    )


def test_the_project_rule_s_judge_needs_the_client_internal_no_again():
    rule = summit().project_rule()

    assert rule.judge(summit_lookup("123456"), "123456") == "pln_20001"
    assert rule.judge(summit_lookup("123456", internal_no="123457"), "123456") == (
        Skip(reason=SkipReason.UNEXPECTED_SCREEN)
    )


# --- Joey's rules of 4 Dec 2026 (SPEC.md -> Client 2, Decision checks) ---


def test_the_project_rule_drops_a_cancelled_search_row_before_the_match():
    # PO-1's shape: the same Client Ref No. on a live and a Cancelled project.
    rows = (
        SearchRow(
            pln="pln_20009",
            client_ref_no="123456",
            company="Summit Homes Group",
            status="Cancelled",
        ),
        SearchRow(
            pln="pln_20001",
            client_ref_no="123456",
            company="Summit Homes Group",
            status="Active",
        ),
    )

    assert summit().project_rule().match(rows, False, "123456") == "pln_20001"


def test_the_project_rule_reads_the_project_creator():
    # The driver reads the Project Creator only for a rule that asks for it
    # (Summit's Project Creator rows; W1's reopen compares it again).
    assert summit().project_rule().reads_project_creator is True
    assert summit().project_rule().reads_task_pos is True


def project_creator_proceed(creator: str = "Fake Project Creator") -> SummitProceed:
    title = summit_titled(company="Summit Renovations")
    decision = summit().decide(
        NoteSnapshot(
            note_id="462001",
            title=title,
            body=SUMMIT_BODY,
            attachment_names=(summit_file(),),
            project_linked=False,
            assignee="---",
        ),
        listed(),
        summit_pdf(company="Summit Renovations"),
        lambda: summit_lookup(company="Summit Renovations").model_copy(
            update={"project_creator": creator}
        ),
    )
    assert isinstance(decision, SummitProceed)
    return decision


def test_a_project_creator_row_carries_the_project_creator_for_w1():
    proceed = project_creator_proceed()

    assert proceed.creator == "Fake Project Creator"
    assert proceed.project_creator == "Fake Project Creator"


@pytest.mark.parametrize(
    ("now", "same"),
    [
        ("Fake Project Creator", True),
        ("  Fake Project Creator ", True),
        ("Fake Other Creator", False),
        ("", False),
        ("---", False),
    ],
    ids=["same", "same-trimmed", "changed", "empty", "dashes"],
)
def test_w1_s_recheck_needs_the_same_project_creator(now, same):
    rule = summit().project_rule()
    lookup = summit_lookup(company="Summit Renovations").model_copy(
        update={"project_creator": now}
    )

    assert rule.recheck(lookup, project_creator_proceed()) is same


def test_w1_s_recheck_takes_nothing_more_for_a_fixed_creator_row():
    proceed = summit().decide(snapshot("---"), listed(), summit_pdf(), summit_lookup)
    assert isinstance(proceed, SummitProceed)
    assert proceed.project_creator is None
    lookup = summit_lookup().model_copy(update={"project_creator": "Anyone"})

    assert summit().project_rule().recheck(lookup, proceed) is True


@pytest.mark.parametrize("other", ["Fake Other Creator", "", "---"])
def test_a_proceed_whose_project_creator_is_not_its_creator_is_refused(other):
    proceed = project_creator_proceed()

    with pytest.raises(ValueError):
        SummitProceed(**{**proceed.model_dump(), "project_creator": other})
