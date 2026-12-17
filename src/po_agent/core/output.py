"""The run output (stdout) contract (SPEC.md -> Code style). The ONLY module
that prints; scripts/guard_check.py fails on `print` anywhere else in src/.

    INFO  <fixed message>
    NOTE  {"note_id": ..., "outcome": ..., ...}
    ALERT <KIND> {"note_id": ..., "step": ..., "detail": ...}
    POOL  {"note_ids": [...]}             (Agent 3 only: the MySys Note ids of
                                           the pool rows the run read, ids only)
    SECRET {"name": ..., "status": ...}   (preflight only: a secret's name and
                                           a status word, never its value)
    RUN_SUMMARY {"run_id": ..., ...}
    NEXT  <fixed step> [Enter / n]      (demo only: waits for Joey's Enter)

INFO messages are fixed templates whose only fill-ins are counts (and, in
`ignored()` and `copy_solved()`, Note ids through the Pool model; in
`address_differs()`, a Note id and field names). NOTE, ALERT and
RUN_SUMMARY are pydantic models with exactly the contract fields;
identifier fields that don't look like an identifier are replaced by
"<redacted>". An ALERT detail is a typed
error's message (a fixed detail plus identifiers, core/errors.py) or a fixed
detail in cli.py. So PDF text, addresses and Note bodies can't reach stdout.
"""

import json
import sys
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from po_agent.core.errors import identifier
from po_agent.core.models import AddressField
from po_agent.core.secrets import SecretName, SecretStatus

InfoMessage = Literal[
    "config loaded",
    "logged in",
    "note pool filters set",
    "note pool read: {rows} rows, {eligible} eligible",
    "kill switch on: run not started",
    "kill switch on: run stopped",
    "outside the run window: run not started",
    "run lock held: run not started",
    "run cap reached: {left} notes left for the next run",
    "run cap reached: {left} jobs left for the next run",  # Agent 3 (10.9)
    # Agent 3, before it books a job sent twice (Joey, 15 Dec 2026).
    "older copies ignored from now on: {count}",
    "hold re-check: {checked} checked, {lost} not on hold",
    "hold re-check cap reached: {left} tasks not checked",
    # W2 passed on the task's own block (issue 268; decisions, 7 Dec 2026).
    "W2: document read on the task's own block (Documents tab empty)",
    "demo: note found",
    "demo: note taken",
    "demo: attachment downloaded",
    "demo: pdf checks passed",
    "demo: project checked",
    "demo: read-only checks done",
    "demo: task form filled",
    "demo: task created",
    "demo: task on hold",
    "demo: note linked",
    "demo: note solved",
    "demo: note returned to the pool",
    "demo: note not returned to the pool",
    "demo: page snapshot saved",
    "demo: link probe done",
    "preflight: secrets ok",
]
# The supervised demo's prompts (decisions, 27 Oct 2026): one per write.
AskStep = Literal[
    "take the Note",
    "create the Compaction Test task",
    "submit the task",
    "put the task On Hold",
    "link the Note to the project",
    "mark the Note Solved",
    "return the Note to the pool",
]
AlertKind = Literal[
    "PARTIAL_WRITE",
    "ACCURACY_BREACH",
    "GUARD_REFUSAL",
    "UNEXPECTED_SCREEN",
    "MORE_PAGES",
    "HOLD_LOST",
    "OWNER_MISMATCH",
    "LOGIN_FAILED",
    "CONFIG",
    "RUN_LOCK_STUCK",
]
Mode = Literal["run", "decide-only", "spike", "demo", "preflight"]

# Runs after the str check, so `identifier` only ever sees a str or None
# (https://docs.pydantic.dev/latest/concepts/validators/#field-after-validator).
Identifier = Annotated[str, AfterValidator(identifier)]
Count = Annotated[int, Field(ge=0)]


