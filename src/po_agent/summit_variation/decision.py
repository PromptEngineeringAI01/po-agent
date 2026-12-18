"""Agent 3's decision engine (task 10.7; SPEC.md -> Agent 3: Summit
variations, Decision checks and skip reasons).

Pure functions, no browser code, as `summit/decision.py`. `decide()` applies
SPEC's table in its order, cheap first, so a PDF that isn't a
re-certification costs no project search: both Notes' link; Note B's body
(task 10.9); Note B's files, at least one, each downloaded with its name,
any type, nothing else checked on them (decisions, 18 Dec 2026); Note A's
one PDF; the PDF rows on both readers' text
(`reader_rules.check_pdf`, 10.4); the PDF's PO against Note A's title and
Note B's client ref (as paired and as its list title reads); the title's and
the PDF's company in Summit's table; then the one project lookup:
Summit's project rule and Client Internal No., the target tasks, their
Variation buttons and the Site Classification task's Owner (cases a and
c). The title's, the PDF's and the project's company need not be one row
(Joey, 17 Dec 2026), as Agent 2's; only the project's Company row is used
after that. Each target carries its new Variation's
owner (Joey, 14 Dec 2026): `variation_owner_kept` when the task's Stage
Table Certify Analysis person (the peek's `certified_by`) is exactly that
name, else `variation_owner_default`; V3 assigns it for a company in
`variation_owner_assigned_companies` (Summit Homes Display), else checks
the owner the MySys admin set.
The first failing check decides; anything uncertain is a skip. No
duplicate check against MySys (SPEC: one PO can carry several Variation
requests). Summit's title parts, project match and company table are
reused from `summit/`, never copied.
"""

from collections.abc import Callable, Sequence

from po_agent.b1.readers import PdfTexts
from po_agent.core.config import Company, VariationProfile
from po_agent.core.models import (
    Attachment,
    MySysLookup,
    NoteSnapshot,
    Skip,
    SkipReason,
    TaskWithVariations,
)
from po_agent.mysys.tasks import CANCELLED
from po_agent.summit.company import fold, row_for
from po_agent.summit.decision import match_project, title_parts
from po_agent.summit_variation import reader_rules as rules
from po_agent.summit_variation.eligibility import client_ref as title_client_ref
from po_agent.summit_variation.models import (
    SITE_CLASSIFICATION,
    TARGETS_BY_CASE,
    VariationProceed,
    VariationTarget,
)


def _skip(reason: SkipReason) -> Skip:
    return Skip(reason=reason)


def target_task(
    tasks: Sequence[TaskWithVariations], name: str
) -> TaskWithVariations | None:
    """The one top-level task named exactly `name` that is not Cancelled;
    Cancelled ones of that name are ignored (Joey, 1 Dec 2026: "use the
    normal one"). None when there is no such task or more than one, or when
    any task of that name has a status not read (it may be the live one)."""
    named = [task for task in tasks if task.name == name]
    statuses = [task.status.strip() for task in named]
    if not all(statuses):
        return None
    live = [
        task
        for task, status in zip(named, statuses, strict=True)
        if status != CANCELLED
    ]
    return live[0] if len(live) == 1 else None


