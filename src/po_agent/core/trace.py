"""The safe trace (task 7.3): one JSON line per event in
<trace_dir>/<YYYY-MM-DD>.jsonl, on every run whose config sets `trace_dir`
and whose trace folder's parent exists (the Mac Mini wrapper makes
~/Library/Logs/po-agent; the laptop and CI have none, so they write nothing).

An event is a `TraceEvent` and nothing else: run_id, ts (UTC), note_id, step,
name (a check or the guard's mapped control name), outcome (pass, fail, a
skip reason or an error type) and duration_ms (since the run's previous
event). Every field has a closed type; a value outside it is written as null,
so page text, a PDF line, an address or a Note body can't be written even if
code passed one. No traceback, no message, no typed value. An `error` event
whose error has a `reason` carries it too, one fixed word (decisions, 16 Dec
2026, an alert after Submit names its cause).

A booking (run mode, after W5) is one `booked` event that also carries the
task's pln, task number, internal number, site and client, each a closed
type (decisions, 11 Nov 2026, hold re-check; client: task 9.5): the same
values as the run output's NOTE line, never more. A task read back On Hold
(after W3; after C3 for Agent 2's second task) is one `held` event with the
same keys, so a Note that stops at W4 or W5 is re-checked too (decisions, 16
Dec 2026, hold re-check after W3). A Base Cut Inspection's events also carry
`task_name`; one without it is a Compaction Test's (decisions, 17 Dec 2026).
Every other event has none of these keys.

Agent 3 only (Joey, 15 Dec 2026, "just book the latest one, ignore the
duplicate one"): before it books a job sent more than once, one `superseded`
event per older copy, its Note ID. `superseded()` reads them back from every
file kept, and a file's marks are copied to today's before it is deleted, so
no later run books an older copy. Unlike the rest of the trace, these are
needed: `supersede()` says whether they were really written, and
`superseded()` says when they can't be read (None).

At the start of each run, `recent_bookings(site,
client)` reads that site's and client's `held` and
`booked` events back from the files of today and
the previous working day (test and live, B1 and Summit share the Mac
Mini's trace folder; an event without a client is B1's), so the run can
re-check that each booked task is still On Hold.

The day's file is named by the date in the run window's time zone, so one
working day is one file. At run start, files named <date>.jsonl older than
RETENTION_DAYS are deleted; nothing else in the folder is touched. Writing
the trace never stops a run: an OSError is dropped.
"""

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_serializer,
)

from po_agent.core.models import COMPACTION_TEST, SkipReason, TaskName
from po_agent.mysys.guard import ALLOWLIST

RETENTION_DAYS = 90
RUN_ID = r"^\d{8}T\d{6}Z-[0-9a-f]{4}$"
_FILE_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")

STEPS = frozenset(
    {str(n) for n in range(12)}
    | {"2a", "W1", "W2", "W3", "C1", "C2", "C3", "W4", "W5", "return", "decide"}
)
# The run log's checks (core/runlog.py) and the trace's own events.
CHECKS = frozenset(
    {
        "assignee_check",
        "email_notification_unticked",
        "read_back.link_to_project",
        "read_back.assignee",
        "read_back.log_line",
        "read_back.status",
        "decision",
        "error",
        "run_end",
        "held",
        "booked",
        "hold_check",
        "hold_again",
        "superseded",
    }
)
NAMES = CHECKS | frozenset(ALLOWLIST)
# DECIDE_ONLY: core/run.py's skip reason for a decide-only PROCEED.
OUTCOMES = frozenset({"pass", "fail", "DECIDE_ONLY"} | {r.value for r in SkipReason})
# An error type is a class name: type(error).__name__, never a message.
_ERROR_TYPE = re.compile(r"[A-Z][A-Za-z0-9]{0,63}")
# An error's reason: a fixed word (GUARD_ACTION_FAILED) or an error type's
# name (core/errors.py, `cause`).
_REASON = re.compile(r"[A-Z][A-Z0-9_]{0,63}|[A-Z][A-Za-z0-9]{0,63}")
_NOTE_ID = re.compile(r"[0-9]{1,12}")
_PLN = re.compile(r"pln_[0-9]{1,12}")
_TASK_ID = re.compile(r"tsk_[0-9]{1,12}")
_INTERNAL_NO = re.compile(r"[0-9A-Z]{1,16}")
# The held and booked events' own keys, written only when set.
BOOKED_KEYS = frozenset(
    {"pln", "task_id", "internal_no", "site", "client", "task_name"}
)
# The step each of those events is written after (held: C3 too, as W3).
BOOKED_STEPS = {"held": "W3", "booked": "W5"}
# An event without `client` was written before 9.5, when B1 was the only
# client (decisions, 23 Nov 2026, separate run).
UNNAMED_CLIENT = "b1"


