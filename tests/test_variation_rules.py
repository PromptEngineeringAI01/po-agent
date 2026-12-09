"""Agent 3's Variation rules that need no page (task 10.10 review; SPEC.md
-> Agent 3: The take and the writes, V1).

- V1's recheck: the target task read again exactly as the peek read it
  (its Owner, Variation button and sub-rows too) and still the only task
  of its name not Cancelled, every status read; else WriteNotStarted.
- A job with no target task never reaches V4 or V5: WriteNotStarted before
  anything is pressed.

Every value is fake but the staff names SPEC lets us commit.
"""

from dataclasses import dataclass, field
from typing import Any

import pytest

from po_agent.core.errors import WriteNotStarted
from po_agent.core.models import TaskWithVariations, VariationSubRow
from po_agent.mysys import variation

RESIDENTIAL = "Residential Analysis"
OLDER = VariationSubRow(
    task_no="tsk_300102", lodged_by="Fake Admin", task_creator="Fake Creator"
)


def task(**changed: Any) -> TaskWithVariations:
    """The target task as the peek read it, with `changed` fields."""
    values: dict[str, Any] = {
        "task_no": "tsk_300002",
        "name": RESIDENTIAL,
        "status": "Finished",
        "task_creator": "Fake Creator",
        "owner": "Punit Kerai",
        "variation_button": True,
        "variations": (OLDER,),
    }
    return TaskWithVariations(**{**values, **changed})


def other(**changed: Any) -> TaskWithVariations:
    """Another task on the project, Site Classification by default."""
    values: dict[str, Any] = {
        "task_no": "tsk_300001",
        "name": "Site Classification & Footing Details",
        "status": "Finished",
        "task_creator": "Fake Creator",
        "owner": "Punit Kerai",
        "variation_button": True,
        "variations": (),
    }
    return TaskWithVariations(**{**values, **changed})


def test_the_recheck_passes_when_the_project_reads_as_the_peek_read_it():
    variation.recheck((other(), task()), task())


@pytest.mark.parametrize(
    "again",
    [
        task(owner="Benson Hui"),
        task(owner=""),
        task(variation_button=False),
        task(status="Variation"),
        task(variations=()),
        task(
            variations=(
                OLDER,
                VariationSubRow(
                    task_no="tsk_400001",
                    lodged_by="Fake Admin",
                    task_creator="Fake Creator",
                ),
            )
        ),
    ],
    ids=["owner", "owner_unread", "button", "status", "sub_row_gone", "sub_row_new"],
)
def test_the_target_task_read_differently_is_write_not_started(again):
    with pytest.raises(WriteNotStarted) as stopped:
        variation.recheck((other(), again), task())
    assert stopped.value.field == "task"


@pytest.mark.parametrize(
    "tasks",
    [
        (other(), task(), other(task_no="tsk_300003", name=RESIDENTIAL)),
        (other(), task(), other(task_no="tsk_300003", name=RESIDENTIAL, status="")),
        (other(),),
        (other(), task(), task()),
    ],
    ids=["second_live_same_name", "same_name_status_unread", "gone", "twice"],
)
def test_the_task_not_the_only_live_one_of_its_name_is_write_not_started(tasks):
    with pytest.raises(WriteNotStarted):
        variation.recheck(tasks, task())


def test_a_cancelled_task_of_the_same_name_is_allowed():
    cancelled = other(task_no="tsk_300003", name=RESIDENTIAL, status="Cancelled")
    variation.recheck((other(), task(), cancelled), task())


@dataclass
class NoTargets:
    """A JobProceed whose targets are empty (only the field book() reads
    before it stops)."""

    targets: tuple[Any, ...] = field(default=())


def test_a_job_with_no_target_task_is_write_not_started_before_anything():
    touched: list[str] = []

    class Untouchable:
        def __getattr__(self, name: str) -> Any:
            touched.append(name)
            raise AssertionError(f"used before the stop: {name}")

    nothing: Any = Untouchable()
    with pytest.raises(WriteNotStarted) as stopped:
        variation.book(
            NoTargets(),  # type: ignore[arg-type]
            guard=nothing,
            page=nothing,
            login=("", "", ""),
            controls=nothing,
            agent="Agent 3 (Summit Variations)",
            request_assignee="Benson Hui",
            project_rule=nothing,
            state=variation.VariationState(),
            log=nothing,
        )
    assert stopped.value.field == "targets"
    assert touched == []


# --- Note B's V5, checked before V1 (decisions, 9 Dec 2026) -----------------

SITE = "Site Classification & Footing Details"
POOL = "Site Works Allocation Pool"


@dataclass
class Target:
    task: TaskWithVariations
    stage_owner: str
    keep_stage_owner: bool = False


@dataclass
class Job:
    """A JobProceed with only the fields book() reads before V1."""

    targets: tuple[Any, ...]
    request_assignee: str
    solve_request_note: bool = False


def _site(owner: str) -> TaskWithVariations:
    return other(name=SITE, owner=owner)


@pytest.mark.parametrize(
    "job",
    [
        # Cases a and b: the client file's user only.
        Job((Target(task(), "Benson Hui"),), "Fake Engineer"),
        # Residential Analysis's own Owner, even as its stage owner.
        Job((Target(task(owner="Fake Engineer"), "Fake Engineer"),), "Fake Engineer"),
        # Note B Solved only in case c, Site Classification alone.
        Job((Target(task(), "Benson Hui"),), "Benson Hui", True),
        Job(
            (Target(_site("Punit Kerai"), "Punit Kerai"), Target(task(), "Benson Hui")),
            "Benson Hui",
            True,
        ),
        # Case c's Note B is never assigned: to its Owner, a pool, or the user.
        Job((Target(_site("Punit Kerai"), "Punit Kerai"),), "Benson Hui"),
        Job((Target(_site("Punit Kerai"), "Punit Kerai"),), "Punit Kerai"),
        Job((Target(_site(POOL), POOL, True),), "Benson Hui"),
        # Two targets: only the client file's user.
        Job(
            (Target(_site("Punit Kerai"), "Punit Kerai"), Target(task(), "Benson Hui")),
            "Punit Kerai",
        ),
    ],
)
def test_a_note_b_assignee_not_known_is_write_not_started_before_anything(job):
    touched: list[str] = []

    class Untouchable:
        def __getattr__(self, name: str) -> Any:
            touched.append(name)
            raise AssertionError(f"used before the stop: {name}")

    nothing: Any = Untouchable()
    with pytest.raises(WriteNotStarted) as stopped:
        variation.book(
            job,  # type: ignore[arg-type]
            guard=nothing,
            page=nothing,
            login=("", "", ""),
            controls=nothing,
            agent="Agent 3 (Summit Variations)",
            request_assignee="Benson Hui",
            project_rule=nothing,
            state=variation.VariationState(),
            log=nothing,
        )
    assert stopped.value.field == "assignee"
    assert touched == []
