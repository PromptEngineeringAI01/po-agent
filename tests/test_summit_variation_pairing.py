"""Agent 3's Note Pool list: Note A, Note B and pairing (task 10.5; SPEC.md
-> Agent 3: Summit variations, Two Notes per job; docs/decisions.md, 30 Nov
2026, Agent 3: Summit variations, and 1 Dec 2026, the list's Date is the
received time).

List level, no click. A job is two rows of page 1:
- Note A (the PO): Source equals Note A's `sender` exactly; Summit
  compaction's title shape `<company> - <any text> - PO: <PO> - <any word>`.
- Note B (the request): Source an address ending with the request domain
  (an `@` then the domain); title holding the word `AMENDED` anywhere and
  exactly one run of exactly 6 digits, the client ref.
- Both: Project `---` and Assignee `---`, no first-run exception.
- Paired when Note B's client ref equals Note A's PO before its first `/`.
- Repeats: the latest sent (the list's Date, the received time) is the
  job's. Copies tied at the latest minute (Note As of one PO; Note Bs of one
  sender and title): the higher Note ID, as a number (Joey, 15 Dec 2026); any
  other tie leaves all untouched. The job names its older copies, which the
  run remembers and ignores from then on ("just book the latest one, ignore
  the duplicate one"; decisions, 15 Dec 2026). Unpaired Notes are untouched.
  Latest sent Note A first.

Fake values only: fake sender, domain, companies, addresses, POs and client
refs. Expected values are written out from SPEC.md, never computed.
"""

import pytest

from po_agent.core.models import NotePoolRow
from po_agent.summit_variation.eligibility import pairs

SENDER = "noreply@fake-builder.test"  # Note A's sender (fake)
DOMAIN = "@fake-staff.test"  # Note B's sender domain (fake)
STAFF = "jane.doe@fake-staff.test"
UNASSIGNED = "---"
PO = "123456/020/03"
REF = "123456"
TITLE_A = f"Fake Builder Homes - Lot 12 No. 3 Sample Street - PO: {PO} - ISSUED"
# SPEC's two title forms: the client ref after the words, or at the end.
TITLE_B = "AMENDED REPORT - 123456 - Lot 12 No. 3 Sample Street SAMPLEVILLE WA 6000"
TITLE_B_END = (
    "AMENDED REPORT BRICK CHANGE - Lot 12 No. 3 Sample Street SAMPLEVILLE WA 6000"
    " - 123456"
)


def row(
    note_id: str,
    title: str,
    source: str,
    date: str = "1 Dec 2026 09:00",
    *,
    project: str = UNASSIGNED,
    assignee: str = UNASSIGNED,
) -> NotePoolRow:
    return NotePoolRow(
        note_id=note_id,
        subject_note=title,
        project=project,
        assignee=assignee,
        source=source,
        date=date,
    )


def note_a(note_id: str = "500002", date: str = "1 Dec 2026 09:00", **cells):
    return row(
        note_id, cells.pop("title", TITLE_A), cells.pop("source", SENDER), date, **cells
    )


def note_b(note_id: str = "500001", date: str = "1 Dec 2026 09:10", **cells):
    return row(
        note_id, cells.pop("title", TITLE_B), cells.pop("source", STAFF), date, **cells
    )


def ids(rows: list[NotePoolRow]) -> list[tuple[str, str]]:
    """Each job as (Note A's ID, Note B's ID), in the order given."""
    return [
        (pair.po_note.note_id, pair.request_note.note_id)
        for pair in pairs(rows, sender=SENDER, request_domain=DOMAIN)
    ]


def older(rows: list[NotePoolRow]) -> set[str]:
    """The older copies' IDs of the one job on the list."""
    (pair,) = pairs(rows, sender=SENDER, request_domain=DOMAIN)
    return set(pair.older_copies)


# --- a pair ------------------------------------------------------------------


@pytest.mark.parametrize("title", [TITLE_B, TITLE_B_END])
def test_a_note_a_and_its_note_b_are_one_job_in_either_title_form(title):
    found = pairs([note_a(), note_b(title=title)], sender=SENDER, request_domain=DOMAIN)

    assert len(found) == 1
    assert found[0].po_note.note_id == "500002"
    assert found[0].po_note.internal_no == "123456"
    assert found[0].po_note.title == TITLE_A
    assert found[0].request_note.note_id == "500001"
    assert found[0].request_note.internal_no == "123456"
    assert found[0].request_note.title == title


