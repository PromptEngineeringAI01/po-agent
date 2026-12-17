"""The run controls (SPEC.md -> §8 run controls; docs/specs/spec.md §8),
built before any booking code (D1).

- Kill switch: `enabled` is read at run start (cli.py) and again from
  config/<site>.toml before every write step (`Controls.before_write`). A
  client with its own file (Summit) also needs that file's `enabled`, at
  both points (`run_enabled`; task 9.5, SPEC.md -> The separate run).
- Perth window: `run` and `run --decide-only` start only Mon-Fri 07:00-18:00
  in `run_window.tz`; `spike`, `demo` and seam 2 ignore it.
- Run cap: checked before each Note is started; a Note in progress is
  finished (Open question 7). B1: Notes started, the site's
  `max_notes_per_run`. Summit: its client file's `max_peeks_per_run` (Notes
  opened) and `max_notes_per_run` (bookings). Both: the site's
  `max_run_minutes`.
- Run order (B1): the newest Notes first, then the older ones from a place
  that moves on each hour, so Notes that keep skipping never hide the same
  older ones every run (`run_order`).
- Stale-Note stop (D6): `run` and `run --decide-only`, after login and
  before the eligible list is read; `spike` skips it.
- Assignee check (3.6), before W1, C1 and W4 only (D7): a fresh Note Pool read,
  never the open Note window (row 23: it doesn't refresh its Assignee).
  The booker reopens the window it needs afterwards (row 25).

`now` is the one clock; tests replace it.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from playwright.sync_api import Locator, Page

from po_agent.core.client import Job
from po_agent.core.config import (
    ClientProfile,
    Config,
    RunWindow,
    load_client,
    load_config,
)
from po_agent.core.errors import (
    ConfigError,
    MorePages,
    PartialWrite,
    UnexpectedScreen,
)
from po_agent.core.models import NotePoolRow
from po_agent.core.runlog import RunLog
from po_agent.mysys import driver
from po_agent.mysys.guard import ActionGuard

# C1-C3: Agent 2's second task, a Base Cut Inspection, made after the
# compaction's W3 (or C3 alone after W2; Joey, 17 Dec 2026).
STEPS = ("W1", "W2", "W3", "C1", "C2", "C3", "W4", "W5")
# Nothing is submitted before W2's click (C1-C3 come after one), so a stop there
# leaves nothing in MySys but the Note with the agent.
NOT_SUBMITTED = ("W1", "W2")
# D7: a fresh Note Pool read leaves the window the booker is in. C1 is W1's
# checks again, for the second task.
ASSIGNEE_CHECK_STEPS = ("W1", "C1", "W4")
# Agent 3's Variation writes (task 10.10; SPEC.md -> Agent 3, The take and
# the writes): V1-V3 per target task, V4 on Note A, V5 on Note B, V6
# on each older copy of either.
VARIATION_STEPS = ("V1", "V2", "V3", "V4", "V5", "V6")

# B1's run order: these go first in every run; the older ones take turns,
# each hour starting this many further on. The step is under the 5 or so older
# Notes a run reaches when none is booked and the hold re-check is full, so a
# slower run leaves no gap; the date shifts the start by one a day, so a run
# slower still doesn't leave the same gap every day (decisions, 15 Dec 2026,
# B1 reaches every eligible Note).
NEWEST_FIRST = 10
OLDER_STEP = 3

AssigneeCheck = Callable[[str, str], None]


def now() -> datetime:
    return datetime.now(UTC)


def in_window(window: RunWindow, at: datetime) -> bool:
    """Mon-Fri (the only `days` value), start <= local time < end."""
    try:
        zone = ZoneInfo(window.tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError("unknown time zone", field="run_window.tz") from None
    local = at.astimezone(zone)
    return local.weekday() < 5 and window.start <= local.time() < window.end


def run_enabled(config: Config, profile: ClientProfile | None) -> bool:
    """The kill switch: the site's `enabled`, and the client file's when the
    run's client has one (`profile`; None for B1)."""
    return config.enabled and (profile is None or profile.enabled)


def out_of_time(config: Config, started: datetime) -> bool:
    """The site's max_run_minutes have passed since `started`."""
    return now() - started >= timedelta(minutes=config.max_run_minutes)


