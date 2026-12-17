"""B1 books a Note whose lot or street number differs from MySys's, and says
so (Joey, 17 Dec 2026; decisions, 17 Dec 2026, B1 books a different lot or
street number), end to end and offline: `cli.main` run, the real run loop,
decision engine and readers on seam 2's fake MySys (tests/fakes/mysys.py).

The line is for a person, who corrects MySys or asks the builder: the Note
ID and which field, never a value, and not an ALERT. Values are fake.
"""

import json
import tempfile

import keyring
import pytest
from fakes.mysys import CLEAN, POOL, FakeMySys, FakeNote, install, row
from keyring.backends.null import Keyring as NullKeyring
from test_hold_recheck import MONDAY_10_PERTH

from po_agent import cli
from po_agent.core import controls
from po_agent.core.config import CONFIG_DIR

NOTE_ID = "300002"
LINE = (
    "INFO  booked with another lot or street number than MySys: "
    '{"note_id": "300002", "fields": ["lot"]}'
)


@pytest.fixture
def run_on(monkeypatch, tmp_path):
    """Runs `run --site test` on one Note whose project has this Address."""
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
    toml = (CONFIG_DIR / "test.toml").read_text("utf-8")
    (config_dir / "test.toml").write_text(toml, "utf-8")
    monkeypatch.setattr(cli, "CONFIG_DIR", config_dir)
    monkeypatch.setattr(controls, "now", lambda: MONDAY_10_PERTH)

    def run(address: str, *argv: str) -> FakeNote:
        lookup = CLEAN.lookup.model_copy(update={"address": address})
        note = FakeNote("2600001B", lookup=lookup)
        fake = FakeMySys(
            notes={NOTE_ID: note},
            rows=(row(NOTE_ID, note.internal_no),),
            config_dir=config_dir,
            logs_dir=tmp_path / "logs",
        )
        install(monkeypatch, fake)
        assert cli.main(["run", "--site", "test", *argv]) == 0
        return note

    yield run
    keyring.set_keyring(previous)


def note_of(lines: list[str]) -> dict:
    (line,) = [x for x in lines if x.startswith("NOTE ")]
    return json.loads(line.removeprefix("NOTE "))


def test_a_different_lot_is_booked_and_named_without_an_alert(run_on, capsys):
    run_on("Lot 124 (#45) Sample Lane Sampleville 6000 WA")

    out = capsys.readouterr().out
    lines = out.splitlines()
    booked = note_of(lines)
    assert (booked["note_id"], booked["outcome"]) == (NOTE_ID, "booked")
    assert lines.count(LINE) == 1
    assert "ALERT" not in out
    assert "Sample" not in out


def test_the_same_address_prints_no_such_line(run_on, capsys):
    run_on(CLEAN.lookup.address)

    out = capsys.readouterr().out
    assert note_of(out.splitlines())["outcome"] == "booked"
    assert "another lot" not in out


def test_a_different_lot_on_another_street_goes_back_to_the_pool(run_on, capsys):
    note = run_on("Lot 124 (#45) Other Lane Sampleville 6000 WA")

    out = capsys.readouterr().out
    skipped = note_of(out.splitlines())
    assert (skipped["outcome"], skipped["reason"]) == ("skipped", "ADDRESS_MISMATCH")
    assert note.assignee == POOL
    assert "another lot" not in out


def test_decide_only_books_nothing_so_prints_no_such_line(run_on, capsys):
    run_on("Lot 124 (#45) Sample Lane Sampleville 6000 WA", "--decide-only")

    out = capsys.readouterr().out
    assert note_of(out.splitlines())["reason"] == "DECIDE_ONLY"
    assert "another lot" not in out