def decide(
    note: NoteSnapshot,
    request: NoteSnapshot,
    client_ref: str,
    texts: PdfTexts,
    lookup: Callable[[], MySysLookup],
    *,
    companies: Sequence[Company],
    profile: VariationProfile,
    request_files: Sequence[Attachment],
) -> Skip | VariationProceed:
    """SPEC's Agent 3 decision table in order on Note A's window as read
    (`note`), Note B's (`request`), each with its title from the Note Pool
    list read (a window's title is never read; decisions, 7 Dec 2026), and
    Note B's client ref (the job's list read, 10.5; its title must hold the
    same),
    both readers' text of Note A's PDF, Summit's
    company table, Agent 3's client file (the owners) and Note B's files
    as the peek downloaded them (`request_files`). `lookup` is
    the read-only project read in MySys, Agent 3's Tasks read included:
    called once, and only when every Note, PDF, PO and company check before
    it passes."""
    if note.project_linked or request.project_linked:
        return _skip(SkipReason.NOTE_ALREADY_LINKED)
    # Each Variation's Note: an empty or unreadable body (the peek reads an
    # unreadable one as "") books nothing (Joey, 2 Dec 2026).
    if not request.body.strip():
        return _skip(SkipReason.NO_REQUEST_BODY)
    # Every Note B file is uploaded, any type, no check on it (Joey, 18 Dec
    # 2026); none to upload, or one not downloaded (a link with no name):
    # no Variation (safe side, Joey to confirm).
    downloaded = tuple(file.name for file in request_files)
    if not downloaded or downloaded != request.attachment_names:
        return _skip(SkipReason.NO_REQUEST_ATTACHMENT)
    names = note.attachment_names
    if len(names) > 1:  # any second attachment, as Summit's
        return _skip(SkipReason.MULTIPLE_PDFS)
    if not names or not names[0].lower().endswith(".pdf"):
        return _skip(SkipReason.NO_PDF)
    reading = rules.check_pdf(texts)
    if isinstance(reading, Skip):
        return reading
    if reading.case is None:  # check_pdf gives a case or a skip
        return _skip(SkipReason.NOT_RECERTIFICATION)
    title_company, title_po = title_parts(note.title)
    if not title_po or reading.po_number != title_po:
        return _skip(SkipReason.PO_MISMATCH)
    # Note B's client ref as the job paired it and as its list title reads
    # (10.5's Note B title rule, SPEC.md -> Agent 3, Two Notes per job): the
    # same list read, so this proves the decision got the paired Note B, not
    # that its window agrees (decisions, 7 Dec 2026, PR 252 review, Nit 1).
    if not client_ref or title_client_ref(request.title) != client_ref:
        return _skip(SkipReason.PO_MISMATCH)
    if reading.po_number.split("/")[0] != client_ref:
        return _skip(SkipReason.PO_MISMATCH)
    # Each a Summit name; they need not agree (decisions, 17 Dec 2026).
    named = (row_for(name, companies) for name in (title_company, reading.company))
    if any(row is None for row in named):
        return _skip(SkipReason.COMPANY_UNKNOWN)

    found = lookup()
    matched = match_project(found.search_rows, found.more_pages, client_ref, companies)
    if isinstance(matched, Skip):
        return matched
    pln, project_row = matched
    if fold(found.project_internal_no) != fold(client_ref):
        return _skip(SkipReason.UNEXPECTED_SCREEN)

    tasks: list[TaskWithVariations] = []
    for name in TARGETS_BY_CASE[reading.case]:
        task = target_task(found.variation_tasks, name)
        if task is None:
            return _skip(SkipReason.TASK_NOT_FOUND)
        tasks.append(task)
    if not all(task.variation_button for task in tasks):
        return _skip(SkipReason.NO_VARIATION_BUTTON)
    certifiers = {read.task_no: read.completed_by for read in found.certified_by}
    assigned = project_row.name in profile.variation_owner_assigned_companies
    targets = []
    for task in tasks:
        # Site Classification's Owner: one of its engineers or pools, exact
        # names (Joey, 1 and 8 Dec 2026), else nothing is booked. It no
        # longer names the Variation's owner (kept, safe side, 14 Dec 2026).
        known = (
            *profile.site_classification_owners,
            *profile.site_classification_pool_owners,
        )
        if task.name == SITE_CLASSIFICATION and task.owner not in known:
            return _skip(SkipReason.OWNER_UNKNOWN)
        targets.append(_owner_target(task, certifiers, assigned, profile))
    return VariationProceed(
        note_id=note.note_id,
        request_note_id=request.note_id,
        case=reading.case,
        pln=pln,
        internal_no=client_ref,
        po_number=reading.po_number,
        request_body=request.body,
        pdf_file_name=names[0],
        pdf_bytes=texts.data,
        request_files=tuple(request_files),
        targets=tuple(targets),
        # V5: Note B to the client file's user (case c: Solved instead).
        request_assignee=profile.request_note_assignee,
    )


def _owner_target(
    task: TaskWithVariations,
    certifiers: dict[str, str],
    assigned: bool,
    profile: VariationProfile,
) -> VariationTarget:
    """Joey, 14 Dec 2026: the task's Stage Table "Certify Analysis"
    Completed By exactly `variation_owner_kept` -> that name, anyone else,
    no row or blank -> `variation_owner_default`; both tasks alike. An
    assigned company's (Summit Homes Display) V3 assigns it; its Stage
    Table not read: nothing assigned, an alert (safe side, Joey to
    confirm). Every other company's V3 checks it; not read: the default."""
    certified = certifiers.get(task.task_no)
    if certified is None and assigned:
        return VariationTarget(task=task, stage_owner="", owner_step="alert")
    owner = profile.variation_owner_default
    if certified == profile.variation_owner_kept:
        owner = profile.variation_owner_kept
    if assigned:
        return VariationTarget(task=task, stage_owner=owner, owner_step="assign")
    return VariationTarget(task=task, stage_owner=owner, owner_step="check")