def cap_reached(
    config: Config,
    started: datetime,
    done: int,
    *,
    profile: ClientProfile | None = None,
    booked: int = 0,
) -> bool:
    """Before starting a Note: `done` Notes started (opened) and `booked`
    bookings since `started`. B1 (`profile` None): the site's
    max_notes_per_run on Notes started. A client file: its max_peeks_per_run
    on Notes opened and its max_notes_per_run on bookings. The site's
    max_run_minutes for every client."""
    if out_of_time(config, started):
        return True
    if profile is None:
        return done >= config.max_notes_per_run
    return done >= profile.max_peeks_per_run or booked >= profile.max_notes_per_run


def run_order(
    config: Config,
    jobs: tuple[Job, ...],
    at: datetime,
    profile: ClientProfile | None = None,
) -> tuple[Job, ...]:
    """The order a run works `jobs` in, given newest first. B1 (`profile`
    None): the NEWEST_FIRST newest, then the older ones from a place set by
    the hour and date in `run_window.tz`, round to the start; runs keep no state. An
    older copy of a PO still waits for its newer one, which is the one
    booked (SPEC.md -> Two Notes for one PO). A client file: its own order."""
    newest, older = jobs[:NEWEST_FIRST], jobs[NEWEST_FIRST:]
    if profile is not None or not older:
        return jobs
    local = at.astimezone(ZoneInfo(config.run_window.tz))
    start = (local.hour * OLDER_STEP + local.toordinal()) % len(older)
    passed, ahead = older[:start], older[start:]
    newer_copies = {job.note.internal_no for job in passed}
    return (
        *newest,
        *(job for job in ahead if job.note.internal_no not in newer_copies),
        *passed,
        *(job for job in ahead if job.note.internal_no in newer_copies),
    )


class KillSwitch(Exception):
    """`enabled = false` before W1 or W2: the run returns the Note to the
    pool in a fresh browser context and exits 0."""

    def __init__(
        self,
        detail: str = "kill switch on",
        *,
        note_id: str | None = None,
        step: str | None = None,
    ) -> None:
        self.note_id = note_id
        self.step = step
        super().__init__(detail)


def stale_note_stop(guard: ActionGuard, panel: Locator, agent: str) -> None:
    """A Pending Note still with the agent was left by an earlier run's
    partial write or failed return: the run takes no Note (D6). The test
    profile's read: the Note Pool at All Users, its rows with `agent` as
    Assignee. Only page 1 can be read, so a second page stops the run too,
    as MorePages (after page 1's rows, so a stale Note there is named; 7.2)."""
    listing = driver.read_agent_notes(guard, panel, agent)
    _stop_on_stale([row for row in listing.rows if row.assignee == agent])
    if listing.pages > 1:
        raise MorePages("Note Pool has more pages: stale-Note read incomplete")


def my_notes_stop(guard: ActionGuard, page: Page) -> None:
    """The live profile's stale-Note stop (D6; decisions, 10 Nov 2026, My
    Notes): Project -> My Notes, which lists the Notes assigned to the
    logged-in agent. Any row stops the run, whatever its Assignee cell;
    a second page stops it too, as MorePages (after page 1's rows)."""
    listing = driver.read_my_notes(driver.open_my_notes(guard, page))
    _stop_on_stale(listing.rows)
    if listing.pages > 1:
        raise MorePages("My Notes has more pages: stale-Note read incomplete")


def _stop_on_stale(rows: Sequence[NotePoolRow]) -> None:
    if rows:
        raise UnexpectedScreen(
            "a Note is still assigned to the agent from an earlier run",
            note_id=rows[0].note_id,
        )


class NoteTaken(Exception):
    """A person has the Note at the W1 check (nothing written yet): the run
    closes the browser context and leaves the Note with them, outcome
    "untouched", reason NOTE_TAKEN."""

    def __init__(self, *, note_id: str, step: str) -> None:
        self.note_id = note_id
        self.step = step
        super().__init__("Note taken by someone else")


