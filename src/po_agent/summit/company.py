"""Summit's company names against the creator table (task 9.9; SPEC.md ->
Client 2: Summit Home, Creator table).

Pure. A name names a table row when it equals the row's name or one of its
aliases, trimmed and case-insensitive, whole name only. A name not in the
table names no row: COMPANY_UNKNOWN, so a missing alias costs coverage,
never a wrong write. The table itself is the client file's
(`config/clients/summit.toml`, checked by `core/config.py`: every name and
alias names one row only).
"""

from collections.abc import Sequence

from po_agent.core.config import Company


def fold(name: str) -> str:
    """A name or cell as it is compared: trimmed, case-folded."""
    return name.strip().casefold()


def row_for(name: str, table: Sequence[Company]) -> Company | None:
    """The table row `name` names, None when it names none."""
    wanted = fold(name)
    if not wanted:
        return None
    for company in table:
        if wanted in {fold(n) for n in (company.name, *company.aliases)}:
            return company
    return None


def agrees(title: str, pdf: str, project: Company, table: Sequence[Company]) -> bool:
    """Agent 2's Company agrees check (SPEC.md -> Client 2, Decision checks;
    decisions, 4 and 10 Dec 2026): the title's and the PDF's names name one table
    row (safe side, Joey to confirm), and the project's row is that row, or
    agrees with any row (Summit Projects), or lists both names in its
    `also_agrees` (Summit New Homes and Summit Homes Display with the New Gen
    and EasyStart brand; decisions, 10 Dec 2026)."""
    title_row = row_for(title, table)
    pdf_row = row_for(pdf, table)
    if title_row is None or pdf_row is None or title_row.name != pdf_row.name:
        return False
    if project.name == title_row.name or project.agrees_with_any_row:
        return True
    also = {fold(name) for name in project.also_agrees}
    return fold(title) in also and fold(pdf) in also
