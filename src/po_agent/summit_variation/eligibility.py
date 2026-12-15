"""Agent 3's Note Pool list: Note A, Note B and pairing (task 10.5; SPEC.md
-> Agent 3: Summit variations, Two Notes per job; docs/decisions.md, 30 Nov
2026, Agent 3: Summit variations, and 1 Dec 2026, the list's Date is the
received time).

Pure, list level, no click: an unpaired Note costs nothing. A job is two
rows of page 1:
- Note A (the PO): Source equals Note A's `sender` exactly, and Summit
  compaction's title shape (`summit.eligibility.title_po`, reused).
- Note B (the request): Source an address ending with the request domain
  (`request_sender`, the one rule open question A3-4 may correct), title
  holding the word `AMENDED` anywhere (capitals, a whole word; Joey, 10 Dec
  2026), with exactly one run of exactly 6 digits: the client ref.
- Paired when Note B's client ref equals Note A's PO before its first `/`
  and their Dates are at most 2 hours apart, either order (Joey, 1 Dec
  2026); further apart, both untouched, as unpaired.
- Repeats: of the Note As with one client ref, and of the Note Bs with one,
  the latest sent (the list's Date, the email's received time) is the
  job's; the older copies stay untouched. Note As with different POs
  under one client ref are one group: the latest PO wins (Joey, 1 Dec
  2026). Two at the latest Date, or a copy whose Date can't be read: the
  whole group untouched. One exception (Joey, 15 Dec 2026): of copies in the
  same minute (Note As of one PO; Note Bs of one sender and title), the
  higher Note ID counts as the latest.
- Booking the latest pair takes it off the list, so its older copies could
  be a later run's job. The job names them (`older_copies`: the same full PO,
  or the same request sender and title); the run remembers them before it
  books and hides them from this list from then on (Joey, 15 Dec 2026: "just
  book the latest one, ignore the duplicate one"). An older Note with another
  PO or request is no duplicate: never ignored, and when it could be in a
  second job beside the latest pair, the job is marked `two_jobs`, never
  booked.
- The chosen Note A and Note B must each read Project `---` and Assignee
  `---` (no first-run exception): a latest copy a person has picked up or
  linked leaves the job untouched, never an older copy booked instead.
Jobs come latest sent Note A first. Anything else: untouched, no NOTE line.
"""

import re
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import NamedTuple

from po_agent.core.client import EligibleNote
from po_agent.core.models import NotePoolRow
from po_agent.summit.eligibility import UNASSIGNED, title_po

# Note B's title: the word AMENDED anywhere, capitals, a whole word (Joey, 10
# Dec 2026: "make it keyword search, as long as there is AMENDED, it should
# book"; a whole word in capitals is the safe side, decisions, 10 Dec 2026).
# `AMENDED REPORT - ...`, `123456 - AMENDED REPORT - ...` and `RE: AMENDED
# ...` all match; REPORT is no longer asked for.
REQUEST_TITLE = re.compile(r"\bAMENDED\b")
# Note A and Note B pair only when their Dates are at most this far apart,
# either order, 2:00 exactly included (Joey, 1 Dec 2026: "within 2 hours").
PAIR_WINDOW = timedelta(hours=2)
# A run of exactly 6 digits: no digit on either side.
_SIX_DIGITS = re.compile(r"(?<![0-9])[0-9]{6}(?![0-9])")
# The Date cell, "1 Dec 2026 09:15" (screen-map row 01): a 24-hour clock
# with two-digit hours on the test site and live (afternoons read 14:36,
# 14:52). Any other shape (AM/PM, "2:15", seconds) is not read: its group
# stays untouched rather than be ordered on a guess (10.5 review).
_DATE = re.compile(r"([0-9]{1,2}) ([A-Z][a-z]{2}) ([0-9]{4}) ([0-9]{2}):([0-9]{2})")
_MONTHS = {
    month: number
    for number, month in enumerate(
        (
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        ),
        start=1,
    )
}
# An address's part before the domain: no space, "@" or angle bracket.
_LOCAL_PART = re.compile(r"[^\s@<>]+")


