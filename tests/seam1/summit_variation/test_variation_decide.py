"""Seam 1, Agent 3's decision engine (task 10.7; SPEC.md -> Agent 3: Summit
variations, Decision checks and skip reasons; tasks/plan.md 10.7).

`summit_variation.decision.decide()` takes Note A's window as read (the PO),
Note B's (the AMENDED REPORT request) and its client ref, both readers' text
of Note A's PDF (B1's `PdfTexts`), the project lookup as a callable (its
Agent 3 Tasks read, 10.6, included), Summit's company table and Agent 3's
client file. It applies SPEC's table in order: already linked, attachment,
the PDF rows (10.4's `check_pdf`), PO number, company, then (one lookup)
project, target tasks, Variation button and stage owner. One case per row
and per case (decide_cases.toml); fake values only; zero false PROCEED.
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from po_agent.b1.readers import PdfTexts
from po_agent.core.config import VariationProfile, load_client
from po_agent.core.models import (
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
    SkipReason.NO_PDF,
    SkipReason.MULTIPLE_PDFS,
    SkipReason.PDF_UNREADABLE,
    SkipReason.NOT_RECERTIFICATION,
    SkipReason.READERS_DISAGREE,
    SkipReason.PO_MISMATCH,
    SkipReason.COMPANY_UNKNOWN,
}
# SPEC -> Agent 3, Decision checks: every skip reason its table names.
AGENT3_TABLE = BEFORE_LOOKUP | {
    SkipReason.COMPANY_MISMATCH,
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


def note_b_of(case: dict[str, Any]) -> NoteSnapshot:
    base = _RAW["request"]
    return NoteSnapshot(
        note_id=NOTE_B_ID,
        title=case.get("request_title", base["title"]),
        body=case.get("request_body", base["body"]),
        attachment_names=("fake-request.pdf",),  # ignored, whatever it is
        project_linked=case.get("request_linked", base["linked"]),
        assignee="---",
    )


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
    return MySysLookup(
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
    )
    return result, lookup


def _targets(result: VariationProceed) -> list[dict[str, str]]:
    return [
        {
            "task_no": target.task.task_no,
            "name": target.task.name,
            "stage_owner": target.stage_owner,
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
        # Note B's assignee (decisions, 9 Dec 2026): case c's is its Site
        # Classification task's Owner, a pool only when that Owner is kept;
        # cases a and b never a pool.
        ("case-c", {"request_assignee": "Benson Hui"}),
        ("case-c", {"request_assignee_is_pool": True}),
        ("case-c-owner-the-site-works-pool", {"request_assignee_is_pool": False}),
        ("case-b", {"request_assignee_is_pool": True}),
        ("case-b", {"request_assignee": ""}),
        ("case-a-owner-the-site-works-pool", {"request_assignee_is_pool": True}),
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
    ("task", "stage_owner"),
    [
        (_task(variation_button=False), "Benson Hui"),
        (_task(status="Cancelled"), "Benson Hui"),
        (_task(status=""), "Benson Hui"),
        (_task(name="Site Start"), "Benson Hui"),
        (_task(), ""),
        (_task(), "  "),
        # Site Classification's stage owner is its task's Owner.
        (_task(task_no="tsk_400001", name=SITE, owner="Punit Kerai"), "Lalji Valani"),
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


# --- the Site Classification pool owner (decisions, 8 Dec 2026) -------------------

POOL = "Site Works Allocation Pool"


def _kept(case_id: str) -> list[bool]:
    result, _ = run(next(case for case in CASES if case["id"] == case_id))
    assert isinstance(result, VariationProceed)
    return [target.keep_stage_owner for target in result.targets]


def test_only_a_pool_owned_site_classification_keeps_its_stage_owner() -> None:
    # Joey, 8 Dec 2026: "A 留給 pool": V3 presses nothing for the pool's
    # Variation; an engineer's and Residential Analysis's are still set.
    assert _kept("case-a-owner-the-site-works-pool") == [True, False]
    assert _kept("case-b") == [False]
    # Case c, as case a's Site Classification half (decisions, 9 Dec 2026).
    assert _kept("case-c-owner-the-site-works-pool") == [True]
    assert _kept("case-c") == [False]


def test_a_kept_stage_owner_is_only_site_classification_s_own_owner() -> None:
    site = _task(task_no="tsk_400001", name=SITE, owner=POOL)
    assert VariationTarget(task=site, stage_owner=POOL, keep_stage_owner=True)
    with pytest.raises(ValidationError):  # Residential Analysis is always set
        VariationTarget(task=_task(), stage_owner="Benson Hui", keep_stage_owner=True)


# --- Note B's assignee (V5; decisions, 9 Dec 2026) ---------------------------


@pytest.mark.parametrize(
    ("case_id", "assignee", "is_pool"),
    [
        # Cases a and b: the client file's user, Benson Hui.
        ("case-b", "Benson Hui", False),
        ("case-a", "Benson Hui", False),
        ("case-a-owner-the-site-works-pool", "Benson Hui", False),
        # Case c (Joey, 9 Dec 2026: "depend on previous owner of the Site
        # Classification & Footing Details"): the task's Owner as peeked; a
        # pool Owner, that pool (Joey: "same as that").
        ("case-c", "Punit Kerai", False),
        ("case-c-needs-no-residential-analysis-task", "Lalji Valani", False),
        ("case-c-owner-the-site-works-pool", POOL, True),
    ],
)
def test_note_b_goes_to_the_client_file_s_user_or_case_c_s_site_owner(
    case_id: str, assignee: str, is_pool: bool
) -> None:
    result, _ = run(next(case for case in CASES if case["id"] == case_id))
    assert isinstance(result, VariationProceed)
    assert result.request_assignee == assignee
    assert result.request_assignee_is_pool is is_pool
