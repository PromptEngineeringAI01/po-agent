"""Seam 1, Agent 3's decision engine (task 10.7; SPEC.md -> Agent 3: Summit
variations, Decision checks and skip reasons; tasks/plan.md 10.7).

`summit_variation.decision.decide()` takes Note A's window as read (the PO),
Note B's (the AMENDED REPORT request) and its client ref, both readers' text
of Note A's PDF (B1's `PdfTexts`), the project lookup as a callable (its
Agent 3 Tasks read, 10.6, included), Summit's company table, Agent 3's
client file and Note B's files as the peek downloaded them. It applies
SPEC's table in order: already linked, Note B's body, Note B's files (at
least one; any type, no check on them: Joey, 18 Dec 2026), attachment, the
PDF rows (10.4's `check_pdf`), PO number, companies known, then (one lookup)
project, target tasks, Variation button and stage owner. Each target's
Variation owner comes from its task's Stage Table as the lookup read it
(Joey, 14 Dec 2026), assigned on Summit Homes Display, checked on the other
Summit companies. One case per row and per case (decide_cases.toml); fake
values only; zero false PROCEED.
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from po_agent.b1.readers import PdfTexts
from po_agent.core.config import VariationProfile, load_client
from po_agent.core.models import (
    Attachment,
    MySysLookup,
    NoteSnapshot,
    Proceed,
    ProjectTask,
    SearchRow,
    Skip,
    SkipReason,
    TaskWithVariations,
)
from po_agent.summit_variation.decision import decide
from po_agent.summit_variation.models import VariationProceed, VariationTarget
from po_agent.summit_variation.reader_rules import Case

HERE = Path(__file__).parent
PO = tomllib.loads((HERE / "reader_cases.toml").read_text(encoding="utf-8"))["po"]
_RAW = tomllib.loads((HERE / "decide_cases.toml").read_text(encoding="utf-8"))
CASES: list[dict[str, Any]] = _RAW["case"]
COMPANIES = load_client("summit", "live").company
_PROFILE = load_client("summit_variation", "live")
assert isinstance(_PROFILE, VariationProfile)
PROFILE: VariationProfile = _PROFILE
PDF_BYTES = b"%PDF-stand-in"
NOTE_A_ID = "900001"
NOTE_B_ID = "900002"
# SPEC's rows decided before the one project lookup (cheap first).
BEFORE_LOOKUP = {
    SkipReason.NOTE_ALREADY_LINKED,
    SkipReason.NO_REQUEST_BODY,
    SkipReason.NO_REQUEST_ATTACHMENT,
    SkipReason.NO_PDF,
    SkipReason.MULTIPLE_PDFS,
    SkipReason.PDF_UNREADABLE,
    SkipReason.NOT_RECERTIFICATION,
    SkipReason.READERS_DISAGREE,
    SkipReason.PO_MISMATCH,
    SkipReason.COMPANY_UNKNOWN,
}
# SPEC -> Agent 3, Decision checks: every skip reason its table names. No
# COMPANY_MISMATCH (Joey, 17 Dec 2026).
AGENT3_TABLE = BEFORE_LOOKUP | {
    SkipReason.PROJECT_NOT_FOUND,
    SkipReason.PROJECT_AMBIGUOUS,
    SkipReason.UNEXPECTED_SCREEN,
    SkipReason.TASK_NOT_FOUND,
    SkipReason.NO_VARIATION_BUTTON,
    SkipReason.OWNER_UNKNOWN,
}


def _replaced(text: str, pairs: list[list[str]]) -> str:
    for old, new in pairs:
        assert old in text, f"replace target not in the text: {old!r}"
        text = text.replace(old, new)
    return text


def texts_of(case: dict[str, Any]) -> PdfTexts:
    plumber, pypdf = PO["plumber"], PO["pypdf"]
    if case.get("pdf") in ("a", "c"):
        base = _RAW[f"case_{case['pdf']}"]
        plumber = _replaced(plumber, base.get("pdf_replace", []))
        pypdf = _replaced(pypdf, base.get("pdf_replace", []))
        plumber = _replaced(plumber, base["plumber_replace"])
        pypdf = _replaced(pypdf, base["pypdf_replace"])
    plumber = _replaced(plumber, case.get("pdf_replace", []))
    pypdf = _replaced(pypdf, case.get("pdf_replace", []))
    plumber = _replaced(plumber, case.get("plumber_replace", []))
    pypdf = _replaced(pypdf, case.get("pypdf_replace", []))
    empty = case.get("empty")
    return PdfTexts(
        plumber="" if empty == "plumber" else plumber,
        pypdf="" if empty == "pypdf" else pypdf,
        data=PDF_BYTES,
    )


def note_a_of(case: dict[str, Any]) -> NoteSnapshot:
    base = _RAW["note"]
    return NoteSnapshot(
        note_id=NOTE_A_ID,
        title=case.get("title", base["title"]),
        body="Fake PO email words",
        attachment_names=tuple(case.get("attachments", base["attachments"])),
        project_linked=case.get("linked", base["linked"]),
        assignee="---",
    )


def request_names_of(case: dict[str, Any]) -> tuple[str, ...]:
    return tuple(case.get("request_attachments", _RAW["request"]["attachments"]))


def note_b_of(case: dict[str, Any]) -> NoteSnapshot:
    base = _RAW["request"]
    return NoteSnapshot(
        note_id=NOTE_B_ID,
        title=case.get("request_title", base["title"]),
        body=case.get("request_body", base["body"]),
        attachment_names=request_names_of(case),
        project_linked=case.get("request_linked", base["linked"]),
        assignee="---",
    )


def files_of(case: dict[str, Any]) -> tuple[Attachment, ...]:
    """Note B's files as the peek downloads them: each link's, in order,
    or none when a link has no file name."""
    names = request_names_of(case)
    if not all(names):
        return ()
    return tuple(Attachment(name=name, data=f"fake {name}".encode()) for name in names)


def tasks_of(case: dict[str, Any]) -> tuple[TaskWithVariations, ...]:
    return tuple(
        TaskWithVariations.model_validate(
            {**task, "variations": tuple(task["variations"])}
        )
        for task in case.get("tasks", _RAW["lookup"]["tasks"])
    )


def lookup_of(case: dict[str, Any]) -> MySysLookup:
    base = _RAW["lookup"]
    tasks = tasks_of(case)
    # The Stage Table read (Joey, 14 Dec 2026), as plain values: the shared
    # model checks them; left out: no Stage Table read.
    certified = (
        {"certified_by": tuple(case["certified_by"])} if "certified_by" in case else {}
    )
    return MySysLookup(
        **certified,
        search_rows=tuple(
            SearchRow(**row) for row in case.get("search_rows", base["search_rows"])
        ),
        more_pages=case.get("more_pages", base["more_pages"]),
        project_internal_no=case.get("internal_no", base["internal_no"]),
        project_tasks=tuple(
            ProjectTask(
                task_no=t.task_no,
                name=t.name,
                status=t.status,
                task_creator=t.task_creator,
            )
            for t in tasks
        ),
        variation_tasks=tasks,
    )


class FakeLookup:
    """The project lookup decide() may call: records each call."""

    def __init__(self, found: MySysLookup) -> None:
        self.found = found
        self.calls = 0

    def __call__(self) -> MySysLookup:
        self.calls += 1
        return self.found


def run(case: dict[str, Any]) -> tuple[Skip | VariationProceed, FakeLookup]:
    lookup = FakeLookup(lookup_of(case))
    result = decide(
        note_a_of(case),
        note_b_of(case),
        case.get("client_ref", _RAW["request"]["client_ref"]),
        texts_of(case),
        lookup,
        companies=COMPANIES,
        profile=PROFILE,
        request_files=files_of(case),
    )
    return result, lookup


def _targets(result: VariationProceed) -> list[dict[str, str]]:
    return [
        {
            "task_no": target.task.task_no,
            "name": target.task.name,
            "stage_owner": target.stage_owner,
            "owner_step": target.owner_step,
        }
        for target in result.targets
    ]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_variation_decide_case(case: dict[str, Any]) -> None:
    result, _ = run(case)
    if "expect_skip" in case:
        assert result == Skip(reason=SkipReason(case["expect_skip"]))
        return
    assert isinstance(result, VariationProceed)
    assert result.case is Case(case["expect_case"])
    assert result.pln == case["expect_pln"]
    assert result.po_number == case["expect_po"]
    assert result.internal_no == case["expect_po"].split("/")[0]
    assert _targets(result) == case["expect_targets"]


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_the_lookup_runs_once_and_only_after_the_note_pdf_po_and_company_checks(
    case: dict[str, Any],
) -> None:
    _, lookup = run(case)
    early = "expect_skip" in case and SkipReason(case["expect_skip"]) in BEFORE_LOOKUP
    assert lookup.calls == (0 if early else 1)


def test_proceed_carries_both_notes_the_pdf_and_note_b_s_body() -> None:
    result, _ = run(next(c for c in CASES if c["id"] == "case-a"))
    assert isinstance(result, VariationProceed)
    assert result.note_id == NOTE_A_ID
    assert result.request_note_id == NOTE_B_ID
    # The Variation's Note is Note B's body, as read (line breaks kept).
    assert (
        result.request_body == "Fake request line\nFake change words\n\nFake Disclaimer"
    )
    assert result.pdf_file_name == "fake-123456_020_03.pdf"
    assert result.pdf_bytes == PDF_BYTES
    assert result.po_number == "123456/020/03"
    assert result.internal_no == "123456"
    assert result.request_files == (
        Attachment(name="fake-123456_PLANS.pdf", data=b"fake fake-123456_PLANS.pdf"),
    )


def test_each_variation_gets_the_pdf_then_every_note_b_file_in_order() -> None:
    """Joey, 17-18 Dec 2026: "upload the plan to the task in the second
    email titled Amended"; "The attachments in the email must be uploaded,
    no need to check". Note A's PDF first, as before, then each of Note
    B's files as its window lists them, each with the type its name gives
    and the names MySys may file it as."""
    case = next(c for c in CASES if c["id"] == "note-b-image-and-two-other-files")
    result, _ = run(case)
    assert isinstance(result, VariationProceed)
    assert result.request_files == files_of(case)
    uploads = result.uploads
    assert [upload.name for upload in uploads] == [
        "fake-123456_020_03.pdf",
        "fake PLANS (2).pdf",
        "image001.png",
        "fake-notes.docx",
    ]
    assert [upload.data for upload in uploads] == [
        PDF_BYTES,
        b"fake fake PLANS (2).pdf",
        b"fake image001.png",
        b"fake fake-notes.docx",
    ]
    assert [upload.mime_type for upload in uploads[:3]] == [
        "application/pdf",
        "application/pdf",
        "image/png",
    ]
    # The PDF keeps Summit's - / _ rule; Note B's files also every other
    # character but a letter, digit, "_" or "." as "_" (live, 18 Dec 2026).
    assert [upload.filed_as for upload in uploads] == [
        ("fake-123456_020_03.pdf", "fake_123456_020_03.pdf"),
        ("fake PLANS (2).pdf", "fake_PLANS__2_.pdf"),
        ("image001.png",),
        ("fake-notes.docx", "fake_notes.docx"),
    ]


@pytest.mark.parametrize(
    "case_id",
    [
        "case-a",
        "case-a-write-order-not-table-order-other-owner",
        # The live row, never the Cancelled one of the same name.
        "case-b-cancelled-residential-analysis-beside-the-live-one",
        "case-a-cancelled-site-classification-beside-the-live-one",
        "case-c-cancelled-site-classification-beside-the-live-one",
    ],
)
def test_each_target_task_is_carried_exactly_as_peeked(case_id: str) -> None:
    """V1's recheck (10.10) compares the re-read task with the peek's:
    number, name, status, Variation button, Owner, Task Creator and its
    Variation sub-rows, as the lookup gave them."""
    case = next(c for c in CASES if c["id"] == case_id)
    result, lookup = run(case)
    assert isinstance(result, VariationProceed)
    peeked = {task.task_no: task for task in lookup.found.variation_tasks}
    for target in result.targets:
        assert target.task == peeked[target.task.task_no]


def test_a_previous_variation_is_carried_for_v2() -> None:
    """V2's new sub-row is one whose number wasn't there at the peek."""
    result, _ = run(
        next(c for c in CASES if c["id"] == "no-duplicate-check-against-mysys")
    )
    assert isinstance(result, VariationProceed)
    (target,) = result.targets
    assert [v.task_no for v in target.task.variations] == ["tsk_400010"]


def test_agent3_skips_only_for_a_reason_its_table_names() -> None:
    """No DUPLICATE_TASK (no duplicate check against MySys), no B1 address
    reason, no Summit creator or compaction reason at the decision."""
    reasons = {
        result.reason for result, _ in map(run, CASES) if isinstance(result, Skip)
    }
    assert reasons <= AGENT3_TABLE
    assert reasons == AGENT3_TABLE  # and every row has a case


def test_no_false_proceed() -> None:
    """PROCEEDs a case doesn't expect, or with values it doesn't expect."""
    count = 0
    for case in CASES:
        result, _ = run(case)
        if isinstance(result, VariationProceed) and (
            "expect_skip" in case
            or result.case is not Case(case["expect_case"])
            or result.pln != case["expect_pln"]
            or result.po_number != case["expect_po"]
            or _targets(result) != case["expect_targets"]
        ):
            count += 1
    print(f"false PROCEED: {count}")
    assert count == 0


# --- every value checked again, so a malformed decision can't reach a write ---


def _proceed_fields(case_id: str) -> dict[str, Any]:
    result, _ = run(next(c for c in CASES if c["id"] == case_id))
    assert isinstance(result, VariationProceed)
    return {**result.model_dump(), "targets": result.targets}


def _task(**changes: Any) -> TaskWithVariations:
    base = {
        "task_no": "tsk_400002",
        "name": "Residential Analysis",
        "status": "Complete",
        "task_creator": "Fake Creator Two",
        "owner": "Fake Engineer",
        "variation_button": True,
        "variations": (),
    }
    return TaskWithVariations.model_validate({**base, **changes})


SITE = "Site Classification & Footing Details"


@pytest.mark.parametrize(
    ("case_id", "changes"),
    [
        # The PO's part before "/" is the client ref, six digits.
        ("case-b", {"internal_no": "654321"}),
        ("case-b", {"po_number": "123456/020", "internal_no": "123456"}),
        ("case-b", {"po_number": "1234567/020/03", "internal_no": "1234567"}),
        # Note B is another Note.
        ("case-b", {"request_note_id": NOTE_A_ID}),
        ("case-b", {"request_note_id": ""}),
        ("case-b", {"pdf_file_name": "fake.docx"}),
        ("case-b", {"request_body": ""}),
        # Note B's files: at least one, each named (decisions, 18 Dec 2026).
        ("case-b", {"request_files": ()}),
        # Case b: Residential Analysis alone; case a: Site Classification
        # first, then Residential Analysis.
        ("case-b", {"targets": ()}),
        ("case-b", {"case": Case.A}),
        ("case-a", {"case": Case.B}),
        (
            "case-a",
            {
                "targets": (
                    VariationTarget(task=_task(), stage_owner="Benson Hui"),
                    VariationTarget(
                        task=_task(
                            task_no="tsk_400001", name=SITE, owner="Punit Kerai"
                        ),
                        stage_owner="Punit Kerai",
                    ),
                )
            },
        ),
        # Case c (decisions, 9 Dec 2026): Site Classification alone.
        ("case-c", {"targets": ()}),
        ("case-c", {"case": Case.A}),
        ("case-c", {"case": Case.B}),
        ("case-a", {"case": "c"}),
        ("case-b", {"case": "c"}),
        (
            "case-c",
            {"targets": (VariationTarget(task=_task(), stage_owner="Benson Hui"),)},
        ),
        # Note B's assignee: the client file's user, a name as written.
        ("case-b", {"request_assignee": ""}),
        ("case-b", {"request_assignee": " Benson Hui"}),
        # The same task twice.
        (
            "case-a",
            {
                "targets": (
                    VariationTarget(
                        task=_task(
                            task_no="tsk_400002", name=SITE, owner="Punit Kerai"
                        ),
                        stage_owner="Punit Kerai",
                    ),
                    VariationTarget(task=_task(), stage_owner="Benson Hui"),
                )
            },
        ),
    ],
)
def test_a_near_miss_proceed_is_refused(case_id: str, changes: dict[str, Any]) -> None:
    fields = _proceed_fields(case_id)
    with pytest.raises(ValidationError):
        VariationProceed(**{**fields, **changes})


@pytest.mark.parametrize(
    ("task", "stage_owner", "owner_step"),
    [
        # An owner to check or assign names someone; an alert names nobody
        # (Joey, 14 Dec 2026).
        (_task(), "", "assign"),
        (_task(), "  ", "assign"),
        (_task(), "Punit Kerai", "alert"),
        (_task(), " ", "alert"),
        (_task(), "Punit Kerai", "set"),
        (_task(), "Punit Kerai", ""),
    ],
    ids=[
        "assign-nobody",
        "assign-blank",
        "alert-naming-someone",
        "alert-blank",
        "unknown-step",
        "empty-step",
    ],
)
def test_a_near_miss_owner_step_is_refused(
    task: TaskWithVariations, stage_owner: str, owner_step: str
) -> None:
    with pytest.raises(ValidationError):
        VariationTarget(task=task, stage_owner=stage_owner, owner_step=owner_step)


def test_a_target_s_owner_step_is_check_unless_given() -> None:
    assert VariationTarget(task=_task(), stage_owner="Punit Kerai").owner_step == (
        "check"
    )
    assigned = VariationTarget(
        task=_task(), stage_owner="Lalji Valani", owner_step="assign"
    )
    assert (assigned.stage_owner, assigned.owner_step) == ("Lalji Valani", "assign")
    alerted = VariationTarget(task=_task(), stage_owner="", owner_step="alert")
    assert (alerted.stage_owner, alerted.owner_step) == ("", "alert")


@pytest.mark.parametrize(
    ("task", "stage_owner"),
    [
        (_task(variation_button=False), "Benson Hui"),
        (_task(status="Cancelled"), "Benson Hui"),
        (_task(status=""), "Benson Hui"),
        (_task(name="Site Start"), "Benson Hui"),
        (_task(), ""),
        (_task(), "  "),
        (_task(task_no="tsk_400001", name=SITE, owner=""), ""),
    ],
)
def test_a_near_miss_target_is_refused(
    task: TaskWithVariations, stage_owner: str
) -> None:
    with pytest.raises(ValidationError):
        VariationTarget(task=task, stage_owner=stage_owner)


def test_a_proceed_is_never_a_task_booking() -> None:
    """Agent 3 creates no task: its Proceed is not the shared `Proceed`, so
    the W1-W5 booker (`book()` takes only a `Proceed`) refuses it before
    any write if it ever got one."""
    result, _ = run(next(c for c in CASES if c["id"] == "case-b"))
    assert isinstance(result, VariationProceed)
    assert not isinstance(result, Proceed)


# --- Note B at V5 (decisions, 9 Dec 2026) ------------------------------------


@pytest.mark.parametrize(
    ("case_id", "solved"),
    [
        # Cases a and b: Note B to the client file's user, Benson Hui.
        ("case-b", False),
        ("case-a", False),
        ("case-a-owner-the-site-works-pool", False),
        # Case c (Joey, 9 Dec 2026: "admin told me to solve this. no need to
        # leave it because it's site report"): Note B Linked and Solved as
        # Note A, whoever owns the Site Classification task.
        ("case-c", True),
        ("case-c-needs-no-residential-analysis-task", True),
        ("case-c-owner-the-site-works-pool", True),
    ],
)
def test_note_b_goes_to_the_client_file_s_user_or_case_c_s_is_solved(
    case_id: str, solved: bool
) -> None:
    result, _ = run(next(case for case in CASES if case["id"] == case_id))
    assert isinstance(result, VariationProceed)
    assert result.solve_request_note is solved
    assert result.request_assignee == "Benson Hui"
    assert not hasattr(result, "request_assignee_is_pool")
