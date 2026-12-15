"""Agent 3's real-PO seam (task 10.8; SPEC.md -> Agent 3 testing and
go-live, Real-PO seam; Agent 3 real data): Joey's 4 sample POs through both
code readers and `summit_variation.decision.decide()`, laptop only.

`-m real_data` reads <private>/summit_variation/pdfs/ and
<private>/summit_variation/fixtures/cases.toml (the main checkout's
private/, or SEAM1_PRIVATE_DIR): one `[[case]]` per PDF, Summit's schema
widened for two Notes (`variation_real_pos.py` says each field). The report
is field names, counts, an outcome per case id (variation-1, ...) and
`false PROCEED: N`: never a value from a PDF, a Note or MySys. Without
cases.toml the real tests skip, never pass; without the folder,
`-m real_data` is an error.

The unmarked tests run offline (CI too) on a fake private/ folder with fake
values only (SPEC -> Agent 3 real data).
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from seam1_cases import text_pdf
from variation_real_pos import (
    SeamRun,
    evaluate_cases,
    false_proceeds,
    seam_report_lines,
)

from po_agent.summit_variation.models import VariationProceed

HERE = Path(__file__).resolve().parent

# --- the real POs (laptop only) ---


@pytest.mark.real_data
def test_no_false_proceed_on_the_real_variation_pos(
    variation_real_seam: SeamRun,
) -> None:
    assert variation_real_seam.cases
    assert false_proceeds(variation_real_seam.cases) == 0


@pytest.mark.real_data
def test_every_real_variation_pdf_has_a_case(variation_real_seam: SeamRun) -> None:
    """Plan 10.8: the seam runs on all 4 samples, none unexamined."""
    assert variation_real_seam.pdfs_without_case == 0


# --- offline: a fake private/ folder ---

# Case b, and a second PO on the same project: Agent 3 books both (SPEC: one
# PO can carry several Variation requests; no duplicate check).
PO_1, NAME_1 = "123456/020/03", "FAKE_SENDER-123456_020_03.pdf"
PO_2, NAME_2 = "123456/020/04", "FAKE_SENDER-123456_020_04.pdf"
# Case a: the re-certification item and a SITE REPORT item.
PO_3, NAME_3 = "654321/030/04", "FAKE_SENDER-654321_030_04.pdf"
# Not a re-certification: decided before the project lookup.
PO_4, NAME_4 = "222222/020/01", "FAKE_SENDER-222222_020_01.pdf"

RECERTIFICATION = ["STRUCTURAL DRAWINGS 1.000 EA 99.00 99.00", "RE-CERTIFICATION"]
SITE_REPORT = ["SITE REPORT 1.000 EA 50.00 50.00"]
COMPACTION = ["COMPACTION TEST 1.000 EA 99.00 99.00"]


def fake_pdf(po: str, items: list[str]) -> bytes:
    return text_pdf(
        [
            "Summit Homes Group",
            f"Purchase Order No: {po}",
            "DESCRIPTION Supplier Code Quantity Unit Unit Price Total",
            "ITEM DESCRIPTION",
            *items,
            "Sub Total: $99.00",
        ]
    )


PDFS = {
    NAME_1: fake_pdf(PO_1, RECERTIFICATION),
    NAME_2: fake_pdf(PO_2, RECERTIFICATION),
    NAME_3: fake_pdf(PO_3, RECERTIFICATION + SITE_REPORT),
    NAME_4: fake_pdf(PO_4, COMPACTION),
}


def fake_private(root: Path, cases: str, names: tuple[str, ...]) -> Path:
    """<root>/summit_variation with the named fake PDFs and cases.toml."""
    folder = root / "summit_variation"
    (folder / "pdfs").mkdir(parents=True)
    for name in names:
        (folder / "pdfs" / name).write_bytes(PDFS[name])
    (folder / "fixtures").mkdir()
    (folder / "fixtures" / "cases.toml").write_text(cases, encoding="utf-8")
    return folder


def notes(name: str, po: str) -> str:
    """Note A (the PO) and Note B (the AMENDED REPORT request) as read."""
    ref = po.split("/")[0]
    return f"""