class Pair(NamedTuple):
    """A job's two Notes: `po_note` Note A (the PO), `request_note` Note B
    (the amended report request). Each one's `internal_no` is the client
    ref, the Client Ref No. its project is searched by. `older_copies`: the
    Note IDs of the other listed copies of these two Notes;
    `older_requests`: those that are Note Bs; `solve_copies`: none of them
    may be another job's (`_only_copies`). `two_jobs`: an
    older pair that is not just copies could be a job too (`_other_pair`)."""

    po_note: EligibleNote
    request_note: EligibleNote
    older_copies: tuple[str, ...] = ()
    older_requests: tuple[str, ...] = ()
    solve_copies: bool = False
    two_jobs: bool = False


def request_sender(source: str | None, domain: str) -> bool:
    """Note B's Source rule, in one place: a bare address ending with
    `domain` ("@" then the domain). Open question A3-4 (SPEC.md): the
    expected Source text, the staff sender's bare address, is confirmed by
    the V.2 spike; a correction changes this rule only."""
    if source is None or not source.endswith(domain):
        return False
    return _LOCAL_PART.fullmatch(source[: -len(domain)]) is not None


def client_ref(cell: str) -> str | None:
    """Note B's client ref: the one run of exactly 6 digits in a title
    holding the word `AMENDED` anywhere, else None."""
    if REQUEST_TITLE.search(cell) is None:
        return None
    runs = _SIX_DIGITS.findall(cell)
    return runs[0] if len(runs) == 1 else None


def sent_at(cell: str | None) -> datetime | None:
    """The Date cell as a date and time, else None (no cell, another shape,
    or no such day)."""
    match = _DATE.fullmatch(cell or "")
    if match is None or match.group(2) not in _MONTHS:
        return None
    day, _, year, hour, minute = match.groups()
    try:
        return datetime(
            int(year), _MONTHS[match.group(2)], int(day), int(hour), int(minute)
        )
    except ValueError:
        return None


def _same_po(row: NotePoolRow) -> object:
    return title_po(row.subject_note)


def _same_request(row: NotePoolRow) -> object:
    return row.source, row.subject_note


def _higher_id(
    tied: Sequence[NotePoolRow], same: Callable[[NotePoolRow], object]
) -> list[NotePoolRow]:
    """Of Notes sent in the same minute, the one with the higher Note ID, as
    a number; all of them (still a tie) when they are not copies of one Note
    (`same` differs), or an ID is not a number or is listed twice."""
    if len({same(copy) for copy in tied}) != 1:
        return list(tied)
    if not all(re.fullmatch(r"[0-9]+", copy.note_id) for copy in tied):
        return list(tied)
    highest = max(int(copy.note_id) for copy in tied)
    return [copy for copy in tied if int(copy.note_id) == highest]


def _latest(
    copies: Sequence[NotePoolRow], same: Callable[[NotePoolRow], object]
) -> tuple[datetime, NotePoolRow] | None:
    """The one copy sent last, if it is untouched (Project and Assignee
    `---`); None when there is no copy, any copy's Date can't be read, two
    share the latest Date (unless `_higher_id` tells them apart), or the
    latest is linked or assigned."""
    dated = [(sent_at(copy.date), copy) for copy in copies]
    known = [(when, copy) for when, copy in dated if when is not None]
    if not known or len(known) != len(dated):
        return None
    latest = max(when for when, _ in known)
    newest = _higher_id([copy for when, copy in known if when == latest], same)
    if len(newest) != 1:
        return None
    pick = newest[0]
    if pick.project != UNASSIGNED or pick.assignee != UNASSIGNED:
        return None
    return latest, pick


