# ruff: noqa: E501 - the fake page HTML reads better unwrapped
"""B1 holds a silently released task again (Joey, 16 Dec 2026: "complete the
Hold again."; decisions, 16 Dec 2026, B1 holds a lost task again), offline.

MySys has put a held task back to "New Project" with no row in any Log (11 Nov
and 16 Dec 2026). A person's Un-Hold, such as a builder's call-up, leaves a
"Project Unhold" row and must never be overwritten. So the agent holds again
only when the project's Log, read in full, ends for this task with the
agent's own Project Hold. Values are fake.
"""

from collections.abc import Iterator

import pytest
from fakes.browser import booking_waits
from playwright.sync_api import Browser, Page

from po_agent.core.controls import KillSwitch
from po_agent.core.errors import PartialWrite, UnexpectedScreen
from po_agent.core.trace import Booking
from po_agent.mysys import booking, hold_again, wait
from po_agent.mysys.guard import ActionGuard
from po_agent.mysys.hold_again import LogRow, released_silently

AGENT = "Agent 1 (B1 Homes)"
TASK = "tsk_200001"


def log_row(action: str, at: str, *, user: str = AGENT, entity: str = TASK) -> LogRow:
    return LogRow(entity=entity, action=action, user=user, at=f"16 Dec 2026 {at}")


CREATED = [
    log_row("Create Project", "08:19", user="Sample Person", entity="pln_10001"),
    log_row("Create Task", "08:19", user="Sample Person", entity="tsk_200000"),
    log_row("Status Change", "09:47"),
    log_row("Reset Initial Approval Date", "09:47"),
    log_row("Create Task", "09:47"),
    log_row("Create Task", "09:47", user="Perth Scheduling (Client)"),
]
HELD = [log_row("Status Change", "09:48"), log_row("Project Hold", "09:48")]
UNHELD = [
    log_row("Status Change", "11:23"),
    log_row("Reset turn around time", "11:23"),
    log_row("Project Unhold", "11:23"),
]


def test_our_own_hold_as_the_tasks_last_row_is_a_silent_release():
    assert released_silently([*CREATED, *HELD], TASK, AGENT)


def test_other_tasks_rows_after_it_do_not_matter():
    later = [
        log_row("Project Unhold", "10:00", user="Sample Person", entity="tsk_200000"),
        log_row("Document Upload", "10:00", user="Sample Person", entity="pln_10001"),
    ]
    assert released_silently([*CREATED, *HELD, *later], TASK, AGENT)


def test_an_unhold_on_the_project_itself_is_a_persons():
    later = log_row("Project Unhold", "10:00", user="Sample Person", entity=PLN)
    assert not released_silently([*CREATED, *HELD, later], TASK, AGENT)


def test_held_again_after_an_older_unhold_is_a_silent_release():
    again = [log_row("Status Change", "12:00"), log_row("Project Hold", "12:00")]
    assert released_silently([*CREATED, *HELD, *UNHELD, *again], TASK, AGENT)


@pytest.mark.parametrize(
    "rows",
    [
        [],
        CREATED,
        [*CREATED, *HELD, *UNHELD],
        [*CREATED, *HELD, log_row("Project Unhold", "11:23", user="Sample Person")],
        [*CREATED, *HELD, log_row("Status Change", "11:23", user="Sample Person")],
        [*CREATED, *HELD, log_row("Something New", "11:23")],
        # Within one minute the rows' order is all there is: not enough.
        [*CREATED, log_row("Project Unhold", "09:48"), *HELD],
        [*CREATED, *HELD, log_row("Project Hold", "10:00", user="Sample Person")],
        # Newest first, or shuffled: not the order the rule reads.
        [*reversed([*CREATED, *HELD])],
        [*HELD, *CREATED],
        [*CREATED, *HELD, log_row("Status Change", "soon", entity="tsk_200000")],
        [*CREATED, log_row("Project Hold", "09:48", entity="tsk_2000011")],
    ],
    ids=[
        "empty",
        "never-held",
        "our-own-unhold",
        "a-persons-unhold",
        "a-status-change",
        "an-unknown-action",
        "an-unhold-in-the-same-minute",
        "a-persons-hold",
        "newest-first",
        "shuffled",
        "a-time-not-read",
        "a-longer-task-number",
    ],
)
def test_anything_else_is_not(rows):
    assert not released_silently(rows, TASK, AGENT)


# --- on the project window (screen map rows 07, 11, 12 and the Log tab) ----------
# The Log tab as live shows it (read-only look, 16 Dec 2026): one table, a
# header row of seven names, every row in it, oldest first, no pager (138
# rows on one project). A project with system rows also shows an unticked
# "Show System Logs": rows are then left out, so the Log isn't whole.

PLN = "pln_10001"
HEADER = ("Entity", "Name", "Type", "Action", "User", "Date Time", "Note")
BOOKED = Booking(note_id="300001", pln=PLN, task_id=TASK, internal_no="2600001B")
LOG_READ = ["open_project_log"]
WRITTEN = [
    "open_project_log",
    "open_project_tasks",
    "open_hold",
    "set_hold_note",
    "confirm_hold",
]


