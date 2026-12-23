"""Summit's decision engine (task 9.9; SPEC.md -> Client 2: Summit Home,
Decision checks and skip reasons, Creator table).

Pure functions, no browser code, as `b1/decision.py`. `decide()` applies
SPEC's table in its order, cheap first, so a non-compaction PDF costs no
project search: the Note checks; the PDF checks on both readers' text
(`reader_rules.check_pdf`, task 9.7); the PDF's PO against the Note title's;
the title's and the PDF's company in the creator table; the PDF's site
address (`address.read_site`: both readers; readers that read different
sites skip); then the one project lookup: the project match and its Client
Internal No., the project's Address against the site address
(`address.project_matches`), the duplicate check and the creator. The first
failing check decides; anything uncertain is a skip. Since 10 Dec 2026 no
company names are compared: the identity link is the PO and the project; the
address is a lenient second check that skips only on another street name or
suburb (decisions).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from po_agent.b1.readers import PdfTexts
from po_agent.core.config import Company
from po_agent.core.models import (
    BASE_CUT,
    COMPACTION_TEST,
    CreatorRow,
    MySysLookup,
    NewTask,
    NoteSnapshot,
    Proceed,
    ProjectLookup,
    SearchRow,
    Skip,
    SkipReason,
    TaskName,
)
from po_agent.mysys.tasks import CANCELLED
from po_agent.summit import address
from po_agent.summit import reader_rules as rules
from po_agent.summit.company import fold, row_for
from po_agent.summit.models import PO_PATTERN, SummitProceed

# The title shape <company> - <any text> - PO: <PO> - <any word>.
_TITLE_COMPANY_END = " - "
_TITLE_PO = re.compile(r"(?<![0-9A-Za-z])PO:\s*(\S*)")
# A Task Creator or Project Creator that names nobody.
_NO_CREATOR = ("", "---")


def _skip(reason: SkipReason) -> Skip:
    return Skip(reason=reason)


def title_parts(title: str) -> tuple[str, str]:
    """The Note title's company (the text before the first " - ", trimmed)
    and its PO, "" when the title doesn't hold exactly one well-formed
    `PO: <d>/<d>/<d>`."""
    company = title.split(_TITLE_COMPANY_END, 1)[0].strip()
    values = _TITLE_PO.findall(title)
    po = values[0] if len(values) == 1 else ""
    return company, po if re.fullmatch(PO_PATTERN, po) else ""


def match_project(
    rows: Sequence[SearchRow],
    more_pages: bool,
    client_ref: str,
    companies: Sequence[Company],
    *,
    drop_cancelled: bool = False,
) -> Skip | tuple[str, Company]:
    """The one project whose Client Ref No. (trimmed, any case) is
    `client_ref` and whose Company names a table row: its pln and that row.
    None -> PROJECT_NOT_FOUND; more than one, or a second page ->
    PROJECT_AMBIGUOUS. The same row shown twice is one project. With
    `drop_cancelled` (Agent 2; decisions, 4 Dec 2026) a row whose Status
    reads exactly Cancelled, trimmed, is dropped first."""
    wanted = fold(client_ref)
    found: dict[tuple[str, str], Company] = {}
    for row in rows:
        if drop_cancelled and row.status.strip() == CANCELLED:
            continue
        company = row_for(row.company, companies)
        if wanted and fold(row.client_ref_no) == wanted and company is not None:
            found[(row.pln, company.name)] = company
    if more_pages or len(found) > 1:
        return _skip(SkipReason.PROJECT_AMBIGUOUS)
    if not found:
        return _skip(SkipReason.PROJECT_NOT_FOUND)
    ((pln, _), company), *_ = found.items()
    return pln, company


@dataclass(frozen=True)
class SummitProjectRule:
    """Summit's project match rule for the driver's project reads (the
    peek's lookup, the hold re-check, W1's reopen; core.models.ProjectRule):
    `match_project` on the creator table, then the opened project's Client
    Internal No. equal to the Client Ref No. again. Agent 2's rule
    (`agent_2`) also drops Cancelled search rows (decisions, 4 Dec 2026),
    reads the creators (`read_creator`; `agent`: Agent 2's user name;
    decisions, 23 Dec 2026) and the live compaction tasks' PO Numbers
    (decisions, 15 Dec 2026); Agent 3's keeps them off (safe side, Joey to
    confirm)."""

    companies: tuple[Company, ...]
    agent: str = field(default="", kw_only=True)
    drop_cancelled: bool = field(default=False, kw_only=True)
    reads_project_creator: bool = field(default=False, kw_only=True)
    reads_task_pos: bool = field(default=False, kw_only=True)

    @classmethod
    def agent_2(cls, companies: Sequence[Company], agent: str) -> "SummitProjectRule":
        """Summit Agent 2's rule (SPEC.md -> Client 2, Decision checks)."""
        return cls(
            tuple(companies),
            agent=agent,
            drop_cancelled=True,
            reads_project_creator=True,
            reads_task_pos=True,
        )

    def match(
        self, rows: Sequence[SearchRow], more_pages: bool, internal_no: str
    ) -> Skip | str:
        matched = match_project(
            rows,
            more_pages,
            internal_no,
            self.companies,
            drop_cancelled=self.drop_cancelled,
        )
        return matched if isinstance(matched, Skip) else matched[0]

    def judge(self, lookup: MySysLookup, internal_no: str) -> Skip | str:
        pln = self.match(lookup.search_rows, lookup.more_pages, internal_no)
        if isinstance(pln, Skip):
            return pln
        if fold(lookup.project_internal_no) != fold(internal_no):
            return _skip(SkipReason.UNEXPECTED_SCREEN)
        return pln

    def recheck(self, lookup: MySysLookup, proceed: Proceed) -> bool:
        """W1's reopen (task 9.14; SPEC: The take and the booking): for a
        previous-task row, the same rule on the project read now must give
        the creator decided (decisions, 23 Dec 2026). A fixed creator's row
        takes nothing more from the project."""
        if not isinstance(proceed, SummitProceed):
            return False
        if not proceed.creator_from_project:
            return True
        return read_creator(lookup, self.agent) == proceed.creator


