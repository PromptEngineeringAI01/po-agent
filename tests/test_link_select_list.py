# ruff: noqa: E501 - the fake page HTML and JS read better unwrapped
"""W4's select in Choose Project waits for the search's own results (live B1,
issues 289, 345 and 346; decisions, 16 Dec 2026, W4 select).

Choose Project opens on an unfiltered list, page 1 of the newest projects,
and keeps it after Enter until the search's result replaces it (the 28 Oct
2026 probe's captures). A project made minutes before its booking is in that
old list, so the agent found its cell at once and clicked while the list was
being replaced: the cell was gone and the click failed.

Headless Chromium on the fakes of the Note window and Choose Project the
other booking files use, plus a script that lists as MySys does. Tests never
act on the page themselves (guard_check.py): the page records which list the
pln was picked from. B1 and Summit (the shared booker's W4), Agent 3 (V4 and
V5). Values are fake.
"""

from collections.abc import Iterator
from types import SimpleNamespace

import pytest
import test_booker_offline as b1
import test_summit_booking as summit
from fakes.browser import booking_waits, shorten_waits
from playwright.sync_api import Browser, Locator, Page
from test_booking import NOTE_ID, link_page
from test_summit_take_return import RUN_ID, note_page, window_of
from test_variation_booker_offline import HOLDER, OWNER, held_note_link_page

from po_agent.core.errors import PartialWrite, UnexpectedScreen
from po_agent.core.runlog import RunLog
from po_agent.mysys import booker, booking, driver, variation, wait
from po_agent.mysys.guard import ActionGuard

PLN = "pln_10001"
SELECT = "link_select_project"

# Added to a fake page. `list(name, plns)` draws the results; `name` is kept
# on the body as the list on show, and as `chosen` when a pln is picked. The
# window opens on "newest"; Enter runs `searched` instead of the page's own
# search.
LISTS = """
<script>
const body = document.body.dataset, dialog = document.getElementById('picker');
const link = pick;
body.picks = 0; body.draws = 0;
pick = () => { body.picks = Number(body.picks) + 1; body.chosen = body.list; link(); };
const list = (name, plns) => {
  const results = document.getElementById('results');
  if (!results) return;
  body.list = name; body.draws = Number(body.draws) + 1;
  results.innerHTML = plns.map((pln) => `<tr><td onclick="pick()">${pln}</td><td>Fake Builder Homes</td></tr>`).join('');
};
new MutationObserver(() => { if (!body.list) list('newest', %(newest)s); }).observe(dialog, {childList: true});
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Enter' || !dialog.contains(event.target)) return;
  event.stopImmediatePropagation();
  %(searched)s
}, true);
</script>"""


def listing(
    html: str, searched: str, pln: str = PLN, newest: list[str] | None = None
) -> str:
    """The fake page, its newest projects (`newest`) listing `pln` first;
    `PLN` in `searched` is the pln."""
    return html + LISTS % {
        "newest": newest or [pln, "pln_10009", "pln_10002"],
        "searched": searched.replace("PLN", f"'{pln}'"),
    }


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(10_000)
    yield page
    page.close()


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


@pytest.fixture
def short_waits(monkeypatch) -> None:
    booking_waits(monkeypatch)


def body_data(page: Page, name: str) -> str | None:
    return page.locator("body").get_attribute(f"data-{name}")


def selects(guard: ActionGuard) -> list[str]:
    """How each select the guard was asked for ended."""
    return [outcome for action, outcome in guard.history if action == SELECT]


def note_on(page: Page, html: str) -> Locator:
    page.set_content(html)
    return booking.note_window(page, NOTE_ID)


@pytest.mark.parametrize("delay", [300, 2500], ids=["quick", "slow"])
def test_a_new_project_is_picked_from_the_search_s_list_never_the_old_one(
    page, guard, delay
):
    searched = f"setTimeout(() => list('search', [PLN]), {delay});"
    window = note_on(page, listing(link_page(), searched))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "chosen") == "search"
    assert body_data(page, "picks") == "1"
    assert selects(guard) == ["done"]


def test_a_search_list_drawn_again_is_picked_from_once_it_stays(page, guard):
    searched = "for (const ms of [200, 600, 1000]) setTimeout(() => list('search', [PLN]), ms);"
    window = note_on(page, listing(link_page(), searched))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "draws") == "4"  # the newest, then three of the search
    assert body_data(page, "picks") == "1"
    assert selects(guard) == ["done"]


