"""Agent 3's PDF rules on both code readers' text (task 10.4; SPEC.md ->
Agent 3: Summit variations, PDF patterns; decisions, 1 Dec 2026, Agent 3
readers).

Pure functions, no browser code. The two readers are B1's (`b1/readers.py`):
pdfplumber's and pypdf's text of Note A's PDF in a `PdfTexts`, "" where a
library reads none. The company line and the PO are Summit's
(`summit.reader_rules.read_text`, by import); this module adds the case the
items block holds and applies SPEC's PDF rows in their order. The title's PO,
Note B's client ref and the company table are the decision engine's (10.7).

Patterns, pinned on Joey's 4 sample POs as masked shapes:
- the items block is Summit's: after the first line starting `DESCRIPTION`,
  before the first line holding `Total:` or `GST:`; any later line in
  either reader's item-row layout is another item (defense in depth: Joey,
  1 Dec 2026, an extra item "will never happen");
- a priced row is any line in the block holding an amount; its name is read
  only in pdfplumber's layout, "STRUCTURAL DRAWINGS 1.000 EA 99.00 99.00",
  or pypdf's, "1.000  99.00 99.00EASTRUCTURAL DRAWINGS" (the unit glued to
  the name). A priced row in neither layout reads as another item, so an
  odd layout never hides one;
- an item is a priced row plus the description lines under it, up to the
  next priced row; the re-certification line is a description line of the
  `STRUCTURAL DRAWINGS` item starting `RE-CERTIFICATION`, in capitals, then
  a space or the line's end;
- the site-report item is a priced row whose name holds the words
  `SITE REPORT`, in capitals, as whole words (a space or the name's edge on
  each side): `SITE REPORT`, `AMENDED SITE REPORT` (Joey's keyword rule,
  decisions, 8 Dec 2026). In pypdf's layout the unit, 1-4 capitals (or
  none), may sit before the words; a run-on word the unit could hide reads
  on pdfplumber,
  so the readers disagree (READERS_DISAGREE), never a false case;
- case b: that item alone (one Variation: Residential Analysis); case a:
  that item and one site-report item, in either order (two Variations).
  Anything else, an item twice or two site-report rows included, is no
  case: NOT_RECERTIFICATION.
"""

import re
from enum import StrEnum

from po_agent.b1.readers import PdfTexts, read
from po_agent.core.models import Frozen, Skip, SkipReason
from po_agent.summit import reader_rules as summit_rules

__all__ = ["Case", "VariationReading", "agreement", "check_pdf", "read", "read_text"]

RECERTIFICATION_ITEM = "STRUCTURAL DRAWINGS"
SITE_REPORT_ITEM = "SITE REPORT"
_DESCRIPTION = "DESCRIPTION"
_TOTALS = ("Total:", "GST:")

_AMOUNT = r"[0-9][0-9,]*\.[0-9]{2}"
_QUANTITY = r"[0-9][0-9,]*\.[0-9]+"
_PRICED = re.compile(r"[0-9]\.[0-9]{2}")
# pdfplumber: the name, then quantity, unit, price and total.
_PLUMBER_ROW = re.compile(
    rf"(?P<name>\S.*?) {_QUANTITY} [A-Z]{{1,4}} {_AMOUNT} {_AMOUNT}"
)
# pypdf: quantity, price and total, then the unit glued to the name.
_PYPDF_ROW = re.compile(rf"{_QUANTITY}\s+{_AMOUNT}\s+{_AMOUNT}(?P<unit_name>[A-Z].*)")
_RECERTIFICATION_LINE = re.compile(r"RE-CERTIFICATION(?:\s.*)?")
# The site-report words, whole: a pdfplumber name holding them; a pypdf
# unit and name, the unit (0-4 capitals, as before) glued to the words when
# they start the name.
_SITE_REPORT_WORDS = rf"(?:.*\s)?{SITE_REPORT_ITEM}(?:\s.*)?"
_PLUMBER_SITE_REPORT = re.compile(_SITE_REPORT_WORDS)
_PYPDF_SITE_REPORT = re.compile(rf"[A-Z]{{0,4}}{_SITE_REPORT_WORDS}")
_PYPDF_RECERTIFICATION = re.compile(rf"[A-Z]{{0,4}}{RECERTIFICATION_ITEM}")


