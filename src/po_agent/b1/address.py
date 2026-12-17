"""Section 4, the address check: the project's address in MySys gives the
street-and-suburb, and the PDF's Job Address block must hold it where the rule
needs it; another lot or street number passes and is named
(docs/specs/spec.md section 4; SPEC.md -> MySys screen rules -> Project
address; decisions, 2 Nov and 17 Dec 2026).

Pure functions. Address text is untrusted page and PDF data: it never goes
into a return value other than these comparisons, or into run output.
"""

import re
from typing import NamedTuple

from po_agent.core.models import AddressField, SkipReason

# Section 4's street-type abbreviations, mapped to one form. Only these, until
# the real-PO seam shows a need for more (approved 2.4).
_STREET_TYPES = {
    "st": "street",
    "rd": "road",
    "ave": "avenue",
    "dr": "drive",
    "cres": "crescent",
    "ct": "court",
    "pl": "place",
    "bvd": "boulevard",
    "pde": "parade",
    "tce": "terrace",
    "cl": "close",
    "hwy": "highway",
    "ln": "lane",
}
# The words a suburb can follow, for a number that differs only (decisions, 17
# Dec 2026): the types above, and more that normalise() leaves as written. A
# type not here makes the address skip, as before that decision. Words also
# common in suburbs (Heights, Gardens, View) are left out on purpose.
_TYPE_WORDS = frozenset(_STREET_TYPES.values()) | {
    "way", "wy", "circuit", "cct", "cir", "grove", "gr", "gve", "loop",
    "esplanade", "esp", "parkway", "pkwy", "square", "sq", "promenade", "prom",
    "approach", "app", "entrance", "ent", "mews", "link", "turn", "retreat",
    "ramble", "rise",
}  # fmt: skip
_DIRECTIONS = {"north", "south", "east", "west", "n", "s", "e", "w"}
_STATES = {"wa", "nsw", "vic", "qld", "sa", "tas", "nt", "act"}
_POSTCODE = re.compile(r"[0-9]{4}")
_NOT_WORD = re.compile(r"[^0-9a-z]+")
# Lot <lot> [(#<house no>)] <street> <suburb> [<postcode>] [<state>]; the lot
# is one word of letters and digits ("12-A" or "12/13" doesn't parse). A state
# may also sit between the street and the suburb ("... Sample Way WA Sampleville
# 6000 WA"; decisions, 11 Nov 2026, address house-number line).
_PROJECT = re.compile(
    r"\s*lot\s+([0-9a-z]+)(?=\s|\(|$)\s*(?:\(\s*#([^)]*)\))?(.*)",
    re.IGNORECASE | re.DOTALL,
)
# A PDF line ending with a house number in brackets, "(13)" or "(#13A)": some
# B1 POs put it on its own line between the lot and the street.
_HOUSE_LINE = re.compile(r"(.*?)\(\s*#?\s*([0-9]+[a-z]?)\s*\)\s*", re.IGNORECASE)
# The label line's start: Lot <lot>, the lot one word of letters and digits.
_BLOCK_LOT = re.compile(r"\s*lot\s+([0-9a-z]+)(?=\s|$)(.*)", re.IGNORECASE)
# What may differ from the project's (decisions, 17 Dec 2026): a number, digits
# and one optional letter. Any other word in its place is not a number read
# ("Lot Upper Lane ..." has no lot; "Lot 1st Avenue ..." neither).
_NUMBER = re.compile(r"[0-9]+[a-z]?")
_JOB_ADDRESS = re.compile(r"Job Address\s*:", re.IGNORECASE)
# Any spelling of the label ("Job  Address", "JobAddress", "Job Address -"),
# on case-folded text: a second one, however written, is never missed.
_ANY_LABEL = re.compile(r"job[^0-9a-z]*address")
# R must hold at least a street and a suburb (review, 2.5).
_MIN_REST_WORDS = 2


class ProjectAddress(NamedTuple):
    lot: str  # case-folded
    rest: str  # the street-and-suburb text R, normalised


def _words(text: str) -> list[str]:
    """Case-folded words; punctuation and whitespace are separators."""
    return _NOT_WORD.sub(" ", text.casefold()).split()


def normalise(text: str) -> str:
    """Case-fold, collapse whitespace and punctuation, map street types."""
    return " ".join(_STREET_TYPES.get(word, word) for word in _words(text))


