"""The project's Tasks table as MySys shows it (screen-map rows 07, 10,
35): shared parsing for every client, no browser code (task 9.2, moved from
`b1/reader_rules.py`). Cell text is untrusted: it never goes into an error.
"""

import re
from collections.abc import Iterator, Mapping, Sequence

from po_agent.core.errors import PartialWrite, UnexpectedScreen
from po_agent.core.models import (
    COMPACTION_TEST,
    ProjectTask,
    TaskWithVariations,
    VariationSubRow,
)

# A task's header cell: "(tsk_200001) | Compaction Test", then the row's
# buttons. The name is the rest of the first line, with the mapped buttons
# that inner text can run on without a break stripped from its end. Buttons
# on lines of their own, of any label (live shows more than the test site),
# stay out of it (Joey, 25 Nov 2026).
_TASK_HEADER = re.compile(r"\((tsk_[0-9]+)\) \| (.*)")
_RUN_ON_BUTTONS = re.compile(r"(?:\s*(?:Undo Cancellation|Cancel|Un-Hold|Hold))*\s*$")
CANCELLED = "Cancelled"

# A Variation sub-row's header cell (row 35): a "Variation" badge, then
# "(tsk_200101 Variation)" (number and word in one pair of brackets, no
# bar), then its own buttons. It never matches `_TASK_HEADER`.
_VARIATION_HEADER = re.compile(r"\((tsk_[0-9]+) Variation\)")
VARIATION_BUTTON = "Variation"
# The details row's Owner is its sixth cell in both mapped layouts: live,
# 10 cells, and the test site, 11 (a Price cell between Due Date and
# Status). Any other count leaves the Owner unknown (row 35).
_OWNER_CELL = 5
_MAPPED_DETAILS_CELLS = (10, 11)


def _headers(rows: Sequence[Sequence[str]]) -> Iterator[tuple[int, str, str]]:
    """(row index, task number, name) of every task header row."""
    for index, cells in enumerate(rows):
        match = _TASK_HEADER.match(cells[0].strip()) if cells else None
        if match is not None:
            yield index, match.group(1), _RUN_ON_BUTTONS.sub("", match.group(2))


def _details(rows: Sequence[Sequence[str]], index: int) -> Sequence[str] | None:
    """The details row below the header at `index`, None if there is none."""
    if index + 1 >= len(rows) or len(rows[index + 1]) < 2:
        return None
    return rows[index + 1]


def project_tasks(rows: Sequence[Sequence[str]]) -> tuple[ProjectTask, ...]:
    """Every task in table order (task 9.8): each header row's number and
    name, and the details row right below it, whose second cell is the Task
    Creator and last the Status (row 07). A Compaction Test header without a
    details row is UnexpectedScreen; another task's keeps an empty
    (unknown) status and Task Creator, as B1 never stopped on one."""
    found = []
    for index, task_no, name in _headers(rows):
        details = _details(rows, index)
        if details is None and name == COMPACTION_TEST:
            raise UnexpectedScreen("task row not recognised")
        found.append(
            ProjectTask(
                task_no=task_no,
                name=name,
                status=details[-1].strip() if details else "",
                task_creator=details[1].strip() if details else "",
            )
        )
    return tuple(found)


def tasks_with_variations(
    rows: Sequence[Sequence[str]],
) -> tuple[TaskWithVariations, ...]:
    """Every top-level task as `project_tasks` reads it (task 10.6), plus
    its details row's Owner, whether its header shows a Variation button (a
    header line after the first that is exactly "Variation"; one run on to
    the name stays in the name, as there), and the Variation sub-rows below
    it up to the next top-level header, each with its details row's Lodged
    By and Task Creator. A sub-row is never a top-level task."""
    starts = [index for index, _, _ in _headers(rows)]
    ends = [*starts[1:], len(rows)]
    return tuple(
        TaskWithVariations(
            **task.model_dump(),
            owner=_owner(_details(rows, start)),
            variation_button=_variation_button(rows[start][0]),
            variations=_sub_rows(rows, range(start + 1, end)),
        )
        for task, start, end in zip(project_tasks(rows), starts, ends, strict=True)
    )


def _owner(details: Sequence[str] | None) -> str:
    """The Owner cell, empty (unknown) unless the row has a mapped layout."""
    if details is None or len(details) not in _MAPPED_DETAILS_CELLS:
        return ""
    return details[_OWNER_CELL].strip()


def _variation_button(header: str) -> bool:
    """Whether a header cell shows the Variation button on a line of its own."""
    return any(
        line.strip() == VARIATION_BUTTON for line in header.strip().splitlines()[1:]
    )


def _sub_rows(
    rows: Sequence[Sequence[str]], indices: range
) -> tuple[VariationSubRow, ...]:
    """The Variation sub-rows among `indices`, in table order; a missing
    details row leaves Lodged By and Task Creator empty (unknown)."""
    found = []
    for index in indices:
        match = _VARIATION_HEADER.search(rows[index][0]) if rows[index] else None
        if match is None:
            continue
        details = _details(rows, index)
        found.append(
            VariationSubRow(
                task_no=match.group(1),
                lodged_by=details[0].strip() if details else "",
                task_creator=details[1].strip() if details else "",
            )
        )
    return tuple(found)


def compaction_tasks(rows: Sequence[Sequence[str]]) -> dict[str, str]:
    """Task number -> Status cell for every Compaction Test header row: the
    same headers as `project_tasks`, filtered. Only their details rows are
    needed; one missing is PartialWrite (W2 and W3 read it after Submit,
    W3 once, with no retry)."""
    tasks = {}
    for index, task_no, name in _headers(rows):
        if name != COMPACTION_TEST:
            continue
        details = _details(rows, index)
        if details is None:
            raise PartialWrite("task row not recognised", reason="TASK_ROW")
        tasks[task_no] = details[-1].strip()
    return tasks


def live_tasks(tasks: Mapping[str, str]) -> list[str]:
    """Compaction Test tasks that aren't Cancelled (test site, row 07)."""
    return [task for task, status in tasks.items() if status != CANCELLED]


def new_task(before: set[str], after: Mapping[str, str]) -> str:
    """Step 6 read-back: exactly one Compaction Test task not seen before."""
    new = [task for task in after if task not in before]
    if len(new) != 1:
        raise PartialWrite("new task not found", reason="NO_NEW_TASK")
    return new[0]
