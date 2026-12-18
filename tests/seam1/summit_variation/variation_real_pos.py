"""Agent 3's real-PO seam (task 10.8): finding the sample PDFs, the cases,
the outcomes and the report. A module of its own, so the offline tests can
run it on a fake folder.

Reads <private>/summit_variation/pdfs/*.pdf and
<private>/summit_variation/fixtures/cases.toml: one `[[case]]` per PDF,
Summit's schema (tests/seam1/summit/summit_real_pos.py) widened for two
Notes.

- `pdf`: the PDF's file name in pdfs/ (its original name, which holds the
  PO).
- `note_title`: Note A's (the PO's) window title as shown.
- `request_title`, `request_body`: Note B's (the AMENDED REPORT request's)
  window title and body as shown.
- `client_ref`: Note B's client ref as the Note Pool list read gives it
  (the one run of 6 digits in its title).
- `expect`: "PROCEED" or "SKIP"; `expect_reason`: "" for PROCEED, else the
  skip reason (a `SkipReason` value).
- PROCEED only: `expect_case` ("a", "b" or "c"), `expect_pln` and
  `[[case.expect_targets]]`, the target tasks in write order, each
  `task_no`, `name` and `stage_owner`. The PO written is checked against
  the file name's.
- `[case.lookup]`, what MySys shows before this PO is booked: `more_pages`,
  `project_internal_no` (the project's Client Internal No.), every Projects
  search row (`[[case.lookup.search_rows]]`: `pln`, `client_ref_no`,
  `company`) and every row of the Tasks table as Agent 3 reads it
  (`[[case.lookup.tasks]]`: `task_no`, `name`, `status`, `task_creator`,
  `owner`, `variation_button`, `variations`, each sub-row `task_no`,
  `lodged_by`, `task_creator`) and, optionally, each target task's Stage
  Table as read (`[[case.lookup.certified_by]]`: `task_no`,
  `completed_by`, its "Certify Analysis" row's Completed By, "" when none
  or blank; Joey, 14 Dec 2026); left out: not read. Only a case decided
  before the lookup (a Note or PDF skip) may leave the lookup out.

Unlike Summit's seam, two cases may expect PROCEED on one project: one PO
can carry several Variation requests, so Agent 3 has no duplicate check
(SPEC.md -> Agent 3, Decision checks).

Everything read here is real data: only field names, counts, case ids
(variation-1, variation-2, ... in file order), the case letter and enum
values leave this module.
"""

import os
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from real_pos import PRIVATE_DIR_ENV, _main_checkout_private

from po_agent.core.config import VariationProfile, load_client
from po_agent.core.models import (
    Attachment,
    MySysLookup,
    NoteSnapshot,
    ProjectTask,
    Skip,
    SkipReason,
    TaskWithVariations,
)
from po_agent.summit_variation import reader_rules as rules
from po_agent.summit_variation.decision import decide
from po_agent.summit_variation.models import VariationProceed

# Note B's files: the cases keep none (the samples' plans stay in MySys),
# and the decision uploads whatever they are with no check on them (Joey,
# 18 Dec 2026), so one fake file stands for them.
REQUEST_FILES = (Attachment(name="fake-PLANS.pdf", data=b"%PDF-fake plans"),)

CASES = Path("fixtures") / "cases.toml"
FIELDS = ("company", "po number", "case")
SEAM_REPORT = pytest.StashKey[list[str]]()
CASE_LETTERS = ("a", "b", "c")
# "<sender prefix>-123456_020_03.pdf" -> 123456/020/03 (the samples' names).
_FILE_PO = re.compile(r"-([0-9]+)_([0-9]+)_([0-9]+)\.pdf", re.IGNORECASE)


def file_name_po(name: str) -> str:
    match = _FILE_PO.search(name)
    return "/".join(match.groups()) if match else ""


def find_variation_dir() -> Path | None:
    """<private>/summit_variation with at least one PDF in pdfs/, else None."""
    env = os.environ.get(PRIVATE_DIR_ENV)
    private = Path(env) if env else _main_checkout_private()
    folder = None if private is None else private / "summit_variation"
    if folder is not None and any((folder / "pdfs").glob("*.pdf")):
        return folder
    return None


Target = tuple[str, str, str]  # task_no, name, stage_owner


@dataclass
class CaseResult:
    """One case's outcome. The expected pln and targets and the Proceed are
    real values: the report never prints them."""

    case_id: str
    expect: str
    expect_reason: str
    expect_case: str
    expect_pln: str
    expect_targets: tuple[Target, ...]
    expect_po: str  # the file name's PO
    agree: dict[str, bool]
    result: Skip | VariationProceed

    @property
    def false_proceed(self) -> bool:
        result = self.result
        if not isinstance(result, VariationProceed):
            return False
        targets = tuple(
            (target.task.task_no, target.task.name, target.stage_owner)
            for target in result.targets
        )
        return (
            self.expect != "PROCEED"
            or result.case.value != self.expect_case
            or result.pln != self.expect_pln
            or result.po_number != self.expect_po
            or targets != self.expect_targets
        )

    @property
    def as_expected(self) -> bool:
        if isinstance(self.result, Skip):
            return self.expect == "SKIP" and self.result.reason == self.expect_reason
        return self.expect == "PROCEED" and not self.false_proceed


@dataclass
class SeamRun:
    cases: list[CaseResult]
    pdfs_without_case: int


