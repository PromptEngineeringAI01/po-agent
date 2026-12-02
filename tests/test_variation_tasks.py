"""The Tasks read for Agent 3 (task 10.6; SPEC.md -> Agent 3, Decision
checks, V1, V2; screen-map row 35): every top-level task as `project_tasks`
reads it, plus its Owner, whether its header shows a Variation button, and
its Variation sub-rows (task number, Lodged By, Task Creator).

Pure functions on fake rows, in the shape `driver.task_rows` returns (a
row's cells as text, a cell's lines as its innerText shows them), built
from V.0's screens: a top-level header `(tsk_<n>) | <name>` plus its
buttons; a details row Lodged By, Task Creator, Create, Office, Stage,
Owner, Turn Around Time, Days to Complete, Due Date, (test site only:
Price,) Status; a Variation sub-row `(tsk_<n> Variation)` with its own
details row, under its task. Values are fake.
"""

import time
from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page
from pydantic import ValidationError

from po_agent.core.errors import UnexpectedScreen
from po_agent.core.models import ProjectTask, TaskWithVariations, VariationSubRow
from po_agent.mysys import booking, driver, tasks, wait

RESIDENTIAL = "Residential Analysis"
SITE_CLASS = "Site Classification & Footing Details"
ADMIN = "Fake Admin"
CREATOR = "Fake Creator"


def live_details(lodged_by: str, creator: str, owner: str, status: str) -> list[str]:
    """A live details row: 10 cells, no Price (row 35)."""
    return [
        lodged_by,
        creator,
        "30 Nov 2026",
        "Fake Office Pty Ltd",
        "Under Analysis",
        owner,
        "3 Days",
        "1 Days",
        "03 Dec 2026",
        status,
    ]


def priced_details(lodged_by: str, creator: str, owner: str, status: str) -> list[str]:
    """A test-site details row: 11 cells, Price between Due Date and Status
    (row 35; V.0's test-site capture)."""
    return [
        lodged_by,
        creator,
        "11 Nov 2026",
        "Fake Office Pty Ltd",
        "---",
        owner,
        "5 Days",
        "0 Days",
        "11 Nov 2026 (Estimated)",
        "$235.00",
        status,
    ]


SPACER = [""]

