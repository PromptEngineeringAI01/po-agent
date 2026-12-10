"""Summit's address check (decisions, 10 Dec 2026, Summit address instead of
company names; SPEC.md -> Client 2: Summit Home, Decision checks).

The PDF's site address, the "Delivery:" block, against the project's
Address in MySys: the street name and the suburb must match; the street
number is never compared; the lot must match (safe side, Joey to confirm).
Layouts follow the 11 real Summit PDFs as masked shapes: pypdf reads the
block alone, pdfplumber glues the left column (the supplier's postcode
before "Delivery:", our ABN before the suburb). Fake values only.
"""

import pytest

from po_agent.b1.readers import PdfTexts
from po_agent.core.models import Skip, SkipReason
from po_agent.summit.address import project_matches, read_site, site_address

PYPDF = """
  Delivery:Lot No 12 St No 34
FAKE STREET
SAMPLEVILLE WA 6999
  Reference: 123456 FAKE
"""
PLUMBER = """
FAKEVILLE DC WA 6000 Delivery:Lot No 12 St No 34
FAKE STREET
ABN: 00-000-000-000 SAMPLEVILLE WA 6999
Ph: (00) 0000 0000 Mobile: 0000 000 000 Reference: 123456 FAKE
"""
PROJECT = "Lot 12 Fake Street Sampleville 6999 WA"


def verify_address(text: str, project: str) -> SkipReason | None:
    """One reader's text through both steps, as decide() runs them."""
    site = site_address(text)
    if site is None:
        return SkipReason.ADDRESS_UNVERIFIABLE
    return project_matches(site, project)


@pytest.mark.parametrize("text", [PYPDF, PLUMBER], ids=["pypdf", "plumber"])
def test_the_same_street_suburb_and_lot_pass(text):
    assert verify_address(text, PROJECT) is None


@pytest.mark.parametrize(
    "project",
    [
        "Lot 12 Fake St Sampleville 6999 WA",  # a street type abbreviated
        "LOT 12 FAKE STREET SAMPLEVILLE WA 6999",  # case, state before postcode
        "Lot 12 (#99) Fake Street Sampleville 6999 WA",  # another street number
        "Lot 12 Fake Street Sampleville",  # no postcode or state
    ],
)
def test_the_street_number_case_and_tail_are_not_compared(project):
    assert verify_address(PYPDF, project) is None
    assert verify_address(PLUMBER, project) is None


def test_a_pdf_without_a_street_number_passes():
    text = PYPDF.replace("Lot No 12 St No 34", "Lot No 12")
    assert verify_address(text, PROJECT) is None


def test_a_two_word_suburb_and_street_pass():
    text = PYPDF.replace("FAKE STREET", "FAKE MOCK ROAD").replace(
        "SAMPLEVILLE WA", "SAMPLE FAKEDALE WA"
    )
    assert verify_address(text, "Lot 12 Fake Mock Rd Sample Fakedale 6999 WA") is None


@pytest.mark.parametrize(
    "project",
    [
        "Lot 12 Other Street Sampleville 6999 WA",  # street name
        "Lot 12 Fake Road Sampleville 6999 WA",  # street type
        "Lot 12 Fake Street Otherville 6999 WA",  # suburb
        "Lot 13 Fake Street Sampleville 6999 WA",  # lot (safe side)
        "Lot 12 Fake Street North Sampleville 6999 WA",  # a word more
    ],
)
def test_a_different_street_suburb_or_lot_is_a_mismatch(project):
    assert verify_address(PYPDF, project) == SkipReason.ADDRESS_MISMATCH
    assert verify_address(PLUMBER, project) == SkipReason.ADDRESS_MISMATCH


@pytest.mark.parametrize(
    "text",
    [
        PYPDF.replace("Delivery:", "Deliver to:"),  # no label
        PYPDF + "Delivery: Lot No 12\n",  # a second label
        PYPDF.replace("Lot No 12 St No 34", "12 Fake Street"),  # no lot
        PYPDF.replace("Lot No 12 St No 34", "Lot No"),  # a lot without a number
        PYPDF.replace("Lot No 12 St No 34", "Lot No 12 St No 34 FAKE"),  # more
        PYPDF.replace("FAKE STREET", ""),  # no street line
        PYPDF.replace("SAMPLEVILLE WA 6999", "SAMPLEVILLE"),  # no state/postcode
        PYPDF.replace("SAMPLEVILLE WA 6999", "WA 6999"),  # no suburb
        PYPDF.replace("FAKE STREET", "FAKÉ STREET"),  # a non-ASCII letter
    ],
)
def test_a_block_that_does_not_parse_is_unverifiable(text):
    assert verify_address(text, PROJECT) == SkipReason.ADDRESS_UNVERIFIABLE


@pytest.mark.parametrize(
    "project",
    ["", "---", "12 Fake Street Sampleville", "Lot 12 Sampleville", "Lot 12 Fäke St X"],
)
def test_a_project_address_that_does_not_parse_is_unverifiable(project):
    assert verify_address(PYPDF, project) == SkipReason.ADDRESS_UNVERIFIABLE


def texts(plumber: str = PLUMBER, pypdf: str = PYPDF) -> PdfTexts:
    return PdfTexts(plumber=plumber, pypdf=pypdf, data=b"%PDF-stand-in")


def test_both_readers_give_one_site_address():
    site = read_site(texts())
    assert not isinstance(site, Skip)
    assert site == site_address(PYPDF) == site_address(PLUMBER)
    assert project_matches(site, PROJECT) is None


def test_neither_reader_finding_the_block_is_unverifiable():
    none = PYPDF.replace("Delivery:", "Deliver to:")
    assert read_site(texts(plumber=none, pypdf=none)) == Skip(
        reason=SkipReason.ADDRESS_UNVERIFIABLE
    )


@pytest.mark.parametrize(
    "pypdf",
    [
        PYPDF.replace("FAKE STREET", "OTHER STREET"),  # another street
        PYPDF.replace("Lot No 12", "Lot No 13"),  # another lot
        PYPDF.replace("Delivery:", "Deliver to:"),  # one reader finds none
    ],
)
def test_readers_with_different_sites_disagree(pypdf):
    assert read_site(texts(pypdf=pypdf)) == Skip(reason=SkipReason.READERS_DISAGREE)


def test_another_street_number_on_one_reader_still_agrees():
    pypdf = PYPDF.replace("St No 34", "St No 35")
    assert not isinstance(read_site(texts(pypdf=pypdf)), Skip)