def log_table(rows: list[LogRow], header: tuple[str, ...] = HEADER) -> str:
    head = "".join(f"<td>{name}</td>" for name in header)
    body = "".join(
        f"<tr><td>{row.entity}</td><td></td><td>Compaction Test</td>"
        f"<td>{row.action}</td><td>{row.user}</td><td>{row.at}</td><td></td></tr>"
        for row in rows
    )
    return f"<table><tbody><tr>{head}</tr>{body}</tbody></table>"


def project_page(
    log: str,
    *,
    status: str = "New Project",
    buttons: str = '<button id="hold_btn" onclick="openHold()">Hold</button>',
    status_after: str | None = None,
    confirm: str = "",
) -> str:
    """The project window on its Tasks tab; Log shows `log`. `status_after`:
    the Status once Tasks is pressed again."""
    after = status if status_after is None else status_after
    return f"""
<div><div>
  <h3>{PLN} B1 Homes Sample Lane, Sampleville WA 6000</h3>
  <button onclick="tab('tasks')">Tasks</button>
  <button onclick="tab('log')">Log</button>
  <select><option>-- Select Task --</option><option>({
        TASK
    }) [Compaction Test]</option></select>
  <div id="tasks">
    <button>Create New Task</button>
    <table><tbody>
      <tr><td><div><span>({TASK}) | Compaction Test</span><div><button>Cancel</button>{
        buttons
    }</div></div></td></tr>
      <tr><td>{AGENT}</td><td>Perth Scheduling</td><td id="status">{status}</td></tr>
    </tbody></table>
  </div>
  <div id="log" hidden></div>
</div></div>
<div id="hold" hidden><div>
  <div><button onclick="confirmHold()">Hold</button><h3>Hold Task: {TASK}</h3></div>
  <div><input type="checkbox" checked aria-label="Send me a reminder email every days">
    <input type="number" value="0"></div>
  <div><div>Note</div><input aria-label="Note"></div>
</div></div>
<template id="log_html">{log}</template>
<script>
function tab(name) {{
  const log = document.getElementById('log');
  document.getElementById('tasks').hidden = name !== 'tasks';
  log.hidden = name !== 'log';
  log.innerHTML = name === 'log' ? document.getElementById('log_html').innerHTML : '';
  if (name === 'tasks') document.getElementById('status').textContent = '{after}';
}}
function openHold() {{ document.getElementById('hold').hidden = false; }}
function confirmHold() {{
  document.body.dataset.confirmed = Number(document.body.dataset.confirmed || 0) + 1;
  {
        confirm
        or '''document.getElementById('hold').remove();
  document.getElementById('status').textContent = 'On-hold Notes: ON HOLD UNTIL CALL UP';
  document.getElementById('hold_btn').textContent = 'Un-Hold';'''
    }
}}
</script>"""


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    page = browser.new_page()
    page.set_default_timeout(2000)
    yield page
    page.close()


@pytest.fixture
def booking_load_waits(monkeypatch) -> None:
    booking_waits(monkeypatch)


@pytest.fixture
def guard() -> ActionGuard:
    return ActionGuard()


def actions(guard: ActionGuard) -> list[str]:
    return [action for action, _ in guard.history]


def confirmed(page: Page) -> int:
    return int(page.locator("body").get_attribute("data-confirmed") or 0)


def go(guard: ActionGuard, page: Page, gate=lambda: None) -> str:
    return hold_again.hold_again(guard, page, BOOKED, AGENT, gate)


def test_a_silent_release_is_held_again_by_w3s_own_path_once(page, guard, short_waits):
    page.set_content(project_page(log_table([*CREATED, *HELD])))
    gate = []

    outcome = go(guard, page, lambda: gate.append(actions(guard)[-1]))

    assert outcome == "held_again"
    assert actions(guard) == WRITTEN
    assert gate == ["open_project_tasks"]  # the kill switch, right before Hold
    assert confirmed(page) == 1
    booking.check_on_hold(booking.project_window(page, PLN), TASK)


def test_a_long_log_is_read_to_its_last_row(page, guard, booking_load_waits):
    other = [log_row("Document Upload", "09:48", entity="tsk_200000")] * 150
    page.set_content(project_page(log_table([*CREATED, *HELD, *other])))
    assert go(guard, page) == "held_again"

    unheld = [*CREATED, *HELD, *other, *UNHELD]
    page.set_content(project_page(log_table(unheld)))
    assert go(guard, page) == "not_silent"
    assert confirmed(page) == 0


def test_an_unhold_in_the_log_is_never_overwritten(page, guard, short_waits):
    call_up = log_row("Project Unhold", "10:30", user="Sample Person")
    page.set_content(project_page(log_table([*CREATED, *HELD, call_up])))

    assert go(guard, page) == "not_silent"

    assert actions(guard) == LOG_READ
    assert confirmed(page) == 0