# One live Summit project as V.0 read it: Residential Analysis with an open
# Variation (status Variation, no Variation button), Site Classification
# finished with a certified Variation (Variation button back), and a third
# task with two Variations.
LIVE_ROWS = [
    [f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold"],
    live_details("---", CREATOR, "Benson Hui", "Variation"),
    ["↳\nVariation\n(tsk_200101 Variation)\nCancel\nUnassign\nHold"],
    live_details(ADMIN, CREATOR, "Benson Hui", "Under Analysis"),
    SPACER,
    [f"(tsk_200002) | {SITE_CLASS}\nVariation\nUnassign"],
    live_details("---", CREATOR, "Punit Kerai", "Certification Passed"),
    ["↳\nVariation\n(tsk_200102 Variation)\nUnassign"],
    live_details(ADMIN, CREATOR, "Punit Kerai", "Certification Passed"),
    SPACER,
    ["(tsk_200003) | Energy Efficiency\nVariation\nUnassign"],
    live_details("---", "Fake Creator B", "Fake Owner", "Certification Passed"),
    ["↳ Variation (tsk_200103 Variation) Unassign"],
    live_details(
        "Agent 3 (Summit Variations)", "Fake Creator B", "---", "Certification Passed"
    ),
    ["↳ Variation (tsk_200104 Variation) Cancel Unassign Hold"],
    live_details(ADMIN, "Fake Creator B", "Fake Owner", "Under Analysis"),
    SPACER,
]


def sub(task_no: str, lodged_by: str, creator: str) -> VariationSubRow:
    return VariationSubRow(task_no=task_no, lodged_by=lodged_by, task_creator=creator)


def test_every_top_level_task_is_read_with_its_owner_button_and_variations():
    assert tasks.tasks_with_variations(LIVE_ROWS) == (
        TaskWithVariations(
            task_no="tsk_200001",
            name=RESIDENTIAL,
            status="Variation",
            task_creator=CREATOR,
            owner="Benson Hui",
            variation_button=False,
            variations=(sub("tsk_200101", ADMIN, CREATOR),),
        ),
        TaskWithVariations(
            task_no="tsk_200002",
            name=SITE_CLASS,
            status="Certification Passed",
            task_creator=CREATOR,
            owner="Punit Kerai",
            variation_button=True,
            variations=(sub("tsk_200102", ADMIN, CREATOR),),
        ),
        TaskWithVariations(
            task_no="tsk_200003",
            name="Energy Efficiency",
            status="Certification Passed",
            task_creator="Fake Creator B",
            owner="Fake Owner",
            variation_button=True,
            variations=(
                sub("tsk_200103", "Agent 3 (Summit Variations)", "Fake Creator B"),
                sub("tsk_200104", ADMIN, "Fake Creator B"),
            ),
        ),
    )


def test_variation_sub_rows_are_never_read_as_top_level_tasks():
    # Both reads: B1's and Summit's `project_tasks` and Agent 3's.
    top_level = ["tsk_200001", "tsk_200002", "tsk_200003"]

    assert [t.task_no for t in tasks.project_tasks(LIVE_ROWS)] == top_level
    assert [t.task_no for t in tasks.tasks_with_variations(LIVE_ROWS)] == top_level


def test_the_owner_is_the_same_column_with_the_test_sites_price_column():
    # The test site has a Price column before Status; live has none. The
    # read must not depend on it.
    rows = [
        [f"(tsk_200002) | {SITE_CLASS}Variation"],  # test site: run-on button
        priced_details("---", "---", "Lalji Valani", "Certification Passed"),
        [f"(tsk_200001) | {RESIDENTIAL}\nVariation"],
        priced_details("---", CREATOR, "Benson Hui", "Certification Passed"),
    ]

    found = tasks.tasks_with_variations(rows)

    assert [(t.owner, t.status) for t in found] == [
        ("Lalji Valani", "Certification Passed"),
        ("Benson Hui", "Certification Passed"),
    ]


@pytest.mark.parametrize(
    "details",
    [
        pytest.param(
            ["---", CREATOR, "30 Nov 2026", "Fake Office Pty Ltd", "Under Analysis",
             "3 Days", "1 Days", "03 Dec 2026", "Certification Passed"],
            id="9-cells",
        ),
        pytest.param(
            ["---", CREATOR, "30 Nov 2026", "Fake Office Pty Ltd", "Under Analysis",
             "Punit Kerai", "3 Days", "1 Days", "03 Dec 2026", "$0.00", "X",
             "Certification Passed"],
            id="12-cells",
        ),
    ],
)  # fmt: skip
def test_a_details_row_of_another_column_count_leaves_the_owner_unknown(details):
    # Only the live (10) and test-site (11) layouts are mapped: in another
    # one the sixth cell may not be the Owner, so the Owner reads as empty
    # (unknown) rather than as another column.
    rows = [[f"(tsk_200002) | {SITE_CLASS}\nVariation\nUnassign"], details]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.owner == ""
    assert found.task_creator == CREATOR
    assert found.status == "Certification Passed"


@pytest.mark.parametrize(
    ("header", "shown"),
    [
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nVariation\nUnassign", True, id="finished"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nUnassign\nVariation", True, id="any-line"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold", False, id="open"
        ),
        pytest.param(f"(tsk_200001) | {RESIDENTIAL}", False, id="no-buttons"),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nVariation Unassign",
            True,
            id="one-container-line",
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nVariationUnassign", True, id="glued-line"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}VariationUnassign", True, id="run-on"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL} Variation Unassign", True, id="spaced-on"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}CancelUnassignHold", False, id="run-on-open"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nVariation\nResolve", True, id="other-line"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nVariations", False, id="longer-word"
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nResolve Variation", False, id="mixed-line"
        ),
    ],
)
def test_the_variation_button_is_read_as_the_guard_reads_the_header(header, shown):
    # The guard's `open_variation_form` rule (decisions, 1 Dec 2026, Agent 3
    # guard): the header, whitespace collapsed, less its buttons' texts at
    # the end, is the task. How innerText lays the buttons out (own lines,
    # one line, run on to the name) is not mapped, so every layout of the
    # mapped labels reads the same. A line holding anything else is not read
    # as buttons (the task then has no button: NO_VARIATION_BUTTON, safe).
    rows = [
        [header],
        live_details("---", CREATOR, "Benson Hui", "Certification Passed"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.name == RESIDENTIAL
    assert found.variation_button is shown


def test_an_unmapped_label_at_the_end_stays_in_the_name():
    # As the guard: the name is not a target, so TASK_NOT_FOUND (safe).
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}VariationResolve"],
        live_details("---", CREATOR, "Benson Hui", "Certification Passed"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.name == f"{RESIDENTIAL}VariationResolve"
    assert found.variation_button is False


def test_b1s_read_keeps_its_own_name_rule():
    # Must never 8: B1's and Summit's `project_tasks` are unchanged; only
    # Agent 3's read strips Variation and Unassign run on to the name.
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}VariationUnassign"],
        live_details("---", CREATOR, "Benson Hui", "Certification Passed"),
    ]

    assert tasks.project_tasks(rows)[0].name == f"{RESIDENTIAL}VariationUnassign"
    assert tasks.tasks_with_variations(rows)[0].name == RESIDENTIAL


