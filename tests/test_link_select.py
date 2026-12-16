# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""W4's select in Choose Project when the results are drawn again under it
(live B1, 16 Dec 2026, issue 345; decisions, 16 Dec 2026, W4 select).

Headless Chromium on the fakes of the Note window and Choose Project the
other booking files use, plus a script that draws the results again: the old
pln cell leaves the page, so a click pinned to it fails at once ("not
attached to the DOM") and presses nothing. Tests never act on the page
themselves (guard_check.py): the page counts its own draws and picks. Values
are fake.

- The results must stay as they are for a while before the guard is asked.
"""

from collections.abc import Iterator

import pytest
from fakes.browser import shorten_waits
from playwright.sync_api import Browser, Locator, Page
from test_booking import NOTE_ID, link_page

from po_agent.core.errors import PoAgentError
from po_agent.mysys import booking
from po_agent.mysys.guard import ActionGuard

PLN = "pln_10001"
SELECT = "link_select_project"

# Added to a fake page: the search draws the results again as `again` says,
# and the body records how often they were drawn (`draws`), how often the pln
# was picked (`picks`) and after which draw (`pickedAt`).
DRAWS = """
<script>
const body = document.body.dataset;
const draw = search, link = pick;
body.draws = 0; body.picks = 0;
search = (text) => {
  const shown = () => {
    if (!document.getElementById('results')) return;
    body.draws = Number(body.draws) + 1;
    draw(text);
  };
  shown();
  %s
};
pick = () => { body.picks = Number(body.picks) + 1; body.pickedAt = body.draws; link(); };
</script>"""


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(10_000)
    yield page
    page.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


def body_data(page: Page, name: str) -> str | None:
    return page.locator("body").get_attribute(f"data-{name}")


def selects(guard: ActionGuard) -> list[str]:
    """How each select the guard was asked for ended."""
    return [outcome for action, outcome in guard.history if action == SELECT]


def note_on(page: Page, html: str) -> Locator:
    page.set_content(html)
    return booking.note_window(page, NOTE_ID)


# --- the results settle first -----------------------------------------------------


def test_results_drawn_again_are_settled_before_the_select(page, guard):
    # Drawn again 400 ms after they first show: the cell is picked once, on
    # the results that stayed, never on the ones about to go.
    window = note_on(page, link_page() + DRAWS % "setTimeout(shown, 400);")

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "draws") == "2"
    assert body_data(page, "picked-at") == "2"
    assert body_data(page, "picks") == "1"
    assert selects(guard) == ["done"]


def test_results_that_never_settle_are_still_put_to_the_guard(page, guard, monkeypatch):
    # A list MySys keeps drawing would otherwise stop every booking: once the
    # wait is over the guard vets the cell as it did before.
    shorten_waits(monkeypatch)
    window = note_on(page, link_page() + DRAWS % "setInterval(shown, 60);")

    try:
        booking.link_project(guard, page, window, PLN)
    except PoAgentError:
        pass  # which draw the click meets is chance

    assert selects(guard)
