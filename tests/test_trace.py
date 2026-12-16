"""The safe trace (task 7.3): core/trace.py, offline.

Each event has only run_id, ts, note_id, step, name (a check or the guard's
mapped control name), outcome (pass, fail, a skip reason or an error type)
and duration_ms. A value outside its closed type is dropped (None) when the
event is written. One file per day, <trace_dir>/<YYYY-MM-DD>.jsonl (the
date in the run window's time zone); files older than 90 days are deleted at
run start. The trace is on only when `trace_dir` is set in config and its
parent folder exists (the Mac Mini wrapper makes ~/Library/Logs/po-agent);
it never changes the run output.

The driver is seam 2's fake MySys (tests/fakes/mysys.py); the decision
engine and both PDF readers run for real on its fake PDF. The clock is a
fake patched in as `controls.now`. Values are fake.
"""

import json
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

import keyring
import pytest
from fakes.mysys import CLEAN, FakeNote
from keyring.backends.null import Keyring as NullKeyring
from pydantic import ValidationError

from po_agent import cli
from po_agent.core import controls, run, trace
from po_agent.core.config import CONFIG_DIR, load_config

KEYS = {"run_id", "ts", "note_id", "step", "name", "outcome", "duration_ms"}
MONDAY_10_PERTH = datetime(2026, 11, 2, 2, 0, tzinfo=UTC)
TODAY = "2026-11-02"  # Perth date of MONDAY_10_PERTH
ADDRESS = CLEAN.lookup.address
BODY = CLEAN.note.body
# The fake PDF's text lines that aren't a bare identifier.
PDF_LINES = [line for line in CLEAN.pypdf_text.splitlines() if " " in line.strip()]