def parse_project_address(address: str) -> ProjectAddress | None:
    """The project's lot and R, or None when the string lacks its shape
    (no leading Lot, no lot, or fewer than two words after the lot)."""
    match = _PROJECT.fullmatch(address)
    if match is None:
        return None
    # A state word is dropped wherever it sits (MySys may put one after the
    # street too); then a trailing postcode.
    rest = [word for word in normalise(match.group(3)).split() if word not in _STATES]
    if rest and _POSTCODE.fullmatch(rest[-1]):
        rest.pop()
    if len(rest) < _MIN_REST_WORDS:
        return None
    return ProjectAddress(lot=match.group(1).casefold(), rest=" ".join(rest))


def project_house_number(address: str) -> str | None:
    """The project's house number from its "(#<house no>)" group, as one
    case-folded word ("(#13 )" gives "13"); None when there is none."""
    match = _PROJECT.fullmatch(address)
    if match is None or match.group(2) is None:
        return None
    return "".join(_words(match.group(2))) or None


def _project_house_is_a_number(address: str) -> bool:
    """The project's "(#...)" group holds one number ("45-47" is not one)."""
    match = _PROJECT.fullmatch(address)
    group = None if match is None else match.group(2)
    return group is not None and bool(_NUMBER.fullmatch(group.strip().casefold()))


def _shows_a_suburb(address: list[str]) -> bool:
    """R is a street name, its type, then a suburb: after the last type word
    comes a word that is not only a direction ("Sample Lane North")."""
    types = [index for index, word in enumerate(address) if word in _TYPE_WORDS]
    if not types or types[-1] == 0:
        return False
    return any(word not in _DIRECTIONS for word in address[types[-1] + 1 :])


def _block_lines(pdf_text: str) -> tuple[str, str, str] | None:
    """The text after the one "Job Address:" label on its line, the line
    under it and the line after that ("" when there is none); None when the
    label is missing or appears more than once, in any spelling."""
    if len(_ANY_LABEL.findall(pdf_text.casefold())) != 1:
        return None
    if len(_JOB_ADDRESS.findall(pdf_text)) != 1:
        return None
    lines = pdf_text.splitlines()
    for index, line in enumerate(lines):
        match = _JOB_ADDRESS.search(line)
        if match is not None:
            under = lines[index + 1] if index + 1 < len(lines) else ""
            after = lines[index + 2] if index + 2 < len(lines) else ""
            return line[match.end() :], under, after
    return None  # the label spans a line break


def job_address_block(pdf_text: str) -> str | None:
    """The Job Address block: the label line's rest plus the line under it."""
    lines = _block_lines(pdf_text)
    return None if lines is None else "\n".join(part for part in lines[:2] if part)


def _ends_with_address(words: list[str], address: list[str]) -> bool:
    """words end with the address, then nothing, a state, a postcode, or a
    state and a postcode in either order."""
    for size in range(3):
        head, tail = words[: len(words) - size], words[len(words) - size :]
        if head[-len(address) :] == address and _is_tail(tail):
            return True
    return False


def _is_tail(words: list[str]) -> bool:
    states = [word in _STATES for word in words]
    postcodes = [bool(_POSTCODE.fullmatch(word)) for word in words]
    return (
        sum(states) <= 1
        and sum(postcodes) <= 1
        and all(
            state or postcode for state, postcode in zip(states, postcodes, strict=True)
        )
    )


def _is_address(words: list[str], address: list[str]) -> bool:
    """words are exactly the address, then nothing or a tail."""
    return words[: len(address)] == address and _is_tail(words[len(address) :])


def _non_ascii_letter(*texts: str) -> bool:
    """A letter normalise() would turn into a word break (review, 2.5)."""
    return any(char.isalpha() and not char.isascii() for text in texts for char in text)


def job_address_line(pdf_text: str) -> str | None:
    """The text after the one "Job Address:" label on its line; None when
    there isn't exactly one label on one line. The readers must agree on it."""
    lines = _block_lines(pdf_text)
    return None if lines is None else lines[0]


class BlockNumbers(NamedTuple):
    """The Job Address block's numbers, case-folded."""

    lot: str
    house: str | None  # None: no house-number line