[[case]]
pdf = "{name}"
note_title = "Summit Homes Group - Lot 1 Fake Street Fakeville - PO: {po} - ISSUED"
request_title = "AMENDED REPORT - {ref} - Lot 1 Fake Street Fakeville"
request_body = "Fake request line\\nFake Disclaimer"
client_ref = "{ref}"
"""


LOOKUP_B = """
[case.lookup]
more_pages = false
project_internal_no = "123456"
[[case.lookup.search_rows]]
pln = "pln_20001"
client_ref_no = "123456"
company = "Summit Homes Group"
[[case.lookup.tasks]]
task_no = "tsk_300001"
name = "Residential Analysis"
status = "Certification Passed"
task_creator = "Fake Creator One"
owner = "Fake Engineer"
variation_button = true
variations = []
[[case.lookup.tasks]]
task_no = "tsk_300002"
name = "Site Start"
status = "Complete"
task_creator = "Fake Creator Two"
owner = "Fake Staff"
variation_button = false
variations = []
"""

# The Variation owner V3 expects (Joey, 14 Dec 2026): Lalji Valani on a task
# whose Certify Analysis he completed, Punit Kerai on any other (here no
# Stage Table read).
TARGET_B = """[[case.expect_targets]]
task_no = "tsk_300001"
name = "Residential Analysis"
stage_owner = "Punit Kerai"
"""
EXPECT_B = (
    """expect = "PROCEED"
expect_reason = ""
expect_case = "b"
expect_pln = "pln_20001"
"""
    + TARGET_B
)
CLEAN = notes(NAME_1, PO_1) + EXPECT_B + LOOKUP_B

# The same project once the first PO is booked: its Variation sub-row shows.
SECOND = (
    notes(NAME_2, PO_2)
    + EXPECT_B
    + LOOKUP_B.replace(
        "variations = []",
        'variations = [{ task_no = "tsk_300009",'
        ' lodged_by = "Agent 3 (Summit Variations)",'
        ' task_creator = "Fake Creator One" }]',
        1,
    )
)

LOOKUP_A = """
[case.lookup]
more_pages = false
project_internal_no = "654321"
[[case.lookup.search_rows]]
pln = "pln_20002"
client_ref_no = "654321"
company = "Summit Homes Group"
[[case.lookup.tasks]]
task_no = "tsk_300011"
name = "Site Classification & Footing Details"
status = "Certification Passed"
task_creator = "Fake Creator Three"
owner = "Punit Kerai"
variation_button = true
variations = []
[[case.lookup.tasks]]
task_no = "tsk_300012"
name = "Residential Analysis"
status = "Certification Passed"
task_creator = "Fake Creator Four"
owner = "Fake Engineer"
variation_button = true
variations = []
"""

# SPEC: case a books Site Classification & Footing Details first, then
# Residential Analysis; neither task's Stage Table read, so Punit Kerai is
# expected on both Variations.
TARGET_SITE = """[[case.expect_targets]]
task_no = "tsk_300011"
name = "Site Classification & Footing Details"
stage_owner = "Punit Kerai"
"""
TARGET_RESIDENTIAL = """[[case.expect_targets]]
task_no = "tsk_300012"
name = "Residential Analysis"
stage_owner = "Punit Kerai"
"""
EXPECT_A = (
    """expect = "PROCEED"
expect_reason = ""
expect_case = "a"
expect_pln = "pln_20002"
"""
    + TARGET_SITE
    + TARGET_RESIDENTIAL
)
CASE_A = notes(NAME_3, PO_3) + EXPECT_A + LOOKUP_A

NOT_RECERTIFICATION = notes(NAME_4, PO_4) + (
    """expect = "SKIP"