class LeakyError(Exception):
    """A MySys-side error whose message quotes page values."""

    def __init__(self, _detail: str) -> None:
        super().__init__(f"{ADDRESS} | {BODY} | {PDF_LINES[0]}")


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Fake secrets, temp, logs and config under tmp_path; the trace folder's
    parent exists; the clock at Monday 10:00 Perth."""
    monkeypatch.setenv("PO_AGENT_MYSYS_TEST_USERNAME", "fake-user")
    monkeypatch.setenv("PO_AGENT_MYSYS_TEST_PASSWORD", "fake-password")
    previous = keyring.get_keyring()
    keyring.set_keyring(NullKeyring())
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(cli, "LOGS_DIR", tmp_path / "logs")
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (tmp_path / "po-agent").mkdir()
    write_config(config_dir, tmp_path / "po-agent" / "trace")
    monkeypatch.setattr(cli, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(controls, "now", lambda: MONDAY_10_PERTH)
    yield monkeypatch
    keyring.set_keyring(previous)


def write_config(config_dir: Path, trace_dir: Path, **changes: str) -> None:
    lines = (CONFIG_DIR / "test.toml").read_text("utf-8").splitlines()
    toml = "\n".join(x for x in lines if not x.startswith("trace_dir"))
    for old, new in changes.items():
        assert old in toml
        toml = toml.replace(old, new)
    toml += f'\ntrace_dir = "{trace_dir.as_posix()}"\n'
    (config_dir / "test.toml").write_text(toml, "utf-8")


# `mysys` is tests/conftest.py's; it uses this module's `env`.


def stdout_of(capsys) -> list[str]:
    captured = capsys.readouterr()
    assert captured.err == ""
    return captured.out.splitlines()


def trace_file(tmp_path) -> Path:
    return tmp_path / "po-agent" / "trace" / f"{TODAY}.jsonl"


def events_of(tmp_path) -> list[dict]:
    text = trace_file(tmp_path).read_text("utf-8")
    return [json.loads(line) for line in text.splitlines()]


def named(events: list[dict]) -> list[tuple]:
    return [(e["note_id"], e["step"], e["name"], e["outcome"]) for e in events]


# --- what an event holds ---------------------------------------------------------


def test_a_run_traces_only_allowlisted_fields_and_no_page_value(
    mysys, capsys, tmp_path
):
    mysys(
        {
            "300002": FakeNote("2600001B"),  # PROCEED -> DECIDE_ONLY
            # The error's message quotes the address, the Note body and PDF
            # text; the Note is taken, so it is returned, then the run stops.
            "300001": FakeNote("2600002B", fail_at="names", fail_with=LeakyError),
        }
    )

    # --detailed-log too: its traceback (which quotes the message) stays
    # out of the trace.
    code = cli.main(["run", "--site", "test", "--decide-only", "--detailed-log"])

    run_id = json.loads(stdout_of(capsys)[-1].removeprefix("RUN_SUMMARY "))["run_id"]
    assert code == 1
    raw = trace_file(tmp_path).read_text("utf-8")
    for value in (ADDRESS, BODY, *PDF_LINES, "fake-user", "fake-password"):
        assert value not in raw
    assert "Traceback" not in raw
    events = events_of(tmp_path)
    assert all(set(e) == KEYS for e in events)
    assert {e["run_id"] for e in events} == {run_id}
    assert all(e["ts"].endswith("+00:00") for e in events)
    assert all(type(e["duration_ms"]) is int and e["duration_ms"] >= 0 for e in events)
    steps = named(events)
    assert ("300002", "2", "assignee_check", "pass") in steps
    assert ("300002", "decide", "decision", "DECIDE_ONLY") in steps
    assert ("300001", None, "error", "LeakyError") in steps
    # The run's last event: how it ended, as reported.
    assert steps[-1] == ("300001", None, "run_end", "UnexpectedScreen")


def test_a_partial_write_is_traced_with_its_step(mysys, capsys, tmp_path):
    mysys(
        {"300001": FakeNote("2600001B", fail_at="confirm_hold", fail_with=RuntimeError)}
    )

    assert cli.main(["run", "--site", "test"]) == 1

    stdout_of(capsys)
    steps = named(events_of(tmp_path))
    assert ("300001", "W3", "error", "PartialWrite") in steps
    assert steps[-1] == ("300001", "W3", "run_end", "PartialWrite")


def test_a_stop_after_submit_names_its_cause_in_the_alert_and_the_trace(
    mysys, capsys, tmp_path
):
    # The live W4 stop of 16 Dec 2026 (issue 345) said only "Note not linked
    # and solved": nothing named the click that failed.
    mysys({"300001": FakeNote("2600001B", fail_at="link")})  # "fake failure"

    assert cli.main(["run", "--site", "test"]) == 1

    (alert,) = [x for x in stdout_of(capsys) if x.startswith("ALERT ")]
    assert alert == (
        'ALERT PARTIAL_WRITE {"note_id": "300001", "step": "W4", "detail": '
        '"Note not linked and solved (step=W4, note_id=300001, reason=FAKE_FAILURE)"}'
    )
    (error,) = [e for e in events_of(tmp_path) if e["name"] == "error"]
    assert error["outcome"] == "PartialWrite"
    assert error["reason"] == "FAKE_FAILURE"
    assert set(error) == KEYS | {"reason"}
    others = [e for e in events_of(tmp_path) if e["name"] != "error"]
    assert all("reason" not in e for e in others)


def test_a_reason_that_is_not_one_fixed_word_is_dropped(tmp_path):
    log = trace.Trace("20261102T010203Z-abcd")
    log.start(tmp_path, date(2026, 11, 2))

    for reason in (ADDRESS, "pln_10001", "<redacted>", "GUARD_ACTION_FAILED"):
        log.event(
            note_id="300001",
            step="W4",
            name="error",
            outcome="PartialWrite",
            reason=reason,
        )

    lines = (tmp_path / "2026-11-02.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(line).get("reason") for line in lines] == [
        None,
        None,
        None,
        "GUARD_ACTION_FAILED",
    ]


def test_a_run_that_finishes_ends_with_run_end_pass(mysys, capsys, tmp_path):
    mysys({})

    assert cli.main(["run", "--site", "test", "--decide-only"]) == 0

    stdout_of(capsys)
    assert named(events_of(tmp_path))[-1] == (None, None, "run_end", "pass")


def test_values_outside_the_closed_type_are_dropped_when_written(tmp_path):
    log = trace.Trace("20261102T010203Z-abcd")
    log.start(tmp_path, date(2026, 11, 2))

    log.event(note_id=ADDRESS, step=BODY, name=PDF_LINES[0], outcome=ADDRESS)
    log.event(note_id="300001", step="W3", name="confirm_hold", outcome="fail")

    lines = (tmp_path / "2026-11-02.jsonl").read_text("utf-8").splitlines()
    first, second = (json.loads(line) for line in lines)
    assert (first["note_id"], first["step"], first["name"], first["outcome"]) == (
        None,
        None,
        None,
        None,
    )
    assert (second["note_id"], second["step"], second["name"], second["outcome"]) == (
        "300001",
        "W3",
        "confirm_hold",
        "fail",
    )
    fields = {k: v for k, v in second.items() if k != "ts"}
    with pytest.raises(ValidationError):
        trace.TraceEvent(**fields, ts=second["ts"], detail=ADDRESS)


# --- where it goes, and what it doesn't change -----------------------------------


def test_the_mac_mini_trace_folder_is_in_the_test_config():
    assert load_config("test", CONFIG_DIR).trace_dir == "~/Library/Logs/po-agent/trace"


def test_no_trace_without_the_parent_folder_and_the_run_output_is_the_same(
    mysys, capsys, tmp_path
):
    notes = {"300001": FakeNote("2600001B"), "300002": FakeNote("2600002B", names=())}

    def outputs() -> list[str]:
        mysys({k: FakeNote(v.internal_no, names=v.names) for k, v in notes.items()})
        cli.main(["run", "--site", "test", "--decide-only"])
        lines = stdout_of(capsys)
        summary = json.loads(lines[-1].removeprefix("RUN_SUMMARY "))
        summary.pop("run_id")
        summary.pop("duration_s")
        return [*lines[:-1], json.dumps(summary)]

    traced = outputs()
    assert trace_file(tmp_path).exists()
    # The laptop and CI: the trace folder's parent isn't there.
    missing = tmp_path / "missing" / "trace"
    write_config(tmp_path / "config", missing)
    untraced = outputs()

    assert not (tmp_path / "missing").exists()
    assert traced == untraced


def test_files_older_than_90_days_are_deleted_at_run_start(mysys, capsys, tmp_path):
    folder = tmp_path / "po-agent" / "trace"
    folder.mkdir()
    kept = folder / "2026-08-04.jsonl"  # 90 days before 2026-11-02
    old = folder / "2026-08-03.jsonl"  # 91 days
    other = folder / "notes.txt"  # not a trace file: left alone
    for path in (kept, old, other):
        path.write_text("{}\n", "utf-8")
    mysys({})

    assert cli.main(["run", "--site", "test", "--decide-only"]) == 0

    stdout_of(capsys)
    assert kept.exists() and other.exists()
    assert not old.exists()
    assert trace_file(tmp_path).exists()


# --- the trace never stops a run (7.3 review) -------------------------------------


def test_opening_guard_actions_are_traced_at_step_0_without_a_note(
    env, mysys, capsys, tmp_path
):
    fake = mysys({})
    login = fake.login

    def guarded_login(guard, page, username, password):
        login(guard, page, username, password)
        guard.history.append(("login_submit", "done"))  # as guard.act records it

    env.setattr(run.driver, "login", guarded_login)

    assert cli.main(["run", "--site", "test", "--decide-only"]) == 0

    stdout_of(capsys)
    assert (None, "0", "login_submit", "pass") in named(events_of(tmp_path))


def test_a_trace_that_cannot_be_set_up_or_written_leaves_the_run_unchanged(
    env, mysys, capsys, tmp_path
):
    parent = tmp_path / "po-agent"
    is_dir = Path.is_dir

    def unsearchable(self):
        if self == parent:
            raise PermissionError("fake: parent not searchable")
        return is_dir(self)

    mysys({})
    with env.context() as patch:
        patch.setattr(Path, "is_dir", unsearchable)
        assert cli.main(["run", "--site", "test", "--decide-only"]) == 0
    first = stdout_of(capsys)

    # An undeletable old file and an unwritable day file: no trace, same run.
    folder = parent / "trace"
    (folder / "2026-01-01.jsonl").mkdir(parents=True)
    trace_file(tmp_path).mkdir()
    assert cli.main(["run", "--site", "test", "--decide-only"]) == 0
    second = stdout_of(capsys)

    for lines in (first, second):
        assert not [x for x in lines if x.startswith("ALERT")]
        assert json.loads(lines[-1].removeprefix("RUN_SUMMARY "))["exit_code"] == 0


# --- older copies Agent 3 ignores (Joey, 15 Dec 2026) -------------------------


def test_superseded_notes_are_read_back_from_every_day_s_file(tmp_path):
    folder = tmp_path / "trace"
    earlier = trace.Trace("20260901T020000Z-aaaa")
    earlier.start(folder, date(2026, 9, 1))
    assert earlier.supersede(["500001", "500002"])
    later = trace.Trace("20261102T020000Z-bbbb")
    later.start(folder, date(2026, 11, 2))

    assert later.superseded() == {"500001", "500002"}


def test_marks_in_a_file_with_damaged_bytes_are_not_known(tmp_path):
    # The damaged line could be a mark: never dropped silently.
    folder = tmp_path / "trace"
    the_trace = trace.Trace("20261102T020000Z-aaaa")
    the_trace.start(folder, date(2026, 11, 2))
    assert the_trace.supersede(["500001"])
    with open(folder / "2026-11-01.jsonl", "wb") as file:
        file.write(b'{"name":"superseded","note_id":"5000\xff\n')

    assert the_trace.superseded() is None
    assert not the_trace.supersede(["500002"])


def test_an_old_file_with_damaged_bytes_is_kept(tmp_path):
    old = old_marks(tmp_path / "trace")
    old.write_bytes(old.read_bytes().replace(b"500001", b"5000\xff1"))
    later = trace.Trace("20261102T020000Z-bbbb")
    later.start(tmp_path / "trace", date(2026, 11, 2))

    assert old.exists()
    assert later.superseded() is None


def test_a_note_id_that_cannot_be_written_is_not_remembered(tmp_path):
    the_trace = trace.Trace("20261102T020000Z-aaaa")
    the_trace.start(tmp_path / "trace", date(2026, 11, 2))

    assert not the_trace.supersede(["500001", "not-an-id"])


def test_with_no_trace_nothing_is_known_or_remembered(tmp_path):
    the_trace = trace.Trace("20261102T020000Z-aaaa")
    the_trace.start(tmp_path / "missing" / "trace", date(2026, 11, 2))

    assert the_trace.superseded() is None
    assert not the_trace.supersede(["500001"])


def old_marks(folder: Path) -> Path:
    """A file with one mark, 91 days before 2 Nov 2026."""
    earlier = trace.Trace("20260803T020000Z-aaaa")
    earlier.start(folder, date(2026, 8, 3))
    assert earlier.supersede(["500001"])
    assert earlier.path is not None
    return earlier.path


def test_superseded_notes_outlive_their_file(tmp_path):
    # Whichever agent's run cleans up: the three share the folder.
    old = old_marks(tmp_path / "trace")
    later = trace.Trace("20261102T020000Z-bbbb")
    later.start(tmp_path / "trace", date(2026, 11, 2))

    assert not old.exists()
    assert later.superseded() == {"500001"}


def test_superseded_notes_outlive_a_second_90_days(tmp_path):
    old_marks(tmp_path / "trace")
    for day in (date(2026, 11, 2), date(2027, 2, 1), date(2027, 5, 3)):
        later = trace.Trace("20261102T020000Z-bbbb")
        later.start(tmp_path / "trace", day)

        assert later.superseded() == {"500001"}
        files = [path.name for path in (tmp_path / "trace").iterdir()]
        assert files == [f"{day}.jsonl"]


def disk_full(*args, **kwargs):
    raise OSError(28, "No space left on device")


def unreadable(path):
    raise OSError(5, "Input/output error")


def test_a_b1_run_s_cleanup_keeps_agent_3_s_marks(mysys, capsys, tmp_path):
    # Agent 3 may be paused: B1 and Summit clean up the same folder.
    old = old_marks(tmp_path / "po-agent" / "trace")
    mysys({})

    assert cli.main(["run", "--site", "test", "--decide-only"]) == 0

    stdout_of(capsys)
    assert not old.exists()
    marks = [e["note_id"] for e in events_of(tmp_path) if e["name"] == "superseded"]
    assert marks == ["500001"]


@pytest.mark.parametrize(
    ("name", "fails"), [("open", disk_full), ("_marks", unreadable)]
)
def test_marks_that_cannot_be_carried_over_keep_the_file_and_the_run_goes_on(
    name, fails, mysys, env, capsys, tmp_path
):
    old = old_marks(tmp_path / "po-agent" / "trace")
    mysys({})

    with env.context() as patch:
        patch.setattr(trace, name, fails, raising=False)
        assert cli.main(["run", "--site", "test", "--decide-only"]) == 0

    assert not [line for line in stdout_of(capsys) if line.startswith("ALERT")]
    assert old.exists()


def test_an_old_file_with_no_marks_is_deleted_with_nothing_carried_over(tmp_path):
    folder = tmp_path / "trace"
    earlier = trace.Trace("20260803T020000Z-aaaa")
    earlier.start(folder, date(2026, 8, 3))
    earlier.end(None)
    later = trace.Trace("20261102T020000Z-bbbb")

    later.start(folder, date(2026, 11, 2))

    assert list(folder.iterdir()) == []