def test_note_b_before_note_a_in_the_list_and_in_time_is_still_their_job():
    rows = [
        note_b("500003", "1 Dec 2026 08:40"),
        note_a("500002", "1 Dec 2026 09:05"),
    ]

    assert ids(rows) == [("500002", "500003")]


def test_other_numbers_in_the_title_of_other_lengths_leave_the_client_ref():
    title = "AMENDED REPORT - 123456 - Lot 4321 No. 6 Sample Place SAMPLEVILLE WA 6000"

    assert ids([note_a(), note_b(title=title)]) == [("500002", "500001")]


def test_with_no_rows_there_is_no_job():
    assert ids([]) == []


# --- Note A's rule -------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "Noreply@fake-builder.test",
        "noreply@fake-builder.test ",
        "Fake Builder <noreply@fake-builder.test>",
        "other@fake-builder.test",
        STAFF,
        None,
    ],
)
def test_note_a_from_any_source_but_the_sender_exactly_is_not_a_job(source):
    assert ids([note_a(source=source), note_b()]) == []


@pytest.mark.parametrize(
    "title",
    [
        f"Fake Builder Homes - Lot 12 No. 3 Sample Street - PO: {PO}",  # no last word
        f"Fake Builder Homes - PO: {PO} - ISSUED",  # no text between
        "Fake Builder Homes - Lot 12 No. 3 Sample Street - PO: 123456/020 - ISSUED",
        f"Fake Builder Homes - Lot 12 - PO: {PO} - PO: {PO} - ISSUED",  # PO twice
        f"RE: AMENDED REPORT - {REF} - Lot 12 No. 3 Sample Street",
    ],
)
def test_note_a_without_summit_s_title_shape_is_not_a_job(title):
    assert ids([note_a(title=title), note_b()]) == []


# --- Note B's rule -------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        "jane.doe@notfake-staff.test",  # ends with the domain, not with "@" + it
        "jane.doe@fake-staff.test.example",
        "jane.doe@fake-builder.test",  # Note A's domain
        "Jane Doe <jane.doe@fake-staff.test>",
        "@fake-staff.test",  # no one before the "@"
        "jane doe@fake-staff.test",
        "jane@doe@fake-staff.test",
        SENDER,
        None,
    ],
)
def test_note_b_from_a_sender_outside_the_domain_is_not_a_job(source):
    assert ids([note_a(), note_b(source=source)]) == []


# Joey, 10 Dec 2026: "make it keyword search, as long as there is AMENDED, it
# should book": Note B's title holds the word AMENDED anywhere (capitals, a
# whole word); REPORT is no longer asked for (decisions, 10 Dec 2026).
@pytest.mark.parametrize(
    "title",
    [
        "123456 - AMENDED REPORT - Lot 12 No. 3 Sample Street SAMPLEVILLE WA 6000",
        "RE: AMENDED REPORT - 123456 - Lot 12 No. 3 Sample Street",
        " AMENDED REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "REPORT AMENDED - 123456 - Lot 12 No. 3 Sample Street",
        "SITE REPORT AMENDED - 123456 - Lot 12 No. 3 Sample Street",
        "RE: AMENDED SITE REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED SITE REPORT - Lot 12 No. 3 Sample Street - 123456",
        "AMENDED SITE REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED-REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED SITE CLASSIFICATION - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED SITE REPORTS - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED Site Report - 123456 - Lot 12 No. 3 Sample Street",
        "123456 - AMENDED",
    ],
)
def test_note_b_holding_the_word_amended_is_a_job(title):
    assert ids([note_a(), note_b(title=title)]) == [("500002", "500001")]


@pytest.mark.parametrize(
    "title",
    [
        "Amended Report - 123456 - Lot 12 No. 3 Sample Street",
        "amended site report - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDEDREPORT - 123456 - Lot 12 No. 3 Sample Street",
        "UNAMENDED REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDED_REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "AMENDEDS REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "REVISED REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "SITE REPORT - 123456 - Lot 12 No. 3 Sample Street",
    ],
)
def test_note_b_without_the_capital_word_amended_is_not_a_job(title):
    assert ids([note_a(), note_b(title=title)]) == []