def _one_of(allowed: frozenset[str]):
    def check(value: str) -> str:
        if value not in allowed:
            raise ValueError("not in the trace contract")
        return value

    return AfterValidator(check)


def _matches(pattern: re.Pattern[str]):
    def check(value: str) -> str:
        if not pattern.fullmatch(value):
            raise ValueError("not in the trace contract")
        return value

    return AfterValidator(check)


def _outcome(value: str) -> str:
    if value in OUTCOMES or _ERROR_TYPE.fullmatch(value):
        return value
    raise ValueError("not in the trace contract")


NoteId = Annotated[str, _matches(_NOTE_ID)]
Step = Annotated[str, _one_of(STEPS)]
Name = Annotated[str, _one_of(NAMES)]
Outcome = Annotated[str, AfterValidator(_outcome)]
Reason = Annotated[str, _matches(_REASON)]
Pln = Annotated[str, _matches(_PLN)]
TaskId = Annotated[str, _matches(_TASK_ID)]
InternalNo = Annotated[str, _matches(_INTERNAL_NO)]
Site = Literal["test", "live"]
Client = Literal["b1", "summit"]


class TraceEvent(BaseModel):
    # extra="forbid": no field beyond these
    # (https://docs.pydantic.dev/latest/api/config/).
    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str = Field(pattern=RUN_ID)
    ts: datetime
    note_id: NoteId | None
    step: Step | None
    name: Name | None
    outcome: Outcome | None
    duration_ms: int = Field(ge=0)
    reason: Reason | None = None
    pln: Pln | None = None
    task_id: TaskId | None = None
    internal_no: InternalNo | None = None
    site: Site | None = None
    client: Client | None = None
    task_name: TaskName | None = None

    @field_serializer("ts")
    def _iso(self, ts: datetime) -> str:
        # As the run log writes it: 2026-11-02T02:00:00+00:00.
        return ts.isoformat()


# Each field's closed type, to drop a value outside it before the event is
# built (https://docs.pydantic.dev/latest/concepts/type_adapter/).
_FIELD_TYPES: dict[str, TypeAdapter[str | None]] = {
    "note_id": TypeAdapter(NoteId | None),
    "step": TypeAdapter(Step | None),
    "name": TypeAdapter(Name | None),
    "outcome": TypeAdapter(Outcome | None),
    "reason": TypeAdapter(Reason | None),
    "pln": TypeAdapter(Pln | None),
    "task_id": TypeAdapter(TaskId | None),
    "internal_no": TypeAdapter(InternalNo | None),
    "site": TypeAdapter(Site | None),
    "client": TypeAdapter(Client | None),
    "task_name": TypeAdapter(TaskName | None),
}


def _kept(field: str, value: object) -> str | None:
    """The value if it fits the field's closed type, else None."""
    try:
        return _FIELD_TYPES[field].validate_python(value)
    except ValidationError:
        return None