class _Line(BaseModel):
    # extra="forbid": no field beyond the contract; validate_assignment: the
    # run updates RunSummary's counts in place and they are checked too
    # (https://docs.pydantic.dev/latest/api/config/).
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Note(_Line):
    note_id: Identifier
    outcome: Literal["booked", "skipped", "untouched", "partial"]
    reason: Identifier | None = None
    field: Identifier | None = None
    po_number: Identifier | None = None
    pln: Identifier | None = None
    task_id: Identifier | None = None
    tokens_in: Count = 0
    tokens_out: Count = 0
    cost_aud: float = Field(0.0, ge=0)


class Pool(_Line):
    """The Note ids of the Note Pool rows a run read, in the list's order
    (decisions, 11 Dec 2026, pool Note ids): ids only, no other cell."""

    note_ids: list[Identifier]


class AddressDiffers(_Line):
    """A booked Note whose PDF has another lot or street number than MySys
    (B1; decisions, 17 Dec 2026): which of them, never a value."""

    note_id: Identifier
    fields: list[AddressField]


class Alert(_Line):
    note_id: Identifier | None = None
    step: Identifier | None = None
    detail: str


class SecretCheck(_Line):
    name: SecretName
    status: SecretStatus


class RunSummary(_Line):
    # run_id stays the first key: the Mac Mini wrapper reads it from there.
    run_id: str = Field(pattern=r"^\d{8}T\d{6}Z-[0-9a-f]{4}$")
    site: Literal["test", "live"] | None = None
    # The run's client, B1's too (9.5; decisions, 23 Nov 2026, separate run).
    client: Literal["b1", "summit", "summit_variation"] | None = None
    mode: Mode | None = None
    seen: Count = 0
    eligible: Count = 0
    booked: Count = 0
    skipped: Count = 0
    partial: Count = 0
    duration_s: Count = 0
    tokens_in: Count = 0
    tokens_out: Count = 0
    cost_aud: float = Field(0.0, ge=0)
    exit_code: int = 0


def _emit(line: str) -> None:
    # flush: the Mac Mini wrapper appends stdout to runs.log as it comes.
    print(line, flush=True)


def _json(model: BaseModel) -> str:
    # json.dumps' default separators give the contract's `{"a": 1, "b": 2}`.
    return json.dumps(model.model_dump(mode="json"))


def info(message: InfoMessage, **counts: int) -> None:
    """A fixed template; `counts` fill its {placeholders} and must be ints."""
    if message not in get_args(InfoMessage):
        raise ValueError("INFO message is not a fixed template")
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("INFO fill-ins must be counts")
    _emit(f"INFO  {message.format(**counts)}")


def note(line: Note) -> None:
    _emit(f"NOTE  {_json(line)}")


def pool(line: Pool) -> None:
    _emit(f"POOL  {_json(line)}")


def ignored(line: Pool) -> None:
    """Agent 3's older copies still in the pool (15 Dec 2026): ids only."""
    _emit(f"INFO  older copies ignored, in the pool: {_json(line)}")


def copy_solved(line: Pool) -> None:
    """One older copy Agent 3 Linked and Solved (15 Dec 2026): its id."""
    _emit(f"INFO  older copy linked and solved: {_json(line)}")


def address_differs(line: AddressDiffers) -> None:
    """For a person, not an alert: correct MySys or ask the builder."""
    _emit("INFO  booked with another lot or street number than MySys: " + _json(line))


def alert(kind: AlertKind, line: Alert) -> None:
    if kind not in get_args(AlertKind):
        raise ValueError("unknown ALERT kind")
    _emit(f"ALERT {kind} {_json(line)}")


def secret_check(line: SecretCheck) -> None:
    _emit(f"SECRET {_json(line)}")


def run_summary(line: RunSummary) -> None:
    """Always the run's last line (cli.main)."""
    _emit(f"RUN_SUMMARY {_json(line)}")


def ask(step: AskStep) -> bool:
    """The demo's prompt: True only for a bare Enter. "n", anything else and
    end of input (stdin closed or piped empty) all stop."""
    if step not in get_args(AskStep):
        raise ValueError("prompt step is not a fixed template")
    print(f"NEXT  {step} [Enter / n] ", end="", flush=True)
    return sys.stdin.readline() in ("\n", "\r\n")