def test_the_old_list_coming_back_late_is_waited_out(page, guard):
    # The window's first load can answer after the search did.
    searched = """list('search', [PLN]);
  setTimeout(() => list('newest', [PLN, 'pln_10009']), 300);
  setTimeout(() => list('search', [PLN]), 2500);"""
    window = note_on(page, listing(link_page(), searched))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "chosen") == "search"
    assert body_data(page, "draws") == "4"


def test_a_longer_pln_the_search_also_finds_does_not_hold_it_up(page, guard):
    # "pln_100012" holds "pln_10001": the search's own list, never picked.
    searched = "setTimeout(() => list('search', ['pln_100012', PLN]), 300);"
    window = note_on(page, listing(link_page(), searched))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "chosen") == "search"
    assert selects(guard) == ["done"]


@pytest.mark.parametrize(
    "old", [[PLN], [PLN, "pln_100012"]], ids=["only-the-project", "every-row-matches"]
)
def test_an_old_list_that_already_matches_is_still_waited_out(page, guard, old):
    # Nothing on it tells it from the search's own list, but that it was there
    # before Enter.
    searched = "setTimeout(() => list('search', [PLN]), 2500);"
    window = note_on(page, listing(link_page(), searched, newest=old))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "chosen") == "search"
    assert body_data(page, "picks") == "1"
    assert selects(guard) == ["done"]


def test_the_old_list_is_never_held_to_one_row_of_the_project(page, guard):
    # Only the search's own list must show the pln exactly once: the old one
    # may be half replaced when it is read.
    searched = "setTimeout(() => list('search', [PLN]), 300);"
    window = note_on(page, listing(link_page(), searched, newest=[PLN, PLN]))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "chosen") == "search"
    assert selects(guard) == ["done"]


def test_a_search_that_finds_nothing_stops_though_the_old_list_had_it(
    page, guard, monkeypatch
):
    shorten_waits(monkeypatch)
    searched = "setTimeout(() => list('search', []), 600);"
    window = note_on(page, listing(link_page(), searched))

    with pytest.raises(UnexpectedScreen, match="^project not listed in Choose Project"):
        booking.link_project(guard, page, window, PLN)

    assert selects(guard) == []
    assert body_data(page, "picks") == "0"


def test_a_list_that_never_narrows_goes_to_the_guard_once_the_wait_is_over(
    page, guard, monkeypatch
):
    # As before: the cell names exactly the pln, whichever list it is in.
    shorten_waits(monkeypatch)
    monkeypatch.setattr(wait, "LINK_TIMEOUT_MS", 1000)
    window = note_on(page, listing(link_page(), ""))

    booking.link_project(guard, page, window, PLN)

    assert body_data(page, "picks") == "1"
    assert selects(guard) == ["done"]


def test_a_select_that_reads_nothing_back_is_never_made_again(page, guard, short_waits):
    html = listing(link_page(), "list('search', [PLN]);")
    window = note_on(page, html + "<script>pick = () => {};</script>")

    with pytest.raises(PartialWrite):
        booking.link_project(guard, page, window, PLN)

    assert selects(guard) == ["done"]


# --- the three clients' own steps ------------------------------------------------------

b1_serve = b1.serve
# Longer than the short waits take to see one list stay in place.
SEARCHED = "setTimeout(() => list('search', [PLN]), 900);"


@pytest.fixture(params=["b1", "summit"])
def w4(request, monkeypatch, short_waits, b1_serve, guard):
    """`w4(searched)` runs the shared booker's W4 on a B1 or a Summit Note."""
    if request.param == "summit":
        for name in ("AGENT", "NOTE_ID", "PLN"):
            monkeypatch.setattr(b1, name, getattr(summit, name))
        proceed = summit.proceed_for(summit.TABLE_COMPANY)
    else:
        proceed = b1.proceed_for_p1()
    page, login = b1_serve(tasks=[])
    plain = b1.note_pool_page

    def run(searched: str) -> tuple[Page, Locator]:
        monkeypatch.setattr(
            b1,
            "note_pool_page",
            lambda *args: listing(plain(*args), searched, b1.PLN),
        )
        note = {"results": [b1.PLN], "linksTo": b1.PLN}
        pool = b1.through_w5(monkeypatch, guard, note=note)
        pool.actions_before.append(0)  # W1's check is behind us
        controls = SimpleNamespace(before_write=lambda note_id, step: None)
        return page, booker._w4(proceed, guard, page, login, controls, None)

    return run


def test_b1_and_summit_link_a_new_project_from_the_search_s_list(w4, guard):
    page, window = w4(SEARCHED)

    assert body_data(page, "chosen") == "search"
    assert body_data(page, "picks") == "1"
    assert body_data(page, "emailed") is None
    assert window.get_by_role("button", name=b1.PLN, exact=True).count() == 1
    assert selects(guard) == ["done"]