def read_creator(found: MySysLookup, agent: str) -> str | None:
    """A previous-task row's creator (Joey, 23 Dec 2026): the Task Creator of
    the highest task number, Variations included, leaving out Cancelled ones,
    those Lodged By `agent` (Agent 2: its own may hold a wrong creator) and
    those naming nobody; when none is left, the Project Creator. None
    (CREATOR_UNKNOWN) when not sure: the tasks not read whole, none shown at
    all (a table slower than the wait looks the same), one not readable or
    shown twice differently before the creator is found, or no Project
    Creator either."""
    if not found.creator_rows:
        return None
    by_number: dict[int, set[CreatorRow]] = {}
    for row in found.creator_rows:
        by_number.setdefault(int(row.task_no.removeprefix("tsk_")), set()).add(row)
    for _, rows in sorted(by_number.items(), reverse=True):
        row, *others = rows
        if others or not row.lodged_by.strip() or not row.status.strip():
            return None
        if row.status.strip() == CANCELLED or row.lodged_by.strip() == agent:
            continue
        if row.task_creator.strip() not in _NO_CREATOR:
            return row.task_creator.strip()
    project_creator = found.project_creator.strip()
    return None if project_creator in _NO_CREATOR else project_creator


def is_other_po(shown: str, po_number: str) -> bool:
    """A task's PO Number is surely another PO of the same Summit job: both
    `<d>/<d>/<d>`, the first two groups equal and the last another number
    (`/1` is `/01`; decisions, 15 Dec 2026). Anything else (this PO,
    another job's, text around it) is not sure."""
    shown = shown.strip()
    if not (re.fullmatch(PO_PATTERN, shown) and re.fullmatch(PO_PATTERN, po_number)):
        return False
    *job, last = po_number.split("/")
    *shown_job, shown_last = shown.split("/")
    return shown_job == job and int(shown_last) != int(last)


def is_this_po(shown: str, po_number: str) -> bool:
    """A task's PO Number is this PO: both `<d>/<d>/<d>`, each group the same
    number (`6` is `06`). Never true together with `is_other_po`."""
    shown = shown.strip()
    if not (re.fullmatch(PO_PATTERN, shown) and re.fullmatch(PO_PATTERN, po_number)):
        return False
    return [int(n) for n in shown.split("/")] == [int(n) for n in po_number.split("/")]


def _task_rows(found: MySysLookup, name: str) -> list[tuple[str, str]]:
    """(number, status) of every row of the tasks called `name`."""
    rows = [
        (task.task_no, task.status)
        for task in found.project_tasks
        if task.name.strip() == name
    ]
    if name == COMPACTION_TEST:
        rows += [(task.task_no, task.status) for task in found.tasks]
    return rows


def live_task_nos(found: MySysLookup, name: str) -> tuple[str, ...]:
    """The tasks called `name` not Cancelled. Every row is read, not one
    status per number, so a number shown twice, once not Cancelled, still
    counts (9.9 review)."""
    rows = _task_rows(found, name)
    live = [task_no for task_no, status in rows if status.strip() != CANCELLED]
    return tuple(dict.fromkeys(live))