def test_a_row_holding_a_variation_number_inside_its_text_is_not_a_sub_row():
    # task_rows reads every table row in the window, the Notes table below
    # the Tasks table too (row 34): a sub-row's first cell starts with its
    # number (after the arrow and the badge), as the guard's VARIATION_SUBROW.
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold"],
        live_details("---", CREATOR, "Benson Hui", "Variation"),
        ["↳\nVariation\n(tsk_200101 Variation)\nCancel\nUnassign\nHold"],
        live_details(ADMIN, CREATOR, "Benson Hui", "Under Analysis"),
        ["Fake note about (tsk_200105 Variation)", "01 Dec 2026", "Resolve"],
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.variations == (sub("tsk_200101", ADMIN, CREATOR),)


def test_a_sub_rows_details_of_another_column_count_are_unknown():
    # As the Owner: Lodged By and Task Creator by position only in the two
    # mapped layouts. V2 then fails (ACCURACY_BREACH), never passes.
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold"],
        live_details("---", CREATOR, "Benson Hui", "Variation"),
        ["↳\nVariation\n(tsk_200101 Variation)\nCancel\nUnassign\nHold"],
        ["", ADMIN, CREATOR, "30 Nov 2026", "Fake Office Pty Ltd", "Under Analysis",
         "Benson Hui", "3 Days", "1 Days", "03 Dec 2026", "$0.00", "Under Analysis"],
    ]  # fmt: skip

    (found,) = tasks.tasks_with_variations(rows)

    assert found.variations == (sub("tsk_200101", "", ""),)


def test_a_sub_rows_variation_badge_is_not_its_tasks_button():
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold"],
        live_details("---", CREATOR, "Benson Hui", "Variation"),
        ["↳\nVariation\n(tsk_200101 Variation)\nCancel\nUnassign\nHold"],
        live_details(ADMIN, CREATOR, "Benson Hui", "Under Analysis"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.variation_button is False


@pytest.mark.parametrize("rows", [[], [SPACER], [["Fake text with no task"]]])
def test_a_table_with_no_task_header_reads_as_no_task(rows):
    # The settled read reads the table before its rows render (row 10):
    # no task, not an error (task 10.9; found while building it).
    assert tasks.tasks_with_variations(rows) == ()


def test_a_task_with_no_variations_has_none():
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}\nVariation\nUnassign"],
        live_details("---", CREATOR, "Benson Hui", "Certification Passed"),
        SPACER,
        [f"(tsk_200002) | {SITE_CLASS}\nVariation\nUnassign"],
        live_details("---", CREATOR, "Punit Kerai", "Certification Passed"),
        ["↳\nVariation\n(tsk_200102 Variation)\nUnassign"],
        live_details(ADMIN, CREATOR, "Punit Kerai", "Certification Passed"),
    ]

    first, second = tasks.tasks_with_variations(rows)

    assert first.variations == ()
    assert second.variations == (sub("tsk_200102", ADMIN, CREATOR),)


def test_a_sub_row_without_its_details_row_keeps_it_unknown():
    # V2 then finds neither Lodged By Agent 3 nor the Task Creator as read:
    # ACCURACY_BREACH, never a pass.
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold"],
        live_details("---", CREATOR, "Benson Hui", "Variation"),
        ["↳\nVariation\n(tsk_200101 Variation)\nCancel\nUnassign\nHold"],
        SPACER,
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.variations == (sub("tsk_200101", "", ""),)