@pytest.mark.parametrize(
    "title",
    [
        "AMENDED REPORT - 123456 - Lot 12 - 123456",  # the same number twice
        "AMENDED REPORT - 123456 - Lot 654321 Sample Street",  # two 6-digit runs
        "AMENDED REPORT - 12345 - Lot 12 No. 3 Sample Street",  # 5 digits
        "AMENDED REPORT - 1234567 - Lot 12 No. 3 Sample Street",  # 7 digits
        "AMENDED REPORT - Lot 12 No. 3 Sample Street",  # none
    ],
)
def test_note_b_without_exactly_one_six_digit_run_is_not_a_job(title):
    assert ids([note_a(), note_b(title=title)]) == []


def test_a_later_reply_holding_amended_is_the_latest_note_b_over_the_original():
    # Joey, 10 Dec 2026: any title holding AMENDED counts, so a later `RE:`
    # copy of the same client ref is the latest Note B (the existing
    # latest-copy rule); the older copy stays untouched.
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500005", "1 Dec 2026 09:10"),
        note_b("500006", "1 Dec 2026 09:40", title=f"RE: {TITLE_B}"),
    ]

    assert ids(rows) == [("500002", "500006")]


def test_a_later_reply_held_by_a_person_leaves_the_job_untouched():
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500005", "1 Dec 2026 09:10"),
        note_b("500006", "1 Dec 2026 09:40", title=f"RE: {TITLE_B}", assignee="Jane"),
    ]

    assert ids(rows) == []


@pytest.mark.parametrize(
    "title",
    [
        "RE:AMENDED REPORT - 123456 - Lot 12 No. 3 Sample Street",
        "Lot 12 No. 3 Sample Street\nAMENDED REPORT - 123456",
    ],
)
def test_amended_after_a_colon_or_on_another_line_of_the_cell_still_counts(title):
    assert ids([note_a(), note_b(title=title)]) == [("500002", "500001")]


# --- both rows: Project and Assignee ------------------------------------------


@pytest.mark.parametrize("which", ["a", "b"])
@pytest.mark.parametrize(
    "cells",
    [
        {"project": "pln_100001"},
        {"assignee": "Fake Admin"},
        {"assignee": "Agent 3 (Summit Variations)"},
        {"assignee": ""},
    ],
)
def test_a_linked_or_assigned_note_leaves_its_job_untouched(which, cells):
    rows = [note_a(**cells), note_b()] if which == "a" else [note_a(), note_b(**cells)]

    assert ids(rows) == []


# --- pairing -------------------------------------------------------------------


@pytest.mark.parametrize(
    "title",
    [
        "AMENDED REPORT - 654321 - Lot 12 No. 3 Sample Street",  # another ref
        "AMENDED REPORT - 020030 - Lot 12 No. 3 Sample Street",  # PO's later groups
    ],
)
def test_a_note_b_whose_client_ref_is_not_note_a_s_po_start_is_unpaired(title):
    assert ids([note_a(), note_b(title=title)]) == []


def test_a_client_ref_that_only_starts_note_a_s_po_is_unpaired():
    # Equal, not a prefix: PO 1234567/020/03 starts "123456" but is not it.
    title = TITLE_A.replace(PO, "1234567/020/03")

    assert ids([note_a(title=title), note_b()]) == []


def test_a_lone_note_a_or_note_b_is_no_job():
    assert ids([note_a()]) == []
    assert ids([note_b()]) == []


def test_only_the_paired_notes_make_jobs():
    rows = [
        note_a("500010", title=TITLE_A.replace(PO, "222222/020/01")),  # no Note B
        note_a("500002"),
        note_b("500001"),
        note_b("500011", title="AMENDED REPORT - 333333 - Lot 1 Sample Street"),
    ]

    assert ids(rows) == [("500002", "500001")]


# --- repeats: the latest sent --------------------------------------------------


def test_of_two_note_as_with_one_po_the_latest_sent_is_the_job_s():
    # The later one has the lower ID and is listed second: the Date decides.
    rows = [
        note_a("500009", "1 Dec 2026 09:00"),
        note_a("500004", "1 Dec 2026 09:20"),
        note_b("500001", "1 Dec 2026 09:30"),
    ]

    assert ids(rows) == [("500004", "500001")]


def test_of_two_note_bs_with_one_client_ref_the_latest_sent_is_the_job_s():
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500007", "30 Nov 2026 16:45"),
        note_b("500005", "1 Dec 2026 08:05"),
    ]

    assert ids(rows) == [("500002", "500005")]