class Case(StrEnum):
    """SPEC's two cases: which Variations a Note A asks for."""

    A = "a"  # re-certification and a site report: two Variations
    B = "b"  # re-certification alone: one Variation, Residential Analysis


class VariationReading(Frozen):
    """What one reader found in a Note A PDF; "" or None where nothing was
    found."""

    company: str
    po_number: str
    case: Case | None


def _item_row(line: str) -> bool:
    """The line is a priced row in pdfplumber's or pypdf's layout."""
    return bool(_PLUMBER_ROW.fullmatch(line) or _PYPDF_ROW.fullmatch(line))


def _item_kind(line: str) -> str:
    """A priced row's item: `STRUCTURAL DRAWINGS` (the exact name),
    `SITE REPORT` (a name holding the words), else "" (another item, or
    neither layout reads one)."""
    plumber = _PLUMBER_ROW.fullmatch(line)
    if plumber:
        name = plumber["name"]
        if name == RECERTIFICATION_ITEM:
            return RECERTIFICATION_ITEM
        return SITE_REPORT_ITEM if _PLUMBER_SITE_REPORT.fullmatch(name) else ""
    pypdf = _PYPDF_ROW.fullmatch(line)
    if pypdf:
        unit_name = pypdf["unit_name"]
        if _PYPDF_RECERTIFICATION.fullmatch(unit_name):
            return RECERTIFICATION_ITEM
        return SITE_REPORT_ITEM if _PYPDF_SITE_REPORT.fullmatch(unit_name) else ""
    return ""


def _items(lines: list[str]) -> list[tuple[str, list[str]]]:
    """The block's items: each priced row's kind and the lines under it. A
    line after the block in either reader's item-row layout is another item
    too, so a totals word in a description line never hides one."""
    starts = [i for i, line in enumerate(lines) if line.startswith(_DESCRIPTION)]
    if not starts:
        return []
    items: list[tuple[str, list[str]]] = []
    rest = lines[starts[0] + 1 :]
    for at, line in enumerate(rest):
        if any(total in line for total in _TOTALS):
            items += [("", []) for after in rest[at:] if _item_row(after)]
            break
        if _PRICED.search(line):
            items.append((_item_kind(line), []))
        elif items:
            items[-1][1].append(line)
    return items


def _case(lines: list[str]) -> Case | None:
    items = _items(lines)
    names = sorted(name for name, _ in items)
    recertification = any(
        name == RECERTIFICATION_ITEM
        and any(_RECERTIFICATION_LINE.fullmatch(line) for line in description)
        for name, description in items
    )
    if not recertification:
        return None
    if names == [RECERTIFICATION_ITEM]:
        return Case.B
    if names == sorted((RECERTIFICATION_ITEM, SITE_REPORT_ITEM)):
        return Case.A
    return None


def read_text(text: str) -> VariationReading:
    """One reader's text read with Agent 3's patterns."""
    summit = summit_rules.read_text(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return VariationReading(
        company=summit.company, po_number=summit.po_number, case=_case(lines)
    )


def agreement(texts: PdfTexts) -> dict[str, bool]:
    """Per field: do both readers find the same thing (no values)."""
    plumber, pypdf = read_text(texts.plumber), read_text(texts.pypdf)
    return {
        "company": plumber.company == pypdf.company,
        "po number": plumber.po_number == pypdf.po_number,
        "case": plumber.case == pypdf.case,
    }


def check_pdf(texts: PdfTexts) -> Skip | VariationReading:
    """SPEC's PDF rows in order: both readers give text (PDF_UNREADABLE);
    case a or b on a reader (neither -> NOT_RECERTIFICATION); the three
    fields equal on both, the case included (READERS_DISAGREE); one
    well-formed PO (PO_MISMATCH). Else the reading both readers share."""
    if not texts.plumber.strip() or not texts.pypdf.strip():
        return Skip(reason=SkipReason.PDF_UNREADABLE)
    plumber, pypdf = read_text(texts.plumber), read_text(texts.pypdf)
    if plumber.case is None and pypdf.case is None:
        return Skip(reason=SkipReason.NOT_RECERTIFICATION)
    if plumber != pypdf:
        return Skip(reason=SkipReason.READERS_DISAGREE)
    if not plumber.po_number:
        return Skip(reason=SkipReason.PO_MISMATCH)
    return plumber