def assignee_check(
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    agent: str,
    log: RunLog | None = None,
) -> AssigneeCheck:
    """The check `Controls` runs before W1, C1 and W4: reload, search the Note
    ID under All Pools, and the one row whose ID cell equals it must have
    Assignee `agent`. Someone else -> NoteTaken before W1. Before C1 and W4
    a task exists, so any failure is PartialWrite: the Note
    stays with the agent and is never returned to the pool, where it would
    look unbooked (3.6 review). `page` is the booker's browser context:
    build one check per context. With `log`, each check is an
    `assignee_check` event (5.2 checks the order)."""

    def check(note_id: str, step: str) -> None:
        _, listing = driver.search_note(guard, page, *login, note_id)
        row = driver.exact_row(listing, note_id)
        if log is not None:
            ok = row is not None and row.assignee == agent
            try:
                log.event("assignee_check", note_id=note_id, step=step, ok=ok)
            except OSError:
                pass  # the run log is evidence, not a control: go on
        if row is None:
            raise UnexpectedScreen("Note not found once", note_id=note_id, step=step)
        if row.assignee != agent:
            raise NoteTaken(note_id=note_id, step=step)

    def checked(note_id: str, step: str) -> None:
        if step in NOT_SUBMITTED:
            check(note_id, step)
            return
        try:
            check(note_id, step)
        except NoteTaken:
            raise PartialWrite(
                "Note taken mid-booking", note_id=note_id, step=step
            ) from None
        except Exception as error:
            raise PartialWrite(
                "assignee check failed mid-booking", note_id=note_id, step=step
            ) from error

    return checked


class Controls:
    """The booker's gate before each W step. `assignee_check(note_id, step)`
    raises if the Note isn't with the agent (3.6). `client` names the run's
    client: one with a client file (Summit) re-reads that file's kill
    switch too."""

    def __init__(
        self,
        site: str,
        config_dir: Path,
        assignee_check: AssigneeCheck,
        *,
        client: str = "b1",
    ) -> None:
        self.site = site
        self.config_dir = config_dir
        self.assignee_check = assignee_check
        self.client = client

    def _enabled(self) -> bool:
        """The kill switch, re-read now; ConfigError if a file can't be."""
        config = load_config(self.site, self.config_dir)
        # Any client but B1 must have its client file (load_client
        # refuses an unknown one): never treated as B1 (9.5 review).
        profile = (
            None
            if self.client == "b1"
            else load_client(self.client, self.site, self.config_dir)
        )
        return run_enabled(config, profile)

    def before_take(self, note_id: str) -> None:
        """Before Summit's take (task 9.13; SPEC.md -> The take and the
        booking): the kill switch re-read with nothing taken or written
        yet. Off -> KillSwitch (the run stops, exit 0); a file that can't
        be read -> ConfigError."""
        if not self._enabled():
            raise KillSwitch(note_id=note_id, step="2")

    def before_hold_again(self, note_id: str) -> None:
        """Before the hold re-check holds a lost task again (Joey, 16 Dec
        2026): the kill switch re-read, before any Note is taken. Off ->
        KillSwitch (the run stops, exit 0); a file that can't be read ->
        ConfigError."""
        if not self._enabled():
            raise KillSwitch(note_id=note_id, step="0")

    def before_write(self, note_id: str, step: str) -> None:
        if step not in STEPS:
            raise ValueError("not a write step")
        submitted = step not in NOT_SUBMITTED
        try:
            enabled = self._enabled()
        except ConfigError:
            if submitted:
                raise PartialWrite(
                    "config not readable mid-booking", note_id=note_id, step=step
                ) from None
            raise
        if not enabled:
            if submitted:
                raise PartialWrite(
                    "kill switch on mid-booking", note_id=note_id, step=step
                )
            raise KillSwitch(note_id=note_id, step=step)
        if step in ASSIGNEE_CHECK_STEPS:
            self.assignee_check(note_id, step)

    def before_variation(self, note_id: str, step: str, *, submitted: bool) -> None:
        """Before each of Agent 3's V steps (task 10.10): the kill switch
        re-read. `submitted`: a Variation was submitted in this job, so the
        Notes stay with the agent. Off -> KillSwitch (nothing submitted) or
        PartialWrite; a file that can't be read -> ConfigError or
        PartialWrite. No Note Pool assignee check: V4 and V5 read the Note's
        own "Assignee:" in a freshly opened window before writing on it."""
        if step not in VARIATION_STEPS:
            raise ValueError("not a Variation step")
        try:
            enabled = self._enabled()
        except ConfigError:
            if submitted:
                raise PartialWrite(
                    "config not readable mid-booking", note_id=note_id, step=step
                ) from None
            raise
        if not enabled:
            if submitted:
                raise PartialWrite(
                    "kill switch on mid-booking", note_id=note_id, step=step
                )
            raise KillSwitch(note_id=note_id, step=step)