def test_the_latest_sent_is_by_date_not_by_the_text_of_the_cell():
    # "9 Dec" sorts before "10 Nov" as text; 9 Dec is the later day.
    rows = [
        note_a("500002", "10 Nov 2026 23:59"),
        note_a("500003", "9 Dec 2026 08:00"),
        note_b("500001", "9 Dec 2026 08:10"),
    ]

    assert ids(rows) == [("500003", "500001")]


def test_of_two_copies_of_a_request_in_one_minute_the_higher_id_is_the_job_s():
    rows = [
        note_a("500002"),
        note_b("500001", "1 Dec 2026 09:10"),
        note_b("500005", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == [("500002", "500005")]
    assert older(rows) == {"500001"}


@pytest.mark.parametrize(
    "cells", [{"title": TITLE_B_END}, {"source": "john.roe@fake-staff.test"}]
)
def test_two_different_requests_in_one_minute_leave_all_untouched(cells):
    # Another title or sender: not copies of one request.
    rows = [note_a("500002"), note_b("500001"), note_b("500005", **cells)]

    assert ids(rows) == []


# Joey, 15 Dec 2026: two copies of one PO in the same minute, the higher Note
# ID is the second one ("改，處理編號較大的那封?"; decisions, 15 Dec 2026).


@pytest.mark.parametrize(
    ("lower", "higher"),
    [
        ("500002", "500003"),
        ("999999", "1000001"),  # as numbers: as text "999999" is the higher
    ],
)
@pytest.mark.parametrize("higher_listed_first", [True, False])
def test_of_two_copies_of_a_po_in_one_minute_the_higher_note_id_is_the_job_s(
    lower, higher, higher_listed_first
):
    copies = [note_a(lower), note_a(higher)]
    if higher_listed_first:
        copies.reverse()

    # One job only: the lower ID is never a second one in the same run.
    assert ids([*copies, note_b("500001")]) == [(higher, "500001")]


def test_the_note_id_decides_only_between_copies_at_the_latest_minute():
    rows = [
        note_a("500009", "1 Dec 2026 08:00"),  # older, the highest ID
        note_a("500002", "1 Dec 2026 09:00"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500001"),
    ]

    assert ids(rows) == [("500003", "500001")]


@pytest.mark.parametrize("cells", [{"project": "pln_100001"}, {"assignee": "Jane"}])
def test_a_higher_id_copy_a_person_holds_leaves_the_job_untouched(cells):
    # As a later copy a person holds: never the lower ID booked instead.
    rows = [note_a("500002"), note_a("500003", **cells), note_b("500001")]

    assert ids(rows) == []


def test_different_pos_in_one_minute_under_one_client_ref_stay_untouched():
    # Not copies of one PO: the ID says nothing about which is wanted.
    other = TITLE_A.replace(PO, "123456/030/01")
    rows = [note_a("500002"), note_a("500003", title=other), note_b("500001")]

    assert ids(rows) == []


# --- the older copies, for the run to remember (Joey, 15 Dec 2026) -----------


def test_a_job_sent_once_has_no_older_copies():
    assert older([note_a(), note_b()]) == set()


def test_a_job_sent_twice_is_its_latest_pair_and_names_the_older_one():
    rows = [
        note_a("500001", "1 Dec 2026 08:30"),
        note_b("500002", "1 Dec 2026 08:40"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == [("500003", "500004")]
    assert older(rows) == {"500001", "500002"}


def test_a_job_sent_twice_in_one_minute_is_the_higher_ids():
    rows = [note_a("500001"), note_b("500002"), note_a("500003"), note_b("500004")]

    assert ids(rows) == [("500003", "500004")]
    assert older(rows) == {"500001", "500002"}


def test_every_older_copy_is_named_whoever_holds_it_and_however_old():
    # One given back, or one whose partner comes later, would pair again.
    rows = [
        note_a("500001", "30 Nov 2026 08:30"),
        note_a("500005", "1 Dec 2026 08:30", assignee="Jane"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
        note_b("500002", "1 Dec 2026 08:40", project="pln_100001"),
    ]

    assert ids(rows) == [("500003", "500004")]
    assert older(rows) == {"500001", "500002", "500005"}


OTHER_PO = {"title": TITLE_A.replace(PO, "123456/030/01")}
OTHER_REQUEST = {"title": TITLE_B_END}


def two_jobs(rows: list[NotePoolRow]) -> list[bool]:
    return [p.two_jobs for p in pairs(rows, sender=SENDER, request_domain=DOMAIN)]


@pytest.mark.parametrize(
    ("po_cells", "request_cells"),
    [(OTHER_PO, {}), ({}, OTHER_REQUEST), (OTHER_PO, OTHER_REQUEST)],
)
def test_an_older_pair_that_is_not_a_copy_is_a_second_job(po_cells, request_cells):
    # Another PO or another request under one client ref is no duplicate:
    # never ignored, and never booked by a guess at which Notes belong together.
    rows = [
        note_a("500001", "1 Dec 2026 08:30", **po_cells),
        note_b("500002", "1 Dec 2026 08:40", **request_cells),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert two_jobs(rows) == [True]
    assert not older(rows) & {
        note_id
        for note_id, cells in (("500001", po_cells), ("500002", request_cells))
        if cells
    }


def test_a_job_sent_twice_is_not_two_jobs():
    rows = [
        note_a("500001", "1 Dec 2026 08:30"),
        note_b("500002", "1 Dec 2026 08:40"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert two_jobs(rows) == [False]


def test_an_older_different_po_with_no_request_is_left_and_not_ignored():
    # Its own request may still come: it must be able to pair then.
    rows = [
        note_a("500001", "1 Dec 2026 08:30", **OTHER_PO),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == [("500003", "500004")]
    assert two_jobs(rows) == [False]
    assert older(rows) == set()


def solvable(rows: list[NotePoolRow]) -> list[bool]:
    return [p.solve_copies for p in pairs(rows, sender=SENDER, request_domain=DOMAIN)]


def test_copies_of_one_po_and_request_may_be_solved():
    rows = [
        note_a("500001", "1 Dec 2026 08:30"),
        note_b("500002", "1 Dec 2026 08:40"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert solvable(rows) == [True]
    assert solvable([rows[0], *rows[2:]]) == [True]  # only the PO sent twice


def test_more_requests_than_po_notes_leaves_the_copies_unsolved():
    # One may be for another PO whose PO Note has not come yet.
    rows = [
        note_b("500002", "1 Dec 2026 08:40"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert older(rows) == {"500002"}
    assert solvable(rows) == [False]
    again = note_a("500001", "1 Dec 2026 08:30")
    third = note_b("500005", "1 Dec 2026 08:50")
    assert solvable([again, third, *rows]) == [False]


@pytest.mark.parametrize(
    "other",
    [
        note_a("500001", "1 Dec 2026 06:30", **OTHER_PO),
        note_b("500001", "1 Dec 2026 06:30", **OTHER_REQUEST),
    ],
)
def test_another_po_or_request_listed_leaves_the_copies_unsolved(other):
    # Too far apart to be a second job, but the older request may be the other
    # PO's: a request Note never says which PO it is for.
    rows = [
        other,
        note_b("500002", "1 Dec 2026 04:00"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert older(rows) == {"500002"}
    assert solvable(rows) == [False]


def test_an_older_request_with_no_po_note_in_its_2_hours_is_left_unsolved():
    # Its own PO Note, perhaps another PO, may not have come yet.
    rows = [
        note_b("500002", "1 Dec 2026 06:59"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
    ]

    assert solvable(rows) == [False]


def test_another_job_s_notes_are_never_named():
    rows = [
        note_a("500001", "1 Dec 2026 08:30"),
        note_a("500003", "1 Dec 2026 09:00"),
        note_b("500004", "1 Dec 2026 09:10"),
        note_a("500010", title=TITLE_A.replace(PO, "222222/020/01")),
    ]

    assert older(rows) == {"500001"}


@pytest.mark.parametrize("note_id", ["500002", "not-a-number"])
def test_a_tie_whose_higher_note_id_can_t_be_told_stays_untouched(note_id):
    rows = [note_a("500002"), note_a(note_id), note_b("500001")]

    assert ids(rows) == []


def test_the_lower_id_copy_left_alone_is_no_job():
    # The next run's list: the booked Note A is Solved and its request taken.
    assert ids([note_a("500002")]) == []


def test_an_older_copy_is_never_used_when_the_latest_is_assigned_to_a_person():
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500005", "1 Dec 2026 09:40", assignee="Fake Admin"),
        note_b("500001", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == []


@pytest.mark.parametrize("date", ["", "01/12/2026 09:00", "31 Feb 2026 09:00", None])
def test_a_copy_whose_date_cannot_be_read_leaves_its_job_untouched(date):
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500005", date),
        note_b("500001", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == []


@pytest.mark.parametrize(
    "date",
    [
        "1 Dec 2026 02:15 PM",  # a 12-hour clock with AM/PM
        "1 Dec 2026 2:15",  # an hour without its leading zero
        "1 Dec 2026 24:00",
        "1 Dec 2026 14:60",
        "1 Dec 2026 14:15:30",  # seconds
    ],
)
def test_a_date_not_in_the_list_s_24_hour_shape_leaves_its_job_untouched(date):
    # The list shows a 24-hour clock with two-digit hours, test site and
    # live (screen-map row 01): any other shape can't be ordered safely.
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500005", date),
        note_b("500001", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == []


def test_note_as_with_different_pos_under_one_client_ref_pair_the_latest_po():
    # Joey, 1 Dec 2026: "book the latest PO, and this situation never happen".
    rows = [
        note_a("500004", "1 Dec 2026 09:00"),
        note_a(
            "500003", "1 Dec 2026 09:30", title=TITLE_A.replace(PO, "123456/030/01")
        ),
        note_b("500001", "1 Dec 2026 09:40"),
    ]

    assert ids(rows) == [("500003", "500001")]


# --- the 2-hour window (Joey, 1 Dec 2026: "within 2 hours") -------------------


@pytest.mark.parametrize(
    ("a_date", "b_date", "paired"),
    [
        ("1 Dec 2026 09:00", "1 Dec 2026 10:59", True),  # 1:59, Note B after
        ("1 Dec 2026 09:00", "1 Dec 2026 11:00", True),  # 2:00 exactly: inside
        ("1 Dec 2026 09:00", "1 Dec 2026 11:01", False),  # 2:01
        ("1 Dec 2026 10:59", "1 Dec 2026 09:00", True),  # 1:59, Note B before
        ("1 Dec 2026 11:00", "1 Dec 2026 09:00", True),  # 2:00, Note B before
        ("1 Dec 2026 11:01", "1 Dec 2026 09:00", False),  # 2:01, Note B before
        ("30 Nov 2026 23:30", "1 Dec 2026 01:00", True),  # over midnight, 1:30
        ("30 Nov 2026 09:00", "1 Dec 2026 09:00", False),  # a day apart
    ],
)
def test_a_note_a_and_note_b_pair_only_within_two_hours_inclusive(
    a_date, b_date, paired
):
    rows = [note_a("500002", a_date), note_b("500001", b_date)]

    assert ids(rows) == ([("500002", "500001")] if paired else [])


def test_the_latest_copies_more_than_two_hours_apart_leave_the_job_untouched():
    # An older Note B inside the window is never used in the latest's place.
    rows = [
        note_a("500002", "1 Dec 2026 09:00"),
        note_b("500003", "1 Dec 2026 11:30"),
        note_b("500001", "1 Dec 2026 09:10"),
    ]

    assert ids(rows) == []


# --- order ---------------------------------------------------------------------


def test_jobs_come_latest_sent_note_a_first():
    other_po = "654321/020/01"
    rows = [
        note_a("500020", "1 Dec 2026 07:00"),
        note_b("500021", "1 Dec 2026 07:05"),
        note_a("500010", "1 Dec 2026 10:00", title=TITLE_A.replace(PO, other_po)),
        note_b(
            "500011",
            "1 Dec 2026 08:30",  # within the 2 hours (decisions, 1 Dec 2026)
            title="AMENDED REPORT - 654321 - Lot 4 Sample Road",
        ),
    ]

    assert ids(rows) == [("500010", "500011"), ("500020", "500021")]


def test_two_jobs_in_the_same_minute_come_higher_note_a_id_first():
    other_po = "654321/020/01"
    rows = [
        note_a("500020", "1 Dec 2026 10:00"),
        note_b("500021", "1 Dec 2026 10:05"),
        note_a("500030", "1 Dec 2026 10:00", title=TITLE_A.replace(PO, other_po)),
        note_b(
            "500011",
            "1 Dec 2026 09:00",
            title="AMENDED REPORT - 654321 - Lot 4 Sample Road",
        ),
    ]

    assert ids(rows) == [("500030", "500011"), ("500020", "500021")]