SYSTEM_LOGS = '<label><input type="checkbox">Show System Logs</label>'
WHOLE = log_table([*CREATED, *HELD])


@pytest.mark.parametrize(
    "log",
    [
        "",
        log_table([]),
        SYSTEM_LOGS + WHOLE,
        WHOLE + WHOLE,
        WHOLE + "<a href='#'>Page 1 of 2 (70 Items)</a>",
        WHOLE + "<a href='#'>Next</a>",
        log_table([*CREATED, *HELD], (*HEADER[:-1], "Remark")),
        WHOLE.replace("</tbody>", "<tr><td>Loading</td></tr></tbody>"),
    ],
    ids=[
        "nothing-shown",
        "no-rows",
        "system-logs-hidden",
        "two-tables",
        "more-pages",
        "a-next-link",
        "another-header",
        "a-row-not-whole",
    ],
)
def test_a_log_not_known_to_be_whole_writes_nothing(page, guard, short_waits, log):
    page.set_content(project_page(log))

    assert go(guard, page) == "log_not_read"

    assert actions(guard) == LOG_READ
    assert confirmed(page) == 0


@pytest.mark.parametrize(
    "shown",
    [
        {"status": "Report Analysis"},
        {"status": "Cancelled", "buttons": "<button>Undo Cancellation</button>"},
        {"status": "New Project (Site)"},
        {"buttons": "<button>Un-Hold</button>"},
        {"buttons": ""},
    ],
    ids=["report-analysis", "cancelled", "longer-status", "un-hold", "no-hold"],
)
def test_any_other_row_is_left_alone_before_the_log_is_opened(
    page, guard, short_waits, shown
):
    page.set_content(project_page(WHOLE, **shown))

    assert go(guard, page) == "other_status"

    assert actions(guard) == []


def test_a_row_that_changed_while_the_log_was_read_is_left_alone(
    page, guard, short_waits
):
    page.set_content(project_page(WHOLE, status_after="Report Analysis"))

    assert go(guard, page) == "other_status"

    assert "open_hold" not in actions(guard)


def test_the_kill_switch_stops_before_hold_is_pressed(page, guard, short_waits):
    page.set_content(project_page(WHOLE))

    def off():
        raise KillSwitch(note_id="300001", step="0")

    with pytest.raises(KillSwitch):
        go(guard, page, off)

    assert "open_hold" not in actions(guard)


def test_a_hold_that_does_not_read_back_is_an_error_not_held_again(
    page, guard, short_waits
):
    closes = "document.getElementById('hold').remove();"
    page.set_content(project_page(WHOLE, confirm=closes))

    with pytest.raises(PartialWrite):
        go(guard, page)

    assert confirmed(page) == 1


def test_a_row_that_loads_late_is_still_read(page, guard, booking_load_waits):
    """An Un-Hold drawn a moment after the rest of the Log."""
    call_up = log_row("Project Unhold", "10:30", user="Sample Person")
    late = log_table([*CREATED, *HELD, call_up]).replace(
        "<tr><td>tsk_200001</td><td></td><td>Compaction Test</td><td>Project Unhold",
        '<tr class="late" hidden><td>tsk_200001</td><td></td>'
        "<td>Compaction Test</td><td>Project Unhold",
    )
    # The late row joins the table one and a half polls after the Log opens.
    joins = f"""<script>
new MutationObserver((_, seen) => {{
  const row = document.querySelector('#log .late');
  if (!row) return;
  seen.disconnect();
  const body = row.parentNode;
  row.remove();
  setTimeout(() => {{ row.hidden = false; body.append(row); }}, {wait.POLL_MS * 1.5});
}}).observe(document.getElementById('log'), {{childList: true}});
</script>"""
    page.set_content(project_page(late) + joins)

    assert go(guard, page) == "not_silent"

    assert confirmed(page) == 0


@pytest.mark.parametrize(
    "broken",
    [
        ("<button onclick=\"tab('log')\">Log</button>", ""),
        ("<button onclick=\"tab('tasks')\">Tasks</button>", ""),
        ("hidden = name !== 'tasks';", "hidden = true;"),
    ],
    ids=["no-log-button", "no-tasks-button", "tasks-does-not-come-back"],
)
def test_a_failed_read_before_the_write_is_not_a_failed_hold(
    page, guard, short_waits, broken
):
    old, new = broken
    html = project_page(WHOLE)
    assert old in html
    page.set_content(html.replace(old, new))

    assert go(guard, page) in ("not_read", "log_not_read")

    assert "open_hold" not in actions(guard)
    assert confirmed(page) == 0


def test_a_task_table_that_never_settles_is_not_a_failed_hold(
    page, guard, short_waits, monkeypatch
):
    def unsettled(project):
        raise UnexpectedScreen("task table did not settle")

    monkeypatch.setattr(hold_again.driver, "settled_tasks", unsettled)
    page.set_content(project_page(WHOLE))

    assert go(guard, page) == "not_read"

    assert actions(guard) == []
