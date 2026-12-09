"""Agent 3's PDF rules on both code readers' text (task 10.4; SPEC.md ->
Agent 3: Summit variations, PDF patterns; decisions, 1 Dec 2026, Agent 3
readers, 8 Dec 2026, Joey's keyword rule, and 9 Dec 2026, case c).

Pure functions, no browser code. The two readers are B1's (`b1/readers.py`):
pdfplumber's and pypdf's text of Note A's PDF in a `PdfTexts`, "" where a
library reads none. The company line and the PO are Summit's
(`summit.reader_rules.read_text`, by import); this module adds the case the
items block holds and applies SPEC's PDF rows in their order. The title's PO,
Note B's client ref and the company table are the decision engine's (10.7).

Joey's keyword rule (8 Dec 2026): "if it contain Re-certification then it's
for structural variations, if it contains site report, it's for site
classification variations". No item name, item count or row layout:
- the items block is Summit's: after the first line starting `DESCRIPTION`,
  before the first line holding `Total:` or `GST:`;
- case b: the block holds `RE-CERTIFICATION` (one Variation, Residential
  Analysis); case a: it holds `RE-CERTIFICATION` and `SITE REPORT` (two
  Variations, Site Classification & Footing Details first); case c: it
  holds `SITE REPORT` and no `RE-CERTIFICATION` (one Variation, Site
  Classification & Footing Details; Joey, 9 Dec 2026). Each word anywhere
  in a line, as text (`AMENDED SITE REPORT` too);
- no case, NOT_RECERTIFICATION: neither word; `COMPACTION TEST` anywhere
  in the text, in any case (that PO is Agent 2's); and, safe side, Joey to
  confirm, either word under the block's end (a totals word in a
  description line never hides one), either word in the block not in
  capitals, a report the words miss (`REPORT` other than in `SITE REPORT`,
  or `CLASSIFICATION`), or a site report beside `CERT` in any other form
  or case (`RECERTIFICATION`, `RE CERTIFICATION`, `RE-CERT`, `RECERT`: a
  re-certification the words miss, never case c; PR review): never a
  Variation fewer or more than the PO asks for. Runs of spaces count as
  one.
"""

from enum import StrEnum

from po_agent.b1.readers import PdfTexts, read
from po_agent.core.models import Frozen, Skip, SkipReason
from po_agent.summit import reader_rules as summit_rules

__all__ = ["Case", "VariationReading", "agreement", "check_pdf", "read", "read_text"]

RECERTIFICATION = "RE-CERTIFICATION"
SITE_REPORT = "SITE REPORT"
COMPACTION = "COMPACTION TEST"
_KEYWORDS = (RECERTIFICATION, SITE_REPORT)
_REPORT = "REPORT"
_CLASSIFICATION = "CLASSIFICATION"
_CERT = "CERT"  # CERTIFICATION, RE-CERT, RECERT: never case c
_DESCRIPTION = "DESCRIPTION"
_TOTALS = ("Total:", "GST:")


class Case(StrEnum):
    """SPEC's three cases: which Variations a Note A asks for."""

    A = "a"  # re-certification and a site report: two Variations
    B = "b"  # re-certification alone: one Variation, Residential Analysis
    C = "c"  # a site report alone: one Variation, Site Classification


class VariationReading(Frozen):
    """What one reader found in a Note A PDF; "" or None where nothing was
    found."""

    company: str
    po_number: str
    case: Case | None


def _holds(lines: list[str], word: str) -> bool:
    """A line holds the word, in any case."""
    return any(word in line.upper() for line in lines)


def _not_in_capitals(lines: list[str], word: str) -> bool:
    """A line holds the word other than in capitals."""
    return any(line.upper().count(word) != line.count(word) for line in lines)


def _other_report(lines: list[str]) -> bool:
    """A report or classification the words `SITE REPORT` miss (`SOIL
    REPORT`, `SITE CLASSIFICATION REPORT`, `SITE` and `REPORT` on two
    lines), in any case: it would book one Variation short."""
    text = " \n ".join(line.upper() for line in lines)
    return text.count(_REPORT) != text.count(SITE_REPORT) or _CLASSIFICATION in text


def _case(lines: list[str]) -> Case | None:
    lines = [" ".join(line.split()) for line in lines]
    if _holds(lines, COMPACTION):
        return None
    starts = [i for i, line in enumerate(lines) if line.startswith(_DESCRIPTION)]
    if not starts:
        return None
    rest = lines[starts[0] + 1 :]
    ends = [i for i, line in enumerate(rest) if any(t in line for t in _TOTALS)]
    end = ends[0] if ends else len(rest)
    block, after = rest[:end], rest[end:]
    if any(_holds(after, word) or _not_in_capitals(block, word) for word in _KEYWORDS):
        return None
    if _other_report(block):
        return None
    site_report = _holds(block, SITE_REPORT)
    if not _holds(block, RECERTIFICATION):
        # A re-certification spelled or abbreviated otherwise is never case c
        # (PR review).
        certification = _holds(block, _CERT)
        return Case.C if site_report and not certification else None
    return Case.A if site_report else Case.B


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
    a case on a reader (none on either -> NOT_RECERTIFICATION); the three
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
