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

import pytest
from pydantic import ValidationError

from po_agent.core.models import TaskWithVariations, VariationSubRow
from po_agent.mysys import tasks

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
            False,
            id="not-own-line",
        ),
        pytest.param(
            f"(tsk_200001) | {RESIDENTIAL}\nVariations", False, id="longer-word"
        ),
    ],
)
def test_the_variation_button_is_a_header_line_exactly_variation(header, shown):
    rows = [
        [header],
        live_details("---", CREATOR, "Benson Hui", "Certification Passed"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.name == RESIDENTIAL
    assert found.variation_button is shown


def test_a_run_on_variation_button_is_not_read_as_a_button():
    # Never read as the target task with a button: the name keeps it, so the
    # task is not found (TASK_NOT_FOUND, safe), as B1's read keeps it.
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}Variation"],
        live_details("---", CREATOR, "Benson Hui", "Certification Passed"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.name == f"{RESIDENTIAL}Variation"
    assert found.variation_button is False


def test_a_sub_rows_variation_badge_is_not_its_tasks_button():
    rows = [
        [f"(tsk_200001) | {RESIDENTIAL}\nCancel\nUnassign\nHold"],
        live_details("---", CREATOR, "Benson Hui", "Variation"),
        ["↳\nVariation\n(tsk_200101 Variation)\nCancel\nUnassign\nHold"],
        live_details(ADMIN, CREATOR, "Benson Hui", "Under Analysis"),
    ]

    (found,) = tasks.tasks_with_variations(rows)

    assert found.variation_button is False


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