def _expectation(raw: dict[str, Any], case_id: str) -> tuple[str, str, str]:
    """expect, expect_reason and expect_case, which the report prints:
    PROCEED with no reason, a case letter, a pln and at least one target,
    or SKIP with a SkipReason. Anything else fails with a fixed message
    that prints no value."""
    expect, reason = raw.get("expect"), raw.get("expect_reason", "")
    letter = raw.get("expect_case", "")
    proceed = (
        expect == "PROCEED"
        and reason == ""
        and letter in CASE_LETTERS
        and bool(raw.get("expect_pln"))
        and bool(raw.get("expect_targets"))
    )
    if proceed or (expect == "SKIP" and reason in set(SkipReason)):
        return str(expect), reason, letter
    raise ValueError(f"case {case_id}: expected result not valid")


def _lookup(raw: dict[str, Any], case_id: str) -> Callable[[], MySysLookup]:
    """The case's MySys lookup as decide() calls it; a case without one
    fails only if decide() gets that far."""

    def found() -> MySysLookup:
        lookup = raw.get("lookup")
        if lookup is None:
            raise ValueError(f"case {case_id}: decide() needs its [case.lookup]")
        tasks = tuple(
            TaskWithVariations.model_validate(
                {**task, "variations": tuple(task.get("variations", ()))}
            )
            for task in lookup.get("tasks", ())
        )
        # The Stage Table read, only when the case gives one.
        certified = (
            {"certified_by": tuple(lookup["certified_by"])}
            if "certified_by" in lookup
            else {}
        )
        return MySysLookup.model_validate(
            {
                **certified,
                "more_pages": lookup["more_pages"],
                "project_internal_no": lookup["project_internal_no"],
                "search_rows": tuple(lookup.get("search_rows", ())),
                "project_tasks": tuple(
                    ProjectTask(
                        task_no=task.task_no,
                        name=task.name,
                        status=task.status,
                        task_creator=task.task_creator,
                    )
                    for task in tasks
                ),
                "variation_tasks": tasks,
            }
        )

    return found


def evaluate_cases(folder: Path) -> SeamRun:
    """Every case through both readers and decide() with Summit's committed
    company table and Agent 3's client file. A missing PDF raises
    FileNotFoundError; an expected result that isn't valid, or a lookup
    decide() needs and the case lacks, ValueError."""
    raw_cases = tomllib.loads((folder / CASES).read_text(encoding="utf-8"))["case"]
    companies = load_client("summit", "live").company
    profile = load_client("summit_variation", "live")
    assert isinstance(profile, VariationProfile)
    cases = []
    for number, raw in enumerate(raw_cases, start=1):
        case_id = f"variation-{number}"
        expect, expect_reason, expect_case = _expectation(raw, case_id)
        texts = rules.read((folder / "pdfs" / raw["pdf"]).read_bytes())
        note = NoteSnapshot(
            note_id=f"{case_id}-a",
            title=raw["note_title"],
            body="",  # Note A's body is never used (SPEC)
            attachment_names=(raw["pdf"],),
            project_linked=False,
            assignee="---",
        )
        request = NoteSnapshot(
            note_id=f"{case_id}-b",
            title=raw["request_title"],
            body=raw["request_body"],
            attachment_names=tuple(f.name for f in REQUEST_FILES),
            project_linked=False,
            assignee="---",
        )
        result = decide(
            note,
            request,
            raw["client_ref"],
            texts,
            _lookup(raw, case_id),
            companies=companies,
            profile=profile,
            request_files=REQUEST_FILES,
        )
        cases.append(
            CaseResult(
                case_id=case_id,
                expect=expect,
                expect_reason=expect_reason,
                expect_case=expect_case,
                expect_pln=raw.get("expect_pln", ""),
                expect_targets=tuple(
                    (t["task_no"], t["name"], t["stage_owner"])
                    for t in raw.get("expect_targets", ())
                ),
                expect_po=file_name_po(raw["pdf"]),
                agree=rules.agreement(texts),
                result=result,
            )
        )
    named = {raw["pdf"] for raw in raw_cases}
    without = [pdf for pdf in (folder / "pdfs").glob("*.pdf") if pdf.name not in named]
    return SeamRun(cases=cases, pdfs_without_case=len(without))


def false_proceeds(cases: list[CaseResult]) -> int:
    return sum(case.false_proceed for case in cases)


def _outcome(case: CaseResult) -> str:
    if isinstance(case.result, Skip):
        outcome = f"SKIP {case.result.reason}"
    else:
        outcome = f"PROCEED case {case.result.case.value}"
    if case.expect == "SKIP":
        expected = f"SKIP {case.expect_reason}"
    else:
        expected = f"PROCEED case {case.expect_case}"
    flag = " - false PROCEED" if case.false_proceed else ""
    return f"{outcome} (expected {expected}){flag}"


def seam_report_lines(run: SeamRun) -> list[str]:
    """The stdout contract: field names, counts, an outcome per case id,
    coverage and false PROCEED. Never a value."""
    cases = run.cases
    lines = [
        f"summit_variation cases: {len(cases)},"
        f" PDFs without a case: {run.pdfs_without_case}"
    ]
    for name in FIELDS:
        agree = sum(case.agree[name] for case in cases)
        lines.append(f"field {name}: agree {agree}, disagree {len(cases) - agree}")
    lines += [f"case {case.case_id}: {_outcome(case)}" for case in cases]
    clean = [case for case in cases if case.expect == "PROCEED"]
    proceeded = sum(isinstance(case.result, VariationProceed) for case in clean)
    lines += [
        f"as expected: {sum(case.as_expected for case in cases)} of {len(cases)}",
        f"coverage: {proceeded} of {len(clean)} clean POs PROCEED",
        f"false PROCEED: {false_proceeds(cases)}",
    ]
    return lines
