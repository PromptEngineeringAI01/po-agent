"""Agent 3's two code readers (task 10.4; SPEC.md -> Agent 3: Summit
variations, PDF patterns; tasks/plan.md 10.4).

`summit_variation.reader_rules.check_pdf()` takes both readers' text of one
Note A PDF (B1's `PdfTexts`) and gives Agent 3's reading - Summit's company
line and PO, and the case the items block holds: case b, the
re-certification item alone; case a, that item and one site-report item,
a priced row whose name holds the words SITE REPORT (Joey's keyword rule,
decisions, 8 Dec 2026) - or a skip, in SPEC's order: a reader reads no text -> PDF_UNREADABLE;
neither reader finds case a or b -> NOT_RECERTIFICATION; the readers differ
on a field, the case included -> READERS_DISAGREE; no single well-formed PO
-> PO_MISMATCH. Fake values only (reader_cases.toml).
"""

import tomllib
from pathlib import Path
from typing import Any

import pytest
from seam1_cases import text_pdf

from po_agent.b1.readers import PdfTexts
from po_agent.core.models import Skip, SkipReason
from po_agent.summit_variation import reader_rules as rules
from po_agent.summit_variation.reader_rules import Case, VariationReading

CASES_FILE = Path(__file__).parent / "reader_cases.toml"
_RAW = tomllib.loads(CASES_FILE.read_text(encoding="utf-8"))
CASES: list[dict[str, Any]] = _RAW["case"]


def _replaced(text: str, pairs: list[list[str]]) -> str:
    for old, new in pairs:
        assert old in text, f"replace target not in the text: {old!r}"
        text = text.replace(old, new)
    return text


def texts_of(case: dict[str, Any]) -> PdfTexts:
    """The case's two texts: [po] with its replacements applied."""
    plumber = _replaced(_RAW["po"]["plumber"], case.get("pdf_replace", []))
    pypdf = _replaced(_RAW["po"]["pypdf"], case.get("pdf_replace", []))
    plumber = _replaced(plumber, case.get("plumber_replace", []))
    pypdf = _replaced(pypdf, case.get("pypdf_replace", []))
    empty = case.get("empty")
    return PdfTexts(
        plumber="" if empty == "plumber" else plumber,
        pypdf="" if empty == "pypdf" else pypdf,
        data=b"",
    )


def expected(case: dict[str, Any]) -> Skip | VariationReading:
    if "expect_skip" in case:
        return Skip(reason=SkipReason(case["expect_skip"]))
    return VariationReading(
        company=case["expect_company"],
        po_number=case["expect_po"],
        case=Case(case["expect_case"]),
    )


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_variation_reader_case(case: dict[str, Any]) -> None:
    assert rules.check_pdf(texts_of(case)) == expected(case)


def test_a_text_pdf_reads_alike_on_both_real_readers() -> None:
    data = text_pdf(
        [
            "Summit Homes Group",
            "Purchase Order No: 123456/020/03",
            "DESCRIPTION Supplier Code Quantity Unit Unit Price Total",
            "ITEM DESCRIPTION",
            "STRUCTURAL DRAWINGS 1.000 EA 99.00 99.00",
            "RE-CERTIFICATION SINGLE STOREY",
            "SITE REPORT 1.000 EA 50.00 50.00",
            "Sub Total: $149.00",
        ]
    )
    texts = rules.read(data)
    assert rules.agreement(texts) == {"company": True, "po number": True, "case": True}
    assert rules.check_pdf(texts) == VariationReading(
        company="Summit Homes Group", po_number="123456/020/03", case=Case.A
    )


def test_an_amended_site_report_reads_as_case_a_on_both_real_readers() -> None:
    """pypdf glues the unit to the name ("50.00EAAMENDED SITE REPORT"): the
    split must give unit EA and the whole name, on the real libraries."""
    data = text_pdf(
        [
            "Summit Homes Group",
            "Purchase Order No: 123456/020/03",
            "DESCRIPTION Supplier Code Quantity Unit Unit Price Total",
            "ITEM DESCRIPTION",
            "STRUCTURAL DRAWINGS 1.000 EA 99.00 99.00",
            "RE-CERTIFICATION SINGLE STOREY",
            "* HOME OR UNIT",
            "* VARIATION ONLY",
            "AMENDED SITE REPORT 1.000 EA 50.00 50.00",
            "Sub Total: $149.00",
        ]
    )
    texts = rules.read(data)
    assert rules.agreement(texts) == {"company": True, "po number": True, "case": True}
    assert rules.check_pdf(texts) == VariationReading(
        company="Summit Homes Group", po_number="123456/020/03", case=Case.A
    )


def test_agreement_names_the_field_the_readers_differ_on() -> None:
    case = next(c for c in CASES if c["id"] == "only-pypdf-reads-the-site-report")
    assert rules.agreement(texts_of(case)) == {
        "company": True,
        "po number": True,
        "case": False,
    }


def test_summits_readers_still_read_a_variation_po_as_not_compaction() -> None:
    """Agent 2 opens every Note A and leaves it NOT_COMPACTION (SPEC ->
    Agent 3, Two Notes per job): Summit's rules are unchanged."""
    from po_agent.summit import reader_rules as summit_rules

    case = next(c for c in CASES if c["id"] == "case-a-recertification-and-site-report")
    assert summit_rules.check_pdf(texts_of(case)) == Skip(
        reason=SkipReason.NOT_COMPACTION
    )
