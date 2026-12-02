"""The write path as a client choice and the job of one or two Notes (task
10.3; tasks/plan.md Phase V; SPEC.md -> Agent 3: Summit variations, Two
Notes per job, The take and the writes).

The client interface (`core/client.py`) hands the run loop jobs, not Notes:
B1 and Summit a job of one Note each, newest first by Note ID as before
(decisions, 10 Nov 2026, newest first); Agent 3 a job of two Notes, Note A
(the PO, the Note its NOTE line names) and Note B (the request), paired by
its own rule (10.5) and in its own order (latest sent Note A first, A3-5),
which the run loop keeps. Each client names its write path: B1 and Summit
the shared W1-W5 booker ("task"), Agent 3 the Variation booker
("variation", built in 10.10). The run loop refuses, before any login, a
write path no client names and the Variation path for a client that can't
decide a job of two Notes; right after the Note Pool read, before any Note
is opened, a job of two Notes on the task path. Agent 3's own run of two
Notes (10.9) is tests/test_summit_variation_run.py's. The spike, the list
read only, counts a job of two Notes once.

B1's and Summit's runs are pinned unchanged by their own offline tests.
Here the run loop runs for real on the offline fake MySys
(tests/fakes/mysys.py); the client that hands it two-Note jobs is a stub at
the client seam (B1's rules, then a stand-in pairing), which decides one
Note at a time as B1 does. Values are
fake; expected values are written out from SPEC.md and the plan.
"""

import argparse
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from fakes.mysys import (
    SUMMIT_MAILBOX,
    SUMMIT_SENDER,
    FakeMySys,
    FakeNote,
    install,
    row,
    summit_row,
    summit_title,
)

from po_agent.b1.client import B1Client
from po_agent.core import output, run
from po_agent.core.client import EligibleNote, Job
from po_agent.core.config import CONFIG_DIR, load_config, parse_client
from po_agent.core.errors import ConfigError
from po_agent.summit.client import SummitClient

RUN_ID = "20261201T010203Z-abcd"
AT_1000_PERTH = datetime(2026, 11, 25, 2, 0, tzinfo=UTC)  # a Wednesday


def b1() -> B1Client:
    return B1Client(load_config("test", CONFIG_DIR))


def summit() -> SummitClient:
    with open(CONFIG_DIR / "clients" / "summit.toml", "rb") as file:
        data = tomllib.load(file)
    data.update(source_filter=SUMMIT_MAILBOX, sender=SUMMIT_SENDER)
    return SummitClient(
        load_config("live", CONFIG_DIR), parse_client(data), AT_1000_PERTH
    )


# --- the job --------------------------------------------------------------------


def test_a_job_of_one_note_has_no_request() -> None:
    note = EligibleNote(note_id="300001", internal_no="2600001B")

    assert Job(note).request_note is None
    assert Job(note).note == note


def test_a_job_s_request_is_never_its_own_note() -> None:
    # One Note as both Note A and Note B would be taken twice (10.9).
    note = EligibleNote(note_id="462001", internal_no="123456")
    same = EligibleNote(note_id="462001", internal_no="654321")

    with pytest.raises(ValueError):
        Job(note, request_note=same)


def test_a_job_s_request_is_another_note() -> None:
    note = EligibleNote(note_id="462002", internal_no="123456")
    request = EligibleNote(note_id="462001", internal_no="123456")

    assert Job(note, request_note=request).request_note == request


# --- B1 and Summit: one Note per job, newest first, the W1-W5 booker -------------


def test_b1_s_jobs_are_one_note_each_newest_first_by_note_id() -> None:
    # 99998 is the oldest: a Note ID compares as a number, not as text
    # (decisions, 10 Nov 2026, newest first); 300007 a person has.
    rows = (
        row("99998", "2600998B"),
        row("300001", "2600001B"),
        row("300007", "2600007B", assignee="<a person>"),
        row("300010", "2600010B"),
    )

    assert b1().jobs(rows) == (
        Job(EligibleNote(note_id="300010", internal_no="2600010B")),
        Job(EligibleNote(note_id="300001", internal_no="2600001B")),
        Job(EligibleNote(note_id="99998", internal_no="2600998B")),
    )


def test_summit_s_jobs_are_one_note_each_newest_first_by_note_id() -> None:
    # The project is searched by the PO before its first "/" (SPEC.md ->
    # Client 2, Decision checks); 462003 a person has.
    rows = (
        summit_row("462001", title=summit_title("111111/020/01")),
        summit_row("462010", title=summit_title("222222/020/01")),
        summit_row("462003", title=summit_title("333333/020/01"), assignee="Fake"),
        summit_row("99999", title=summit_title("444444/020/01")),
    )

    assert summit().jobs(rows) == (
        Job(EligibleNote(note_id="462010", internal_no="222222")),
        Job(EligibleNote(note_id="462001", internal_no="111111")),
        Job(EligibleNote(note_id="99999", internal_no="444444")),
    )


def test_no_eligible_row_is_no_job() -> None:
    assert b1().jobs(()) == ()
    assert summit().jobs(()) == ()


