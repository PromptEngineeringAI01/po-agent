"""Summit's address check (decisions, 10 Dec 2026, Summit address instead of
company names, and the lenient address check; SPEC.md -> Client 2: Summit
Home, Decision checks).

The PDF's site address, the "Delivery:" block, against the project's
Address in MySys. A second check only (Joey, 10 Dec 2026: "address just a
second check, don't be strict, as long as the client number is same, it is
fine"): it skips only when the street name or the suburb differs. The lot,
the street number and the street type are never compared, and an address
that can't be read on either side doesn't stop the booking. Layouts follow
the 11 real Summit PDFs as masked shapes: pypdf reads the block alone,
pdfplumber glues the left column (the supplier's postcode before
"Delivery:", our ABN before the suburb). Fake values only.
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
    return project_matches(site_address(text), project)


@pytest.mark.parametrize("text", [PYPDF, PLUMBER], ids=["pypdf", "plumber"])
def test_the_same_street_and_suburb_pass(text):
    assert verify_address(text, PROJECT) is None


@pytest.mark.parametrize(
    "project",
    [
        "Lot 12 Fake St Sampleville 6999 WA",  # a street type abbreviated
        "LOT 12 FAKE STREET SAMPLEVILLE WA 6999",  # case, state before postcode
        "Lot 12 (#99) Fake Street Sampleville 6999 WA",  # another street number
        "Lot 12 Fake Street Sampleville",  # no postcode or state
        "Lot 13 Fake Street Sampleville 6999 WA",  # another lot
        "99 Fake Street Sampleville 6999 WA",  # no lot, a street number
        "Fake Street Sampleville 6999 WA",  # no lot, no number
        "Lot 12 Fake Sampleville 6999 WA",  # no street type
        "Lot 12 Fake Road Sampleville 6999 WA",  # another street type
        "Lot 12 Fake Street WA Sampleville 6999 WA",  # a state after the street
    ],
)
def test_the_lot_number_type_case_and_tail_are_not_compared(project):
    assert verify_address(PYPDF, project) is None
    assert verify_address(PLUMBER, project) is None


@pytest.mark.parametrize(
    ("street", "project"),
    [
        ("FAKE", "Lot 12 Fake Street Sampleville 6999 WA"),  # the PDF has no type
        ("FAKE MOCK RD", "Lot 12 Fake Mock Sampleville 6999 WA"),
        ("FAKE WAY", "Lot 12 Fake Sampleville 6999 WA"),
        ("FAKE CCT", "Lot 12 Fake Circuit Sampleville 6999 WA"),
        ("FAKE VIEW", "Lot 12 Fake View Sampleville 6999 WA"),  # unlisted, both
        ("34 FAKE STREET", PROJECT),  # a street number on the street line
    ],
)
def test_a_listed_street_type_may_be_left_out_on_either_side(street, project):
    assert verify_address(PYPDF.replace("FAKE STREET", street), project) is None
    assert verify_address(PLUMBER.replace("FAKE STREET", street), project) is None


def test_a_two_word_suburb_and_street_pass():
    text = PYPDF.replace("FAKE STREET", "FAKE MOCK ROAD").replace(
        "SAMPLEVILLE WA", "SAMPLE FAKEDALE WA"
    )
    assert verify_address(text, "Lot 12 Fake Mock Rd Sample Fakedale 6999 WA") is None


@pytest.mark.parametrize(
    "project",
    [
        "Lot 12 Other Street Sampleville 6999 WA",  # street name
        "Lot 12 Fake Street Otherville 6999 WA",  # suburb
        "Lot 12 Fake Street North Sampleville 6999 WA",  # a word more
        "Lot 12 Fake Street Sample Sampleville 6999 WA",  # a suburb word more
        "Lot 12 Sampleville 6999 WA",  # no street name
        "Lot 12 Fake Street 6999 WA",  # no suburb
        "Lot 12 Fake Lane Street Sampleville 6999 WA",  # only one type is dropped
    ],
)
def test_a_different_street_name_or_suburb_is_a_mismatch(project):
    assert verify_address(PYPDF, project) == SkipReason.ADDRESS_MISMATCH
    assert verify_address(PLUMBER, project) == SkipReason.ADDRESS_MISMATCH


@pytest.mark.parametrize(
    ("street", "project"),
    [
        ("2ND AVENUE", "Lot 12 3rd Avenue Sampleville 6999 WA"),  # an ordinal name
        ("THE ESPLANADE", "Lot 12 The Promenade Sampleville 6999 WA"),  # article
    ],
)
def test_a_name_with_an_ordinal_or_an_article_is_still_compared(street, project):
    text = PYPDF.replace("FAKE STREET", street)
    assert verify_address(text, project) == SkipReason.ADDRESS_MISMATCH
    same = project.replace("3rd", "2nd").replace("Promenade", "Esplanade")
    assert verify_address(text, same) is None


def test_an_unlisted_type_left_out_is_a_mismatch():
    # Safe side, Joey to confirm (decisions, 10 Dec 2026): only listed types.
    text = PYPDF.replace("FAKE STREET", "FAKE VIEW")
    assert verify_address(text, "Lot 12 Fake Sampleville 6999 WA") == (
        SkipReason.ADDRESS_MISMATCH
    )


@pytest.mark.parametrize(
    "text",
    [
        PYPDF.replace("Delivery:", "Deliver to:"),  # no label
        PYPDF + "Delivery: Lot No 12\n",  # a second label
        PYPDF.replace("FAKE STREET", ""),  # no street line
        PYPDF.replace("SAMPLEVILLE WA 6999", "SAMPLEVILLE"),  # no state/postcode
        PYPDF.replace("SAMPLEVILLE WA 6999", "WA 6999"),  # no suburb
        PYPDF.replace("FAKE STREET", "FAKÉ STREET"),  # a non-ASCII letter
    ],
)
def test_a_pdf_block_that_does_not_parse_is_no_check(text):
    assert site_address(text) is None
    assert verify_address(text, "Lot 12 Other Street Otherville 6999 WA") is None


@pytest.mark.parametrize(
    "text",
    [
        PYPDF.replace("Lot No 12 St No 34", "12 Fake Street"),  # no lot
        PYPDF.replace("Lot No 12 St No 34", ""),  # nothing after the label
        PYPDF.replace("Lot No 12 St No 34", "Lot No"),  # a lot without a number
    ],
)
def test_the_label_line_is_not_compared(text):
    assert verify_address(text, PROJECT) is None
    assert verify_address(text, "Lot 12 Other Street Sampleville 6999 WA") == (
        SkipReason.ADDRESS_MISMATCH
    )


@pytest.mark.parametrize(
    "project", ["", "---", "Lot 12", "Lot 12 (#34) 6999 WA", "Lot 12 Fäke St X"]
)
def test_a_project_address_without_words_to_compare_is_no_check(project):
    assert verify_address(PYPDF, project) is None


def texts(plumber: str = PLUMBER, pypdf: str = PYPDF) -> PdfTexts:
    return PdfTexts(plumber=plumber, pypdf=pypdf, data=b"%PDF-stand-in")


def test_both_readers_give_one_site_address():
    site = read_site(texts())
    assert not isinstance(site, Skip)
    assert site is not None
    assert site == site_address(PYPDF) == site_address(PLUMBER)
    assert project_matches(site, PROJECT) is None


def test_neither_reader_finding_the_block_is_no_check():
    none = PYPDF.replace("Delivery:", "Deliver to:")
    assert read_site(texts(plumber=none, pypdf=none)) is None


@pytest.mark.parametrize("which", ["plumber", "pypdf"])
def test_one_reader_finding_the_block_is_the_site(which):
    none = PYPDF.replace("Delivery:", "Deliver to:")
    site = read_site(texts(**{which: none}))
    assert site == site_address(PYPDF)
    assert project_matches(site, "Lot 12 Other Street Sampleville 6999 WA") == (
        SkipReason.ADDRESS_MISMATCH
    )


@pytest.mark.parametrize(
    "pypdf",
    [
        PYPDF.replace("FAKE STREET", "OTHER STREET"),  # another street
        PYPDF.replace("SAMPLEVILLE WA", "OTHERVILLE WA"),  # another suburb
    ],
)
def test_readers_with_different_sites_disagree(pypdf):
    assert read_site(texts(pypdf=pypdf)) == Skip(reason=SkipReason.READERS_DISAGREE)


@pytest.mark.parametrize(
    "pypdf",
    [
        PYPDF.replace("St No 34", "St No 35"),  # another street number
        PYPDF.replace("Lot No 12", "Lot No 13"),  # another lot
    ],
)
def test_another_label_line_on_one_reader_still_agrees(pypdf):
    assert not isinstance(read_site(texts(pypdf=pypdf)), Skip)