@dataclass(frozen=True)
class Booking:
    """A task an earlier run put On Hold, as its `held` or `booked` event
    holds it."""

    note_id: str
    pln: str
    task_id: str
    internal_no: str
    task_name: TaskName = COMPACTION_TEST


class Trace:
    """Writes nothing until `start()` names a folder whose parent exists."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.path: Path | None = None
        self.today: date | None = None
        self._last = time.monotonic()

    def start(self, directory: Path | None, today: date) -> None:
        """Deletes the files older than RETENTION_DAYS (`_delete_old`), then
        writes to today's file. No folder, no parent folder, or one that can't be
        read: no trace, and the run goes on."""
        if directory is None:
            return
        try:
            if not directory.parent.is_dir():
                return
            directory.mkdir(exist_ok=True)
            self.path = directory / f"{today.isoformat()}.jsonl"
            self._delete_old(directory, today)
        except OSError:
            self.path = None
            return
        self.today = today
        self._last = time.monotonic()

    def _delete_old(self, directory: Path, today: date) -> None:
        oldest = today - timedelta(days=RETENTION_DAYS)
        for path in list(directory.iterdir()):
            found = _FILE_NAME.fullmatch(path.name)
            if not found or not path.is_file() or path.is_symlink():
                continue
            try:
                day = date.fromisoformat(found.group(1))
            except ValueError:
                continue
            if day < oldest and self._carried_over(path):
                try:
                    path.unlink()
                except OSError:
                    continue  # one stuck file doesn't stop the trace

    def _carried_over(self, old: Path) -> bool:
        """Copies an old file's `superseded` marks into today's file: the
        Notes may still be in the pool, whichever agent's run cleans up and
        however long Agent 3 was off. False, so the file is kept, when they
        don't read back; never raises."""
        assert self.path is not None
        try:
            marks = _marks(old)
            if not marks:
                return True
            there = _marks(self.path) if self.path.exists() else set()
            for note_id in sorted(marks - there):
                self._supersede(note_id)
            return marks <= _marks(self.path)
        except (OSError, UnicodeError):
            return False

    def event(
        self,
        *,
        note_id: str | None,
        step: str | None,
        name: str | None,
        outcome: str | None,
        reason: str | None = None,
        **booked: str,
    ) -> None:
        """`reason`: the error event's. `booked`: the held and booked
        events' pln, task_id, internal_no, site, client and task_name."""
        if self.path is None:
            return
        now = time.monotonic()
        values = {"note_id": note_id, "step": step, "name": name, "outcome": outcome}
        values["reason"] = reason
        values.update({key: booked[key] for key in BOOKED_KEYS & set(booked)})
        try:
            line = TraceEvent(
                run_id=self.run_id,
                ts=datetime.now(UTC),
                duration_ms=max(0, round((now - self._last) * 1000)),
                **{field: _kept(field, value) for field, value in values.items()},
            )
        except ValidationError:
            return  # e.g. a run_id not in the contract: nothing written
        self._last = now
        # The booked keys only on those two events, and the reason only on an
        # error that has one: every other event keeps exactly the 7.3 fields.
        optional = BOOKED_KEYS | {"reason"}
        unset = {key for key in optional if getattr(line, key) is None}
        try:
            with open(self.path, "a", encoding="utf-8") as file:
                file.write(line.model_dump_json(exclude=unset) + "\n")
        except OSError:
            pass  # the run goes on; its output is unchanged

    def end(self, error: BaseException | None) -> None:
        """The run's last event: pass, or the reported error's type."""
        self.event(
            note_id=getattr(error, "note_id", None),
            step=getattr(error, "step", None),
            name="run_end",
            outcome="pass" if error is None else type(error).__name__,
        )

    def booked(
        self,
        *,
        note_id: str,
        pln: str,
        task_id: str,
        internal_no: str,
        site: str,
        client: str,
        name: Literal["held", "booked"] = "booked",
        task_name: TaskName = COMPACTION_TEST,
    ) -> None:
        """A booking that passed W5 ("booked"), or its task read back On Hold
        at W3 ("held"): its task and client, for the next runs' hold
        re-check. `task_name` is written only when it isn't a Compaction
        Test. A value outside its closed type is dropped, and a booking
        missing one is never re-checked. A client outside its type writes no
        event: without one it would read as B1's."""
        if _kept("client", client) is None:
            return
        other = {} if task_name == COMPACTION_TEST else {"task_name": task_name}
        self.event(
            note_id=note_id,
            step=BOOKED_STEPS[name],
            name=name,
            outcome="pass",
            pln=pln,
            task_id=task_id,
            internal_no=internal_no,
            site=site,
            client=client,
            **other,
        )

    def supersede(self, note_ids: Sequence[str]) -> bool:
        """Remembers Notes as older copies of a job about to be booked. True
        only when every one reads back, so a write that failed, or landed
        on a damaged line, is never taken as done."""
        for note_id in note_ids:
            self._supersede(note_id)
        found = self.superseded()
        return found is not None and set(note_ids) <= found

    def _supersede(self, note_id: str) -> None:
        self.event(note_id=note_id, step="decide", name="superseded", outcome="pass")

    def superseded(self) -> frozenset[str] | None:
        """Every Note ID remembered by `supersede`, from every file
        kept. None: no trace, or a file that can't be read or holds damaged
        bytes (a mark may be under them), so what to ignore is not known."""
        if self.path is None:
            return None
        found: set[str] = set()
        try:
            for path in self.path.parent.iterdir():
                if _FILE_NAME.fullmatch(path.name) is not None:
                    found |= _marks(path)
        except (OSError, UnicodeError):
            return None
        return frozenset(found)

    def recent_bookings(self, site: str, client: str) -> tuple[Booking, ...]:
        """`site`'s and `client`'s held and booked events in today's file and the
        previous working day's (Monday: Friday's), newest first, each task
        once; an event without a client is B1's. No trace, a missing or
        unreadable file, or a line that isn't a whole such event: left
        out, never an error."""
        if self.path is None or self.today is None:
            return ()
        previous = self.today - timedelta(days=1)
        while previous.weekday() >= 5:  # Saturday, Sunday
            previous -= timedelta(days=1)
        found: dict[str, Booking] = {}
        for day in (self.today, previous):
            path = self.path.parent / f"{day.isoformat()}.jsonl"
            try:
                lines = path.read_text("utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in reversed(lines):
                booking = _booking(line, site, client)
                if booking is not None and booking.task_id not in found:
                    found[booking.task_id] = booking
        return tuple(found.values())


def _booking(line: str, site: str, client: str) -> Booking | None:
    try:
        event = TraceEvent.model_validate_json(line)
    except ValidationError:
        return None
    if event.name not in BOOKED_STEPS or event.outcome != "pass" or event.site != site:
        return None
    if (event.client or UNNAMED_CLIENT) != client:
        return None
    if None in (event.note_id, event.pln, event.task_id, event.internal_no):
        return None
    return Booking(
        note_id=str(event.note_id),
        pln=str(event.pln),
        task_id=str(event.task_id),
        internal_no=str(event.internal_no),
        task_name=event.task_name or COMPACTION_TEST,
    )


def _marks(path: Path) -> set[str]:
    """The Note IDs of one file's `superseded` events. A file that can't be
    read raises OSError; bytes that aren't UTF-8 raise UnicodeError, since a
    mark lost without a word is an older copy booked again."""
    found = set()
    for line in path.read_text("utf-8").splitlines():
        if '"superseded"' not in line:
            continue  # most lines: not worth parsing
        try:
            event = TraceEvent.model_validate_json(line)
        except ValidationError:
            continue
        if event.name == "superseded" and event.note_id is not None:
            found.add(event.note_id)
    return found