def _other_pair(
    po_copies: Sequence[NotePoolRow],
    requests: Sequence[NotePoolRow],
    note_a: NotePoolRow,
    note_b: NotePoolRow,
) -> bool:
    """Any other Note A and Note B within the window, one of them not a copy
    of the latest pair's: which request belongs to which PO is a person's to
    say. One linked or assigned now counts too: it can be given back."""
    for a in po_copies:
        for b in requests:
            if a is note_a or b is note_b:
                continue
            if _same_po(a) == _same_po(note_a) and (
                _same_request(b) == _same_request(note_b)
            ):
                continue  # only copies: ignored once the latest is booked
            sent_a, sent_b = sent_at(a.date), sent_at(b.date)
            if sent_a and sent_b and abs(sent_a - sent_b) <= PAIR_WINDOW:
                return True
    return False


def _only_copies(
    po_copies: Sequence[NotePoolRow], requests: Sequence[NotePoolRow]
) -> bool:
    """Every listed Note of the client ref is a copy of one PO Note or one
    request, every request has a PO Note within the window, and there are at
    least as many PO Notes as requests. A request never says which PO it is
    for, so with another PO listed, or perhaps still to come, an older one
    may be that PO's: ignored, never Solved."""
    if len(po_copies) < len(requests):
        return False
    if len({_same_po(a) for a in po_copies}) != 1:
        return False
    if len({_same_request(b) for b in requests}) != 1:
        return False
    sent = [when for a in po_copies if (when := sent_at(a.date)) is not None]
    return all(
        (when := sent_at(b.date)) is not None
        and any(abs(when - a) <= PAIR_WINDOW for a in sent)
        for b in requests
    )


def pairs(
    rows: Sequence[NotePoolRow], *, sender: str, request_domain: str
) -> tuple[Pair, ...]:
    """Every job on the list, latest sent Note A first (module docstring); the
    caller books none marked `two_jobs`.
    `sender`: Note A's Source; `request_domain`: Note B's, "@" then the
    domain."""
    po_notes: dict[str, list[NotePoolRow]] = {}
    requests: dict[str, list[NotePoolRow]] = {}
    for row in rows:
        po = title_po(row.subject_note) if row.source == sender else None
        if po is not None:
            po_notes.setdefault(po.split("/")[0], []).append(row)
        elif request_sender(row.source, request_domain):
            ref = client_ref(row.subject_note)
            if ref is not None:
                requests.setdefault(ref, []).append(row)
    found = []
    for ref, copies in po_notes.items():
        asked = requests.get(ref, ())
        note_a = _latest(copies, _same_po)
        note_b = _latest(asked, _same_request)
        if note_a is None or note_b is None:
            continue
        if abs(note_a[0] - note_b[0]) > PAIR_WINDOW:
            continue  # never an older copy inside the window instead
        older_pos, older_requests = (
            tuple(
                copy.note_id
                for copy in group
                if copy.note_id != pick.note_id and same(copy) == same(pick)
            )
            for group, pick, same in (
                (copies, note_a[1], _same_po),
                (asked, note_b[1], _same_request),
            )
        )
        other = _other_pair(copies, asked, note_a[1], note_b[1])
        solve = bool(older_pos + older_requests) and _only_copies(copies, asked)
        found.append((note_a, note_b[1], ref, older_pos, older_requests, solve, other))
    # Latest sent Note A first; one minute shared by two jobs: newer ID first.
    found.sort(
        key=lambda job: (job[0][0], len(job[0][1].note_id), job[0][1].note_id),
        reverse=True,
    )
    return tuple(
        Pair(
            po_note=EligibleNote(
                note_id=a.note_id, internal_no=ref, title=a.subject_note
            ),
            request_note=EligibleNote(
                note_id=b.note_id, internal_no=ref, title=b.subject_note
            ),
            older_copies=older_pos + older_requests,
            older_requests=older_requests,
            solve_copies=solve,
            two_jobs=other,
        )
        for (_, a), b, ref, older_pos, older_requests, solve, other in found
    )
