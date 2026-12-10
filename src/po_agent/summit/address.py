"""Summit's address check (decisions, 10 Dec 2026, Summit address instead of
company names, and the lenient address check; SPEC.md -> Client 2: Summit
Home, Decision checks).

Pure functions. The PDF's site address is its "Delivery:" block, pinned on
the 11 real Summit PDFs as masked shapes:

    [left column text] Delivery:Lot No <lot> [St No <street number>]
    <street>
    [ABN: <digits and dashes>] <suburb> <state> <postcode>

pypdf reads the block alone; pdfplumber glues the left column on (text
before the label, our ABN before the suburb). The label line is not read.

A second check, not strict (Joey: "address just a second check, don't be
strict, as long as the client number is same, it is fine"): the project's
Address in MySys must end with the PDF's suburb, and the words before it
must end with the PDF's street name. The lot, the street number and one
trailing street type are never compared; an address that can't be read on
either side is no check.

Address text is untrusted PDF and page data: it never goes into run output.
"""

import re
from typing import NamedTuple

from po_agent.b1.address import normalise
from po_agent.b1.readers import PdfTexts
from po_agent.core.models import Skip, SkipReason

_LABEL = "delivery:"  # case-folded; exactly one in the text
# pdfplumber: our ABN from the left column, before the suburb.
_ABN = re.compile(r"\s*ABN:\s*[0-9][0-9 -]*[0-9]\s+")
_STATES = {"wa", "nsw", "vic", "qld", "sa", "tas", "nt", "act"}
_POSTCODE = re.compile(r"[0-9]{4}")
# Street types one side may leave out (after B1's normalisation, which
# already spells out st, rd, ave, dr, cres, ct, pl, bvd, pde, tce, cl, hwy,
# ln). Safe side, Joey to confirm: a type not listed must be on both sides.
_MORE_ABBREVIATIONS = {
    "cct": "circuit",
    "cir": "circuit",
    "gr": "grove",
    "gve": "grove",
    "esp": "esplanade",
    "pkwy": "parkway",
    "sq": "square",
    "wy": "way",
    "prom": "promenade",
    "app": "approach",
    "ent": "entrance",
}
_STREET_TYPES = frozenset(
    {
        "street", "road", "avenue", "drive", "crescent", "court", "place",
        "boulevard", "parade", "terrace", "close", "highway", "lane",
        "way", "loop", "circuit", "grove", "rise", "mews", "vista", "gardens",
        "promenade", "parkway", "retreat", "approach", "square", "walk",
        "link", "turn", "bend", "chase", "esplanade", "entrance", "quay",
        "ridge", "crest", "outlook", "trail", "glade", "ramble",
    }
)  # fmt: skip
# Words before the street name: a lot or a street number, never compared.
# A number word is digits and at most one letter ("12", "12a"); an ordinal
# ("2nd", "21st") is part of the name.
_NUMBER_WORDS = frozenset({"lot", "no"})
_NUMBER = re.compile(r"[0-9]+[a-z]?")


class SiteAddress(NamedTuple):
    street: tuple[str, ...]  # the street name, normalised, type and number gone
    suburb: tuple[str, ...]  # normalised


def _words(text: str) -> list[str]:
    """B1's normalised words, more street-type abbreviations spelt out."""
    return [_MORE_ABBREVIATIONS.get(word, word) for word in normalise(text).split()]


def _street_name(words: list[str]) -> tuple[str, ...]:
    """The words without a leading lot or street number and without one
    trailing listed street type (a name word other than "the" must be left
    for it to go: "The Esplanade" keeps its type)."""
    start = 0
    while start < len(words) and (
        words[start] in _NUMBER_WORDS or _NUMBER.fullmatch(words[start])
    ):
        start += 1
    name = words[start:]
    if len(name) > 1 and name[-1] in _STREET_TYPES and name[:-1] != ["the"]:
        name = name[:-1]
    return tuple(name)


def _non_ascii_letter(*texts: str) -> bool:
    return any(char.isalpha() and not char.isascii() for text in texts for char in text)


def _suburb(line: str) -> list[str] | None:
    """The suburb's words: the line without pdfplumber's ABN, ending with a
    state and a postcode (either order, one each); None otherwise."""
    words = _words(_ABN.sub("", line, count=1))
    tail = words[-2:]
    if not (
        len(tail) == 2
        and sum(word in _STATES for word in tail) == 1
        and sum(bool(_POSTCODE.fullmatch(word)) for word in tail) == 1
    ):
        return None
    suburb = words[:-2]
    return suburb or None


def site_address(pdf_text: str) -> SiteAddress | None:
    """The PDF's site address, or None when the block isn't there once in
    its shape (no label or two, no street name on the next line, a suburb
    line without its state and postcode, a non-ASCII letter)."""
    if pdf_text.casefold().count(_LABEL) != 1:
        return None
    lines = pdf_text.splitlines()
    index = next(i for i, line in enumerate(lines) if _LABEL in line.casefold())
    if index + 2 >= len(lines):
        return None
    street_line, suburb_line = lines[index + 1], lines[index + 2]
    if _non_ascii_letter(street_line, suburb_line):
        return None
    street = _street_name(_words(street_line))
    suburb = _suburb(suburb_line)
    if not street or suburb is None:
        return None
    return SiteAddress(street=street, suburb=tuple(suburb))


def read_site(texts: PdfTexts) -> Skip | SiteAddress | None:
    """Both readers' site address: READERS_DISAGREE when both find one and
    they differ; else the one found (safe side, Joey to confirm: one reader's
    site can only add a skip), or None when neither finds one (no check)."""
    plumber, pypdf = site_address(texts.plumber), site_address(texts.pypdf)
    if plumber is not None and pypdf is not None and plumber != pypdf:
        return Skip(reason=SkipReason.READERS_DISAGREE)
    return plumber if plumber is not None else pypdf


def project_matches(
    site: SiteAddress | None, project_address: str
) -> SkipReason | None:
    """ADDRESS_MISMATCH when the project's Address names another street or
    suburb than the site; None when they match or there is nothing to
    compare (no site, a non-ASCII letter, no street or suburb word)."""
    if site is None or _non_ascii_letter(project_address):
        return None
    words = [
        word
        for word in _words(project_address)
        if word not in _STATES and not _POSTCODE.fullmatch(word)
    ]
    if not _street_name(words):
        return None  # empty, "---", or only a lot and numbers
    cut = len(words) - len(site.suburb)
    if cut <= 0 or tuple(words[cut:]) != site.suburb:
        return SkipReason.ADDRESS_MISMATCH
    if _street_name(words[:cut]) != site.street:
        return SkipReason.ADDRESS_MISMATCH
    return None