expect_reason = "NOT_RECERTIFICATION"
"""
)


def test_the_cases_are_decided_and_the_report_holds_no_value(tmp_path) -> None:
    folder = fake_private(
        tmp_path,
        CLEAN + SECOND + CASE_A + NOT_RECERTIFICATION,
        (NAME_1, NAME_2, NAME_3, NAME_4),
    )
    run = evaluate_cases(folder)
    assert isinstance(run.cases[2].result, VariationProceed)
    assert seam_report_lines(run) == [
        "summit_variation cases: 4, PDFs without a case: 0",
        "field company: agree 4, disagree 0",
        "field po number: agree 4, disagree 0",
        "field case: agree 4, disagree 0",
        "case variation-1: PROCEED case b (expected PROCEED case b)",
        "case variation-2: PROCEED case b (expected PROCEED case b)",
        "case variation-3: PROCEED case a (expected PROCEED case a)",
        "case variation-4: SKIP NOT_RECERTIFICATION"
        " (expected SKIP NOT_RECERTIFICATION)",
        "as expected: 4 of 4",
        "coverage: 3 of 3 clean POs PROCEED",
        "false PROCEED: 0",
    ]
    report = "\n".join(seam_report_lines(run))
    for value in (
        "123456",
        "654321",
        "222222",
        "pln_",
        "tsk_",
        "Fake",
        "FAKE",
        "Summit Homes",
        "Benson",
        "Punit",
        "AMENDED",
    ):
        assert value not in report


@pytest.mark.parametrize(
    ("case", "old", "new"),
    [
        (CLEAN, EXPECT_B, 'expect = "SKIP"\nexpect_reason = "TASK_NOT_FOUND"\n'),
        (CLEAN, 'expect_pln = "pln_20001"', 'expect_pln = "pln_20009"'),
        (CLEAN, 'expect_case = "b"', 'expect_case = "a"'),
        (CLEAN, 'task_no = "tsk_300001"', 'task_no = "tsk_300002"'),
        (CLEAN, 'stage_owner = "Punit Kerai"', 'stage_owner = "Lalji Valani"'),
        (
            CASE_A,
            'stage_owner = "Punit Kerai"',
            'stage_owner = "Lalji Valani"',
        ),
        (CASE_A, TARGET_SITE, ""),
    ],
    ids=[
        "expected-skip",
        "other-pln",
        "other-case",
        "other-task",
        "other-stage-owner",
        "case-a-other-site-owner",
        "case-a-one-target-only",
    ],
)
def test_a_proceed_the_case_doesnt_expect_is_a_false_proceed(
    tmp_path, case: str, old: str, new: str
) -> None:
    # The first occurrence: the expectation, written before the lookup.
    assert old in case.split("[case.lookup]", 1)[0]
    names = (NAME_1,) if case == CLEAN else (NAME_3,)
    run = evaluate_cases(fake_private(tmp_path, case.replace(old, new, 1), names))
    assert false_proceeds(run.cases) == 1
    lines = seam_report_lines(run)
    assert "false PROCEED: 1" in lines
    assert "as expected: 0 of 1" in lines


def test_case_a_targets_in_the_other_order_are_a_false_proceed(tmp_path) -> None:
    """SPEC: Site Classification & Footing Details first, then Residential
    Analysis (Joey's order); the other order expected is not what decide()
    must give."""
    both = TARGET_SITE + TARGET_RESIDENTIAL
    assert both in CASE_A
    swapped = CASE_A.replace(both, TARGET_RESIDENTIAL + TARGET_SITE)
    run = evaluate_cases(fake_private(tmp_path, swapped, (NAME_3,)))
    assert false_proceeds(run.cases) == 1


def test_a_proceed_with_another_po_than_the_file_names_is_a_false_proceed(
    tmp_path,
) -> None:
    # The PDF, Note A's title and Note B agree on PO_1; Joey's saved file is
    # named for another PO of the project, so the PO written would not be
    # the file's.
    other = "FAKE_SENDER-123456_020_09.pdf"
    folder = fake_private(tmp_path, CLEAN.replace(NAME_1, other), ())
    (folder / "pdfs" / other).write_bytes(PDFS[NAME_1])
    run = evaluate_cases(folder)
    assert false_proceeds(run.cases) == 1


# The Residential Analysis task's Stage Table as read: its Certify Analysis
# completed by Lalji Valani (Joey, 14 Dec 2026).
CERTIFIED_B = """[[case.lookup.certified_by]]
task_no = "tsk_300001"
completed_by = "Lalji Valani"
"""


def test_a_case_s_stage_table_read_decides_the_expected_owner(tmp_path) -> None:
    # Owner "Fake Engineer", certified by Lalji Valani: Lalji Valani.
    certified = (
        notes(NAME_1, PO_1)
        + EXPECT_B.replace(
            'stage_owner = "Punit Kerai"', 'stage_owner = "Lalji Valani"'
        )
        + LOOKUP_B
        + CERTIFIED_B
    )
    run = evaluate_cases(fake_private(tmp_path, certified, (NAME_1,)))
    assert false_proceeds(run.cases) == 0
    assert "as expected: 1 of 1" in seam_report_lines(run)


def test_a_skip_the_case_doesnt_expect_is_reported_not_judged(tmp_path) -> None:
    no_button = CLEAN.replace("variation_button = true", "variation_button = false")
    run = evaluate_cases(fake_private(tmp_path, no_button, (NAME_1,)))
    lines = seam_report_lines(run)
    assert "case variation-1: SKIP NO_VARIATION_BUTTON (expected PROCEED case b)" in (
        lines
    )
    assert "as expected: 0 of 1" in lines
    assert "coverage: 0 of 1 clean POs PROCEED" in lines
    assert "false PROCEED: 0" in lines


def test_note_b_for_another_client_ref_is_decided_as_read(tmp_path) -> None:
    """The Note B side is the case's own: a request for another client ref
    never pairs with this PO (SPEC: PO_MISMATCH)."""
    other_ref = CLEAN.replace(
        "AMENDED REPORT - 123456 -", "AMENDED REPORT - 999999 -"
    ).replace('client_ref = "123456"', 'client_ref = "999999"')
    run = evaluate_cases(fake_private(tmp_path, other_ref, (NAME_1,)))
    assert "case variation-1: SKIP PO_MISMATCH (expected PROCEED case b)" in (
        seam_report_lines(run)
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('expect_reason = ""', 'expect_reason = "Lot 1 Fake Street"'),
        ('expect = "PROCEED"', 'expect = "Lot 1 Fake Street"'),
        ('expect_case = "b"', 'expect_case = "Lot 1 Fake Street"'),
        ('expect_case = "b"\n', ""),
        ('expect_pln = "pln_20001"\n', ""),
        (TARGET_B, ""),
    ],
    ids=["reason", "expect", "case", "no-case", "no-pln", "no-targets"],
)
def test_an_expectation_that_isnt_valid_fails_without_printing_it(
    tmp_path, old: str, new: str
) -> None:
    assert old in CLEAN.split("[case.lookup]", 1)[0]
    folder = fake_private(tmp_path, CLEAN.replace(old, new, 1), (NAME_1,))
    with pytest.raises(ValueError) as error:
        evaluate_cases(folder)
    assert str(error.value) == "case variation-1: expected result not valid"


def test_a_case_whose_decision_needs_a_lookup_without_one_is_an_error(
    tmp_path,
) -> None:
    no_lookup = CLEAN.split("[case.lookup]", 1)[0]
    folder = fake_private(tmp_path, no_lookup, (NAME_1,))
    with pytest.raises(ValueError) as error:
        evaluate_cases(folder)
    assert str(error.value) == "case variation-1: decide() needs its [case.lookup]"


def test_a_pdf_without_a_case_is_counted(tmp_path) -> None:
    run = evaluate_cases(fake_private(tmp_path, CLEAN, (NAME_1, NAME_4)))
    assert run.pdfs_without_case == 1
    assert "summit_variation cases: 1, PDFs without a case: 1" in (
        seam_report_lines(run)
    )


def test_a_case_whose_pdf_is_missing_is_an_error(tmp_path) -> None:
    folder = fake_private(tmp_path, CLEAN, ())
    with pytest.raises(FileNotFoundError):
        evaluate_cases(folder)


# --- offline: no cases.toml yet, no folder ---


def _pytest(env_dir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "SEAM1_PRIVATE_DIR": str(env_dir)}
    return subprocess.run(
        [sys.executable, "-m", "pytest", str(HERE / "test_real_pos.py")]
        + ["-m", "real_data", "-p", "no:cacheprovider"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_without_cases_it_skips_and_without_the_folder_it_is_an_error(
    tmp_path,
) -> None:
    pdfs = tmp_path / "with-pdfs" / "summit_variation" / "pdfs"
    pdfs.mkdir(parents=True)
    (pdfs / NAME_1).write_bytes(PDFS[NAME_1])
    no_cases = _pytest(tmp_path / "with-pdfs")
    assert "2 skipped" in no_cases.stdout
    assert "passed" not in no_cases.stdout
    no_folder = _pytest(tmp_path / "absent")
    assert no_folder.returncode != 0
    assert "FileNotFoundError" in no_folder.stdout
