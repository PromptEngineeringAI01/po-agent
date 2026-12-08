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
- case b: that item alone (one Variation: Residential Analysis); case a:
  that item and one site-report item, named exactly `SITE REPORT` or
  `AMENDED SITE REPORT` (decisions, 8 Dec 2026), in either order (two
  Variations). Anything else, an item twice or both site-report names
  included, is no case: NOT_RECERTIFICATION.
"""

import re
from enum import StrEnum

from po_agent.b1.readers import PdfTexts, read
from po_agent.core.models import Frozen, Skip, SkipReason
from po_agent.summit import reader_rules as summit_rules

__all__ = ["Case", "VariationReading", "agreement", "check_pdf", "read", "read_text"]

RECERTIFICATION_ITEM = "STRUCTURAL DRAWINGS"
SITE_REPORT_ITEM = "SITE REPORT"
AMENDED_SITE_REPORT_ITEM = "AMENDED SITE REPORT"
# Either name is the case-a site report; exactly one such item per PO.
SITE_REPORT_ITEMS = (SITE_REPORT_ITEM, AMENDED_SITE_REPORT_ITEM)
_KNOWN_ITEMS = (RECERTIFICATION_ITEM, *SITE_REPORT_ITEMS)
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


def _item_name(line: str) -> str:
    """A priced row's item name, "" when neither layout reads one."""
    plumber = _PLUMBER_ROW.fullmatch(line)
    if plumber:
        return plumber["name"]
    pypdf = _PYPDF_ROW.fullmatch(line)
    if pypdf:
        unit_name = pypdf["unit_name"]
        # At most one known name fits: a 1-4 capital unit can never take
        # "AMENDED " (it holds a space), so "EAAMENDED SITE REPORT" splits
        # only as EA + AMENDED SITE REPORT, never as a SITE REPORT.
        for name in _KNOWN_ITEMS:
            if re.fullmatch(rf"[A-Z]{{1,4}}{re.escape(name)}", unit_name):
                return name
        return unit_name
    return ""


def _items(lines: list[str]) -> list[tuple[str, list[str]]]:
    """The block's items: each priced row's name and the lines under it. A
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
            items.append((_item_name(line), []))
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
    if any(
        names == sorted((RECERTIFICATION_ITEM, site_report))
        for site_report in SITE_REPORT_ITEMS
    ):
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