def task_to_make(
    found: MySysLookup, name: TaskName, po_number: str
) -> Skip | NewTask | None:
    """What one ordered item needs (SPEC.md -> Client 2, Base Cut Inspection,
    What is booked): a NewTask when every live task of its name was read and
    is surely another PO of the same job (`is_other_po`; decisions, 15 Dec
    2026), or there is none; None when at least one is this PO's and the rest
    surely others': already made. Anything not sure is DUPLICATE_TASK. A
    Cancelled task never blocks (Joey, 25 Nov 2026)."""
    live = live_task_nos(found, name)
    made = False
    for task_no in live:
        shown = [po.po_number for po in found.task_pos if po.task_no == task_no]
        if shown and all(is_this_po(po, po_number) for po in shown):
            made = True
        elif not shown or not all(is_other_po(po, po_number) for po in shown):
            return _skip(SkipReason.DUPLICATE_TASK)
    if made:
        return None
    return NewTask(
        name=name,
        existing_task_nos=tuple(dict.fromkeys(n for n, _ in _task_rows(found, name))),
        other_pos=tuple(po for po in found.task_pos if po.task_no in live),
    )


def decide(
    note: NoteSnapshot,
    original_assignee: str,
    texts: PdfTexts,
    lookup: ProjectLookup,
    *,
    companies: Sequence[Company],
    agent: str,
) -> Skip | SummitProceed:
    """SPEC's Summit decision table in order on the Note window as read
    (its title too), the Note's original assignee, both readers' text of
    its PDF, the creator table and Agent 2's user name. `lookup` is the
    read-only project read in MySys, asked for the ordered items' tasks only:
    called once, and only when every Note, PDF, PO and company check before
    it passes."""
    if note.project_linked:
        return _skip(SkipReason.NOTE_ALREADY_LINKED)
    names = note.attachment_names
    if len(names) > 1:  # any second attachment, as B1's link count
        return _skip(SkipReason.MULTIPLE_PDFS)
    if not names or not names[0].lower().endswith(".pdf"):
        return _skip(SkipReason.NO_PDF)
    reading = rules.check_pdf(texts)
    if isinstance(reading, Skip):
        return reading
    title_company, title_po = title_parts(note.title)
    if not title_po or reading.po_number != title_po:
        return _skip(SkipReason.PO_MISMATCH)
    title_row = row_for(title_company, companies)
    pdf_row = row_for(reading.company, companies)
    if title_row is None or pdf_row is None:
        return _skip(SkipReason.COMPANY_UNKNOWN)
    site = address.read_site(texts)
    if isinstance(site, Skip):
        return site

    client_ref = reading.po_number.split("/")[0]
    ordered: tuple[TaskName, ...] = (
        *((COMPACTION_TEST,) if reading.compaction else ()),
        *((BASE_CUT,) if reading.base_cut else ()),
    )
    # The compaction's tasks are what a lookup reads unless asked.
    found = lookup() if ordered == (COMPACTION_TEST,) else lookup(ordered)
    matched = match_project(
        found.search_rows,
        found.more_pages,
        client_ref,
        companies,
        drop_cancelled=True,  # Agent 2 (decisions, 4 Dec 2026)
    )
    if isinstance(matched, Skip):
        return matched
    pln, project_row = matched
    if fold(found.project_internal_no) != fold(client_ref):
        return _skip(SkipReason.UNEXPECTED_SCREEN)
    # The names need not agree; the address skips only on another street
    # name or suburb (decisions, 10 Dec 2026, lenient address check).
    unmatched = address.project_matches(site, found.address)
    if unmatched is not None:
        return _skip(unmatched)
    to_make: dict[str, NewTask] = {}
    for name in ordered:
        task = task_to_make(found, name, reading.po_number)
        if isinstance(task, Skip):
            return task
        if task is not None:
            to_make[name] = task
    if not to_make:  # every ordered item's task is already made
        return _skip(SkipReason.DUPLICATE_TASK)
    compaction = to_make.get(COMPACTION_TEST)

    creator_from_project = project_row.creator_rule == "previous_task"
    creator = (
        read_creator(found, agent) if creator_from_project else project_row.creator
    )
    if creator is None:
        return _skip(SkipReason.CREATOR_UNKNOWN)
    return SummitProceed(
        note_id=note.note_id,
        internal_no=client_ref,
        pln=pln,
        po_number=reading.po_number,
        email_body=note.body,
        pdf_file_name=names[0],
        pdf_bytes=texts.data,
        existing_task_nos=tuple(task.task_no for task in found.tasks),
        other_pos=compaction.other_pos if compaction is not None else (),
        compaction=compaction is not None,
        base_cut=to_make.get(BASE_CUT),
        creator=creator,
        original_assignee=original_assignee,
        creator_from_project=creator_from_project,
    )
