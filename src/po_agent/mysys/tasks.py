"""The project's Tasks table as MySys shows it (screen-map rows 07, 10,
35): shared parsing for every client, no browser code (task 9.2, moved from
`b1/reader_rules.py`). Cell text is untrusted: it never goes into an error.
"""

import re
from collections.abc import Iterator, Mapping, Sequence

from po_agent.core.errors import PartialWrite, UnexpectedScreen
from po_agent.core.models import (
    COMPACTION_TEST,
    CreatorRow,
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

# A Variation sub-row's header cell (row 35), whitespace collapsed: the
# arrow, a "Variation" badge, then "(tsk_200101 Variation)" (number and word
# in one pair of brackets, no bar), then its own buttons. It never matches
# `_TASK_HEADER`; anchored at the start as the guard's VARIATION_SUBROW, so
# a Notes table row (row 34, also read by `task_rows`) holding such a number
# in its text is not one.
_VARIATION_HEADER = re.compile(r"(?:↳ ?)?(?:Variation )?\((tsk_[0-9]+) Variation\)")
# Any task's header cell, whitespace collapsed: as `_TASK_HEADER`, or with a
# Task Name before the bar, "(tsk_200001) <task name> | <name>" (row 35; live
# Summit Renovations projects, 23 Dec 2026), which `_TASK_HEADER` never matches.
_ANY_TASK_HEADER = re.compile(r"\((tsk_[0-9]+)\) (?:.* )?\| ")
# The task header buttons mapped on live and the test site (rows 07, 35).
_BUTTON_LABELS = "Undo Cancellation|Un-Hold|Unassign|Variation|Cancel|Hold"
_BUTTON_RUN = re.compile(rf"(?:\s*(?:{_BUTTON_LABELS}))*\s*$")
_BUTTON_LABEL = re.compile(_BUTTON_LABELS)
VARIATION_BUTTON = "Variation"
# The details row's Owner is its sixth cell in both mapped layouts: live,
# 10 cells, and the test site, 11 (a Price cell between Due Date and
# Status). Any other count leaves the Owner, and a sub-row's Lodged By and
# Task Creator, unknown (row 35).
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


def project_tasks(
    rows: Sequence[Sequence[str]], needed: Sequence[str] = (COMPACTION_TEST,)
) -> tuple[ProjectTask, ...]:
    """Every task in table order (task 9.8): each header row's number and
    name, and the details row right below it, whose second cell is the Task
    Creator and last the Status (row 07). A header of a `needed` name without
    a details row is UnexpectedScreen; another task's keeps an empty
    (unknown) status and Task Creator, as B1 never stopped on one."""
    found = []
    for index, task_no, name in _headers(rows):
        details = _details(rows, index)
        if details is None and name in needed:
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
    """Every top-level task `project_tasks` reads (task 10.6), its header
    read as the guard's `open_variation_form` reads it (decisions, 1 Dec
    2026, Agent 3 guard): the name less the mapped buttons' labels at its
    end, however innerText lays them out (on lines of their own, on one
    line, or run on to the name), and whether one of them is "Variation".
    Plus its details row's Owner and the Variation sub-rows below it up to
    the next top-level header, each with its details row's Lodged By and
    Task Creator. A sub-row is never a top-level task. B1's and Summit's
    `project_tasks` names are unchanged."""
    starts = [index for index, _, _ in _headers(rows)]
    ends = [*starts[1:], len(rows)] if starts else []  # no header: no task
    found = []
    for task, start, end in zip(project_tasks(rows), starts, ends, strict=True):
        name, variation_button = _header(rows[start][0])
        details = _mapped(_details(rows, start))
        found.append(
            TaskWithVariations(
                **{**task.model_dump(), "name": name},
                owner=details[_OWNER_CELL].strip() if details else "",
                variation_button=variation_button,
                variations=_sub_rows(rows, range(start + 1, end)),
            )
        )
    return tuple(found)


def _header(cell: str) -> tuple[str, bool]:
    """A top-level header cell's name and whether it shows the Variation
    button: the mapped labels run on to the name's end, plus every later
    line made of mapped labels only (a line holding anything else is not
    read as buttons). An unmapped label at the name's end stays in it."""
    first, *rest = cell.strip().splitlines()
    match = _TASK_HEADER.match(first)
    if match is None:  # not a header: `_headers` never passes one
        return "", False
    text = match.group(2)
    run = _BUTTON_RUN.search(text)
    labels = _BUTTON_LABEL.findall(run.group()) if run else []
    name = text[: run.start()] if run else text
    for line in rest:
        if _BUTTON_RUN.fullmatch(line):
            labels += _BUTTON_LABEL.findall(line)
    return name.strip(), VARIATION_BUTTON in labels


def _mapped(details: Sequence[str] | None) -> Sequence[str] | None:
    """A details row in a mapped layout, else None: its cells are read by
    position only there."""
    if details is None or len(details) not in _MAPPED_DETAILS_CELLS:
        return None
    return details


def _sub_rows(
    rows: Sequence[Sequence[str]], indices: range
) -> tuple[VariationSubRow, ...]:
    """The Variation sub-rows among `indices`, in table order; a details row
    missing or not in a mapped layout leaves Lodged By and Task Creator
    empty (unknown)."""
    found = []
    for index in indices:
        cells = rows[index]
        match = _VARIATION_HEADER.match(" ".join(cells[0].split())) if cells else None
        if match is None:
            continue
        details = _mapped(_details(rows, index))
        found.append(
            VariationSubRow(
                task_no=match.group(1),
                lodged_by=details[0].strip() if details else "",
                task_creator=details[1].strip() if details else "",
            )
        )
    return tuple(found)


def creator_rows(rows: Sequence[Sequence[str]]) -> tuple[CreatorRow, ...]:
    """Every task, with or without a Task Name, and every Variation in table
    order, for Summit's previous-task rule (Joey, 23 Dec 2026). A details row
    missing or not in a mapped layout leaves its cells empty (unknown)."""
    found = []
    for index, cells in enumerate(rows):
        header = " ".join(cells[0].split()) if cells else ""
        match = _ANY_TASK_HEADER.match(header) or _VARIATION_HEADER.match(header)
        if match is None:
            continue
        details = _mapped(_details(rows, index))
        found.append(
            CreatorRow(
                task_no=match.group(1),
                lodged_by=details[0].strip() if details else "",
                task_creator=details[1].strip() if details else "",
                status=details[-1].strip() if details else "",
            )
        )
    return tuple(found)


def compaction_tasks(
    rows: Sequence[Sequence[str]], wanted: str = COMPACTION_TEST
) -> dict[str, str]:
    """Task number -> Status cell for every Compaction Test (or `wanted`)
    header row: the same headers as `project_tasks`, filtered. Only their
    details rows are needed; one missing is PartialWrite (W2 and W3 read it
    after Submit, W3 once, with no retry)."""
    tasks = {}
    for index, task_no, name in _headers(rows):
        if name != wanted:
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