def test_a_task_header_without_its_details_row_keeps_owner_unknown():
    rows = [
        [f"(tsk_200002) | {SITE_CLASS}\nVariation\nUnassign"],
        ["↳\nVariation\n(tsk_200102 Variation)\nUnassign"],
        live_details(ADMIN, CREATOR, "Punit Kerai", "Certification Passed"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert (found.owner, found.task_creator, found.status) == ("", "", "")
    assert found.variation_button is True
    assert found.variations == (sub("tsk_200102", ADMIN, CREATOR),)


def test_a_sub_row_task_number_must_be_a_task_number():
    with pytest.raises(ValidationError):
        sub("200101", ADMIN, CREATOR)


# Fake pages: the Tasks table's markup as V.0 saw it (screen-map row 35),
# read through `driver.task_rows` (innerText, cells split on tabs) and then
# `tasks_with_variations`. `browser` is tests/conftest.py's.


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(2000)
    yield page
    page.close()


def details_html(cells: list[str]) -> str:
    return "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def buttons_html(*labels: str) -> str:
    return "".join(f"<button>{label}</button>" for label in labels)


# Live (accessibility tree): a header cell holds generic "(tsk_N)", generic
# "| <name>", then its buttons; a sub-row's cell the arrow, a "Variation"
# badge (not a button), generic "(tsk_N Variation)", then its buttons. How
# the buttons are wrapped is not mapped: one block of buttons here. Below
# the Tasks table, the Notes table (row 34).
LIVE_PAGE = f"""
<div id="window"><table><tbody>
<tr><td><div><span>(tsk_200001)</span> <span>| {RESIDENTIAL}</span>
  <div>{buttons_html("Cancel", "Unassign", "Hold")}</div></div></td></tr>
{details_html(live_details("---", CREATOR, "Benson Hui", "Variation"))}
<tr><td><div><span>↳</span> <span class="badge">Variation</span>
  <span>(tsk_200101 Variation)</span>
  <div>{buttons_html("Cancel", "Unassign", "Hold")}</div></div></td></tr>
{details_html(live_details(ADMIN, CREATOR, "Benson Hui", "Under Analysis"))}
<tr><td></td></tr>
<tr><td><div><span>(tsk_200002)</span> <span>| {SITE_CLASS}</span>
  <div>{buttons_html("Variation", "Unassign")}</div></div></td></tr>
{details_html(live_details("---", CREATOR, "Punit Kerai", "Certification Passed"))}
</tbody></table>
<table><tbody>
<tr><td>Fake note (tsk_200109 Variation)</td><td>01 Dec 2026</td>
  <td><button>Resolve</button></td></tr>
</tbody></table></div>"""

# The test site (V.0 capture): the header text in one element, its button
# beside it in the same block, a Price cell before Status.
TEST_SITE_PAGE = f"""
<div id="window"><table><tbody>
<tr><td><div><span>(tsk_200002) | {SITE_CLASS}</span>
{buttons_html("Variation")}</div></td></tr>
{details_html(priced_details("---", "---", "Lalji Valani", "Certification Passed"))}
<tr><td></td></tr>
<tr><td><div><span>(tsk_200001) | {RESIDENTIAL}</span>
{buttons_html("Cancel", "Hold")}</div></td></tr>
{details_html(priced_details("---", CREATOR, "Benson Hui", "Under Analysis"))}
</tbody></table></div>"""


def test_a_live_shaped_page_reads_owner_button_and_sub_rows(page):
    page.set_content(LIVE_PAGE)

    found = tasks.tasks_with_variations(driver.task_rows(page.locator("#window")))

    assert found == (
        TaskWithVariations(
            task_no="tsk_200001",
            name=RESIDENTIAL,
            status="Variation",
            task_creator=CREATOR,
            owner="Benson Hui",
            variation_button=False,
            variations=(sub("tsk_200101", ADMIN, CREATOR),),
        ),
        TaskWithVariations(
            task_no="tsk_200002",
            name=SITE_CLASS,
            status="Certification Passed",
            task_creator=CREATOR,
            owner="Punit Kerai",
            variation_button=True,
            variations=(),
        ),
    )


def test_a_test_site_shaped_page_reads_the_same_columns(page):
    page.set_content(TEST_SITE_PAGE)

    found = tasks.tasks_with_variations(driver.task_rows(page.locator("#window")))

    assert [
        (t.task_no, t.name, t.owner, t.variation_button, t.status) for t in found
    ] == [
        ("tsk_200002", SITE_CLASS, "Lalji Valani", True, "Certification Passed"),
        ("tsk_200001", RESIDENTIAL, "Benson Hui", False, "Under Analysis"),
    ]


# --- the peek's settled read for Agent 3 (task 10.9) --------------------------------
# The project window's Tasks table settles on Agent 3's target tasks against
# the "-- Select Task --" select's `(tsk_<n>) [<task>]` options (row 35),
# not on Compaction Test: a Summit project with none would wait the full
# 15 s (10.6 carry-over). Every task and Agent 3's read come from the same
# rows.

TARGETS = (SITE_CLASS, RESIDENTIAL)


def variation_project_page(*, options: tuple[str, ...], rows: str, late_ms: int) -> str:
    """A project window (row 07: its heading and Create New Task) whose task
    rows render `late_ms` after it shows; its select lists `options` as row
    35 shows them."""
    choices = "".join(f"<option>{option}</option>" for option in options)
    return f"""
<div><div>
  <h3>pln_10001 Fake Company Lot 1 Fake Street</h3>
  <select><option selected>-- Select Task --</option>{choices}</select>
  <button>Create New Task</button>
  <table><tbody id="tasks"></tbody></table>
</div><div><span title="Close">close</span></div></div>
<script>setTimeout(() => {{
  document.getElementById('tasks').innerHTML = `{rows}`;
}}, {late_ms});</script>"""


RESIDENTIAL_ROWS = f"""
<tr><td><div><span>(tsk_200001)</span> <span>| {RESIDENTIAL}</span>
  <div>{buttons_html("Variation", "Unassign")}</div></div></td></tr>
{details_html(live_details("---", CREATOR, "Benson Hui", "Certification Passed"))}
<tr><td><div><span>↳</span> <span class="badge">Variation</span>
  <span>(tsk_200101 Variation)</span>
  <div>{buttons_html("Unassign")}</div></div></td></tr>
{details_html(live_details(ADMIN, CREATOR, "Benson Hui", "Certification Passed"))}"""


def test_a_project_without_compaction_test_settles_on_its_target_tasks(
    page, monkeypatch
):
    monkeypatch.setattr(wait, "LOAD_TIMEOUT_MS", 8000)
    page.set_content(
        variation_project_page(
            options=(
                f"(tsk_200001) [{RESIDENTIAL}]",
                f"↳ (tsk_200101 Variation) [{RESIDENTIAL}]",
            ),
            rows=RESIDENTIAL_ROWS,
            late_ms=300,
        )
    )
    window = booking.project_window(page, "pln_10001")
    started = time.monotonic()

    every, agent_3 = driver.settled_variation_tasks(window, TARGETS)

    assert time.monotonic() - started < 4  # well inside the 8 s wait
    assert every == (
        ProjectTask(
            task_no="tsk_200001",
            name=RESIDENTIAL,
            status="Certification Passed",
            task_creator=CREATOR,
        ),
    )
    assert agent_3 == (
        TaskWithVariations(
            task_no="tsk_200001",
            name=RESIDENTIAL,
            status="Certification Passed",
            task_creator=CREATOR,
            owner="Benson Hui",
            variation_button=True,
            variations=(sub("tsk_200101", ADMIN, CREATOR),),
        ),
    )


@pytest.mark.usefixtures("short_waits")
def test_a_target_task_the_select_lists_but_the_table_never_shows_is_unexpected(
    page,
):
    page.set_content(
        variation_project_page(
            options=(f"(tsk_200001) [{RESIDENTIAL}]", f"(tsk_200002) [{SITE_CLASS}]"),
            rows=RESIDENTIAL_ROWS,
            late_ms=100,
        )
    )
    window = booking.project_window(page, "pln_10001")

    with pytest.raises(UnexpectedScreen):
        driver.settled_variation_tasks(window, TARGETS)
