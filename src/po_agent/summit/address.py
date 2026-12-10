"""Summit's address check (decisions, 10 Dec 2026, Summit address instead of
company names; SPEC.md -> Client 2: Summit Home, Decision checks).

Pure functions. The PDF's site address is its "Delivery:" block, pinned on
the 11 real Summit PDFs as masked shapes:

    [left column text] Delivery:Lot No <lot> [St No <street number>]
    <street>
    [ABN: <digits and dashes>] <suburb> <state> <postcode>

pypdf reads the block alone; pdfplumber glues the left column on (text
before the label, our ABN before the suburb). The project's Address in
MySys is "Lot <lot> <street> <suburb> <postcode> <state>" (B1's
`parse_project_address`, whose "(#<house no>)" is ignored here). They match
when the lot (safe side, Joey to confirm) and the street-and-suburb words
are equal after B1's normalisation (case, punctuation, street types); the
street number is never compared (Joey: "no need to check street number").

Address text is untrusted PDF and page data: it never goes into run output.
"""

import re
from typing import NamedTuple

from po_agent.b1.address import normalise, parse_project_address
from po_agent.b1.readers import PdfTexts
from po_agent.core.models import Skip, SkipReason

_LABEL = "delivery:"  # case-folded; exactly one in the text
# The label line's rest: Lot [No] <lot> [St No <street number>], the lot one
# word of letters and digits holding a digit.
_LOT_LINE = re.compile(
    r"\s*lot(?:\s+no\.?)?\s+(?=[0-9a-z]*[0-9])([0-9a-z]+)"
    r"(?:\s+st(?:reet)?\s+no\.?\s*[0-9a-z/-]+)?\s*",
    re.IGNORECASE,
)
# pdfplumber: our ABN from the left column, before the suburb.
_ABN = re.compile(r"\s*ABN:\s*[0-9][0-9 -]*[0-9]\s+")
_STATES = {"wa", "nsw", "vic", "qld", "sa", "tas", "nt", "act"}
_POSTCODE = re.compile(r"[0-9]{4}")


class SiteAddress(NamedTuple):
    lot: str  # case-folded
    words: tuple[str, ...]  # the street then the suburb, normalised


def _non_ascii_letter(*texts: str) -> bool:
    return any(char.isalpha() and not char.isascii() for text in texts for char in text)


def _suburb(line: str) -> list[str] | None:
    """The suburb's words: the line without pdfplumber's ABN, ending with a
    state and a postcode (either order, one each); None otherwise."""
    words = normalise(_ABN.sub("", line, count=1)).split()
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
    its shape (no label or two, a label line not `Lot [No] <lot> [St No
    <n>]`, no street line, a suburb line without its state and postcode, a
    non-ASCII letter)."""
    if pdf_text.casefold().count(_LABEL) != 1:
        return None
    lines = pdf_text.splitlines()
    index = next(i for i, line in enumerate(lines) if _LABEL in line.casefold())
    if index + 2 >= len(lines):
        return None
    label_line = lines[index]
    rest = label_line[label_line.casefold().index(_LABEL) + len(_LABEL) :]
    street_line, suburb_line = lines[index + 1], lines[index + 2]
    if _non_ascii_letter(rest, street_line, suburb_line):
        return None
    lot = _LOT_LINE.fullmatch(rest)
    street = normalise(street_line).split()
    suburb = _suburb(suburb_line)
    if lot is None or not street or suburb is None:
        return None
    return SiteAddress(lot=lot.group(1).casefold(), words=(*street, *suburb))


def read_site(texts: PdfTexts) -> Skip | SiteAddress:
    """Both readers' site address: ADDRESS_UNVERIFIABLE when neither finds
    one, READERS_DISAGREE when they differ (one finds none included)."""
    plumber, pypdf = site_address(texts.plumber), site_address(texts.pypdf)
    if plumber is None and pypdf is None:
        return Skip(reason=SkipReason.ADDRESS_UNVERIFIABLE)
    if plumber != pypdf or plumber is None:
        return Skip(reason=SkipReason.READERS_DISAGREE)
    return plumber


def project_matches(site: SiteAddress, project_address: str) -> SkipReason | None:
    """None when the project's Address has the site's lot, street and suburb;
    ADDRESS_UNVERIFIABLE when it doesn't parse (B1's rule: a leading Lot and
    at least two words after it) or holds a non-ASCII letter;
    ADDRESS_MISMATCH otherwise."""
    project = parse_project_address(project_address)
    if project is None or _non_ascii_letter(project_address):
        return SkipReason.ADDRESS_UNVERIFIABLE
    if project.lot != site.lot or tuple(project.rest.split()) != site.words:
        return SkipReason.ADDRESS_MISMATCH
    return None