def block_numbers(pdf_text: str) -> BlockNumbers | None:
    """The lot on the label line and, when it is a lone lot, the house number
    in brackets that ends the line under it; None when no lot is read."""
    lines = _block_lines(pdf_text)
    match = None if lines is None else _BLOCK_LOT.fullmatch(lines[0])
    if lines is None or match is None:
        return None
    house = None if _words(match.group(2)) else _HOUSE_LINE.fullmatch(lines[1])
    return BlockNumbers(
        lot=match.group(1).casefold(),
        house=None if house is None else house.group(2).casefold(),
    )


def address_differences(
    pdf_text: str, project_address: str
) -> tuple[AddressField, ...]:
    """For an address verify_address passes: which numbers are not the
    project's. A PDF that shows no house number differs in none."""
    numbers = block_numbers(pdf_text)
    project = parse_project_address(project_address)
    if numbers is None or project is None:
        return ()
    differs: list[AddressField] = []
    if numbers.lot != project.lot:
        differs.append("lot")
    if numbers.house not in (None, project_house_number(project_address)):
        differs.append("street_number")
    return tuple(differs)


def verify_address(
    pdf_text: str, project_address: str, *, exact_line_under: bool = False
) -> SkipReason | None:
    """Step 9: None when the PDF's Job Address block holds a lot and the
    project's R, else the skip (decisions, 30 Oct, 2 Nov and 17 Dec 2026).

    The label line must start "Lot <lot>", the lot one word of letters and
    digits. If more follows on it, that rest must be exactly R plus an
    optional tail (state, postcode, or both in either order); if nothing
    follows, the line under it must end with R and an optional tail. With
    exact_line_under (pypdf's text, which reads the Supplier column apart),
    that line must be exactly R and a tail.

    A lone lot whose line under ends with a house number in brackets
    ("(13)"; exactly that with exact_line_under) takes the address from the
    line after, by the same rules. The project's "(#...)" must hold a house
    number too, the same or another; a project without one is
    ADDRESS_MISMATCH (decisions, 11 Nov 2026, address house-number line).

    A lot or house number that differs from the project's passes
    (address_differences names it) when both are numbers, digits and one
    optional letter; R shows a suburb; and, for the lot, it is alone on its
    line: on the street's line "Lot 9 Mile Road" may be a blank lot and
    another street (decisions, 17 Dec 2026).

    ADDRESS_UNVERIFIABLE when something can't be parsed: the project address
    (R of at least two words), no single label in any spelling, a label line
    not starting "Lot <lot>", a lone lot with nothing under it, or a non-ASCII
    letter in the project address or the block. ADDRESS_MISMATCH when both
    parse and R is not where the rule needs it, or a number differs and may
    not.
    """
    project = parse_project_address(project_address)
    lines = _block_lines(pdf_text)
    if project is None or lines is None:
        return SkipReason.ADDRESS_UNVERIFIABLE
    label_line, under, after = lines
    match = _BLOCK_LOT.fullmatch(label_line)
    if match is None or _non_ascii_letter(project_address, label_line, under):
        return SkipReason.ADDRESS_UNVERIFIABLE
    rest, under_words = normalise(match.group(2)).split(), normalise(under).split()
    if not rest and not under_words:
        return SkipReason.ADDRESS_UNVERIFIABLE
    address = project.rest.split()
    house = None if rest else _HOUSE_LINE.fullmatch(under)
    if house is not None:
        # The line after is read only here (pypdf's normal layout has the
        # Supervisor line there).
        if _non_ascii_letter(after):
            return SkipReason.ADDRESS_UNVERIFIABLE
        after_words = normalise(after).split()
        if exact_line_under:
            found = not house.group(1).strip() and _is_address(after_words, address)
        else:
            found = _ends_with_address(after_words, address)
    elif rest:
        found = _is_address(rest, address)
    elif exact_line_under:
        found = _is_address(under_words, address)
    else:
        found = _ends_with_address(under_words, address)
    lot = match.group(1).casefold()
    lot_differs = lot != project.lot
    house_differs = house is not None and (
        house.group(2).casefold() != project_house_number(project_address)
    )
    lot_may = not rest and all(map(_NUMBER.fullmatch, (lot, project.lot)))
    if (
        not found
        or (lot_differs and not lot_may)
        or (house_differs and not _project_house_is_a_number(project_address))
        or ((lot_differs or house_differs) and not _shows_a_suburb(address))
    ):
        return SkipReason.ADDRESS_MISMATCH
    return None