@pytest.mark.parametrize("client", [b1, summit])
def test_b1_and_summit_book_on_the_shared_task_path(client) -> None:
    # Plan 10.3: B1 and Summit keep the shared W1-W5 booker.
    assert client().write_path() == "task"


# --- the run loop with a job of two Notes ------------------------------------------


@dataclass(frozen=True)
class Paired(B1Client):
    """A stub at the client seam: B1's list rule, then the two eligible
    Notes of each internal number are one job (the newer one its `note`,
    the older its `request_note`), a stand-in for Agent 3's pairing (10.5), kept
    in the list's order; `path` is the write path it names."""

    path: str = "task"

    def jobs(self, rows):
        found = self.eligible(rows)
        jobs = []
        for note in found:
            pair = [other for other in found if other.internal_no == note.internal_no]
            if len(pair) == 1:
                jobs.append(Job(note))
            elif note is pair[0]:
                jobs.append(Job(pair[1], request_note=note))
        return tuple(jobs)

    def write_path(self):
        return self.path


def fake(env, tmp_path, listed: tuple[tuple[str, str], ...]) -> FakeMySys:
    """Each (Note ID, internal number) listed once, in the pool, no PDF."""
    return install(
        env,
        FakeMySys(
            notes={note_id: FakeNote(no, names=()) for note_id, no in listed},
            rows=tuple(row(note_id, no) for note_id, no in listed),
            config_dir=tmp_path / "config",
            logs_dir=tmp_path / "logs",
        ),
    )


def summary() -> output.RunSummary:
    return output.RunSummary(run_id=RUN_ID, site="test", client="b1", mode="run")


def start(mode: str, client: Paired, tmp_path, report: output.RunSummary) -> int:
    """The run loop itself, on the test site's profile (`env`'s copy)."""
    config = load_config("test", tmp_path / "config")
    _, username, password = run.account(config, None)
    credentials = {username: "fake-user", password: "fake-password"}
    options = argparse.Namespace(headed=False, slow_mo=0)
    if mode == "spike":
        return run.spike(config, client, credentials, options, report)
    downloads = tmp_path / "downloads"
    if mode == "decide-only":
        return run.decide_only(
            config, client, credentials, options, report, downloads, None
        )
    return run.book_run(
        config,
        client,
        credentials,
        options,
        report,
        downloads,
        None,
        tmp_path / "config",
    )


# Two Notes for 2600001B (one job), one for 2600002B, in list order.
PAIR = (
    ("300003", "2600002B"),
    ("300002", "2600001B"),
    ("300001", "2600001B"),
)


def test_the_spike_counts_a_job_of_two_notes_once(env, tmp_path, capsys) -> None:
    # SPEC.md -> Agent 3 (10.5): the spike's eligible count counts pairs.
    fake(env, tmp_path, PAIR)
    report = summary()

    code = start("spike", Paired(load_config("test", CONFIG_DIR)), tmp_path, report)

    assert code == 0
    assert (report.seen, report.eligible) == (3, 2)
    assert "note pool read: 3 rows, 2 eligible" in capsys.readouterr().out


@pytest.mark.parametrize("mode", ["decide-only", "run"])
def test_a_job_of_two_notes_stops_before_any_note_is_opened(
    env, tmp_path, mode
) -> None:
    # On the task path (the W1-W5 booker books one Note): refused after
    # the list read, before any Note is found again, even the newer job of
    # one Note ahead of it.
    mysys = fake(env, tmp_path, PAIR)

    with pytest.raises(ConfigError, match="^two-Note job not built$"):
        start(mode, Paired(load_config("test", CONFIG_DIR)), tmp_path, summary())

    assert mysys.reads == 1
    assert not [call for call in mysys.calls if call.startswith("find_again")]
    assert all(note.taken == 0 for note in mysys.notes.values())


@pytest.mark.parametrize("mode", ["decide-only", "run"])
@pytest.mark.parametrize("path", ["variation", "compaction"])
def test_a_path_the_client_cannot_run_stops_before_any_login(
    env, tmp_path, mode, path
) -> None:
    # The Variation path needs a client that decides a job of two Notes
    # (Agent 3's, 10.9); this stub decides one Note at a time. Refused
    # before the browser opens, as a client that refuses its filters (the
    # 9.4 review's guard). Fail closed: a path no client names
    # ("compaction") is refused too (mutant M14).
    mysys = fake(env, tmp_path, (("300001", "2600001B"),))
    client = Paired(load_config("test", CONFIG_DIR), path=path)

    with pytest.raises(ConfigError, match="^Variation booker not built$"):
        start(mode, client, tmp_path, summary())

    assert mysys.calls == []


def test_the_spike_reads_the_list_on_the_variation_path(env, tmp_path) -> None:
    # The spike writes nothing and books nothing: its list read runs on any
    # write path (SPEC.md -> Agent 3, testing and go-live: V.2 spike).
    fake(env, tmp_path, PAIR)
    client = Paired(load_config("test", CONFIG_DIR), path="variation")
    report = summary()

    assert start("spike", client, tmp_path, report) == 0
    assert report.eligible == 2
