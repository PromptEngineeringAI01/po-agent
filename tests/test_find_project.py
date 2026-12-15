"""`driver.find_project`: B1's project check before the take (decisions, 15
Dec 2026, project check before the take). The page steps are faked by name;
the search itself is tests/test_booking.py's. Values are fake."""

import pytest

from po_agent.b1.decision import B1ProjectRule
from po_agent.core.models import Skip, SkipReason
from po_agent.mysys import booking, driver


def project(ref: str, pln: str = "pln_10001") -> dict[str, str]:
    return {"Project No.": pln, "Client Ref No.": ref, "Company": "B1 Homes"}


@pytest.mark.parametrize(
    ("rows", "pages", "expected"),
    [
        ([project("2600001B")], 1, "pln_10001"),
        ([], 1, Skip(reason=SkipReason.PROJECT_NOT_FOUND)),
        ([project("2600009B")], 1, Skip(reason=SkipReason.PROJECT_NOT_FOUND)),
        ([project("2600001B")], 2, Skip(reason=SkipReason.PROJECT_AMBIGUOUS)),
    ],
)
def test_the_project_check_searches_and_opens_nothing(
    monkeypatch, rows, pages, expected
):
    steps = []
    monkeypatch.setattr(driver, "reload_home", lambda *a: steps.append("reload"))
    monkeypatch.setattr(
        booking, "open_projects", lambda *a: steps.append("projects") or "panel"
    )

    def search(guard, page, panel, internal_no):
        steps.append(f"search {internal_no}")
        return rows, pages

    monkeypatch.setattr(booking, "search_project_rows", search)
    monkeypatch.setattr(booking, "open_project", lambda *a: steps.append("opened"))

    found = driver.find_project(
        None, None, "url", "user", "pw", "2600001B", B1ProjectRule("live")
    )

    assert found == expected
    assert steps == ["reload", "projects", "search 2600001B"]