@pytest.fixture
def a3(monkeypatch, short_waits, page, guard, tmp_path):
    """`a3(step, searched)` runs Agent 3's V4 (Note A) or V5 (Note B, assigned
    to Benson Hui first). Returns the list the pln was picked from."""
    log = RunLog(RUN_ID, guard, directory=tmp_path)
    controls = SimpleNamespace(before_variation=lambda *args, **kwargs: None)
    proceed = SimpleNamespace(
        pln=PLN,
        request_note_id=NOTE_ID,
        request_assignee=OWNER,
        solve_request_note=False,
    )
    login = ("about:blank", "fake-user", "fake-password")

    def v4(searched: str) -> str | None:
        picked: list[str | None] = []
        plain, count = b1.note_pool_page, driver.log_line_count

        def counted(window: Locator) -> int:  # V4's first read once linked
            picked.append(body_data(page, "chosen"))
            return count(window)

        monkeypatch.setattr(driver, "log_line_count", counted)
        monkeypatch.setattr(
            b1, "note_pool_page", lambda *args: listing(plain(*args), searched)
        )
        pool = b1.through_w5(monkeypatch, guard)
        pool.actions_before.append(0)  # every call is a reload
        variation._solve_note(
            b1.NOTE_ID, proceed, guard, page, login, controls, b1.AGENT, log
        )
        return picked[0]

    def v5(searched: str) -> str | None:
        link_note = held_note_link_page(OWNER).replace("pln_20001", PLN)
        pages = iter([note_page(users=(HOLDER, OWNER)), listing(link_note, searched)])
        monkeypatch.setattr(
            driver, "find_note_again", lambda *args: window_of(page, next(pages))
        )
        variation._note_b(proceed, guard, page, login, controls, HOLDER, log)
        return body_data(page, "chosen")

    return lambda step, searched: (v4 if step == "V4" else v5)(searched)


@pytest.mark.parametrize("step", ["V4", "V5"])
def test_agent_3_links_a_new_project_from_the_search_s_list(a3, guard, step):
    assert a3(step, SEARCHED) == "search"
    assert selects(guard) == ["done"]


# --- the alert names what failed (decisions, 16 Dec 2026) --------------------------------

# The list is drawn again as the pointer moves onto it for the click, so the
# click meets a cell that is gone: it raises and presses nothing.
GONE_BY_THE_CLICK = """list('search', [PLN]);
  document.addEventListener('mousemove', (moved) => { if (moved.target.closest('#results tr')) list('search', [PLN]); }, true);"""


def test_the_w4_alert_names_the_click_that_failed(w4, guard):
    with pytest.raises(PartialWrite) as caught:
        w4(GONE_BY_THE_CLICK)

    assert selects(guard) == ["failed"]
    assert str(caught.value) == (
        "Note not linked and solved (action=link_select_project, step=W4, "
        f"note_id={b1.NOTE_ID}, reason=GUARD_ACTION_FAILED)"
    )


@pytest.mark.parametrize("step", ["V4", "V5"])
def test_agent_3_s_alert_names_the_click_that_failed(a3, guard, step):
    with pytest.raises(PartialWrite) as caught:
        a3(step, GONE_BY_THE_CLICK)

    assert selects(guard) == ["failed"]
    note_id = b1.NOTE_ID if step == "V4" else NOTE_ID
    assert str(caught.value) == (
        "Variation job not finished (action=link_select_project, "
        f"step={step}, note_id={note_id}, reason=GUARD_ACTION_FAILED)"
    )


@pytest.fixture
def link_fails(monkeypatch) -> None:
    """Linking raises an error that isn't ours, whose message quotes a page."""

    def fail(*args: object, **kwargs: object) -> None:
        raise RuntimeError("1 Sample Close Sampleville")

    monkeypatch.setattr(booking, "link_project", fail)


def test_w4_names_an_error_from_elsewhere_by_its_type_only(w4, link_fails):
    with pytest.raises(PartialWrite) as caught:
        w4(SEARCHED)

    assert caught.value.reason == "RuntimeError"
    assert "Sample" not in str(caught.value)


def test_agent_3_names_an_error_from_elsewhere_by_its_type_only(a3, link_fails):
    with pytest.raises(PartialWrite) as caught:
        a3("V4", SEARCHED)

    assert caught.value.reason == "RuntimeError"
    assert "Sample" not in str(caught.value)
