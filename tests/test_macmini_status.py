"""Tests for scripts/macmini_status.py, the read-only status command Joey runs
on the Mac Mini as `poagent` (ops-runbook section 2a): per client, the last
run, today's launchd slots against the runs in runs.log, today's ALERT kinds
and whether the launchd job is loaded; one overall OK / ATTENTION line and
exit 0 / 1.

Offline: runs.log is generated here with fake values only, the schedule comes
from the committed plists (or generated ones), and `launchctl` is a fake.
"""

import importlib.util
import json
import plistlib
import shutil
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PERTH = timezone(timedelta(hours=8))
B1_LABEL = "au.com.prompteng.po-agent"
SUMMIT_LABEL = "au.com.prompteng.po-agent.summit"
VARIATION_LABEL = "au.com.prompteng.po-agent.summit_variation"
MONDAY = date(2026, 11, 30)
SATURDAY = date(2026, 11, 28)

# Fake values that must never reach stdout (CLAUDE.md Must never 6).
SECRET_NOTE_ID = "9876543"
SECRET_PO = "FAKE1234B/048"
SECRET_PLN = "pln_99999"
SECRET_TASK = "777001"
SECRET_ADDRESS = "12 Fake Street, Nowhere"
SECRET_DETAIL = "detail text quoting the page"


@pytest.fixture(scope="module")
def st():
    # scripts/ isn't a package, so load the file directly.
    spec = importlib.util.spec_from_file_location(
        "macmini_status", ROOT / "scripts" / "macmini_status.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def at(hour: int, minute: int, second: int = 3, day: date = MONDAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=PERTH)


def header(when: datetime, client: str | None, mode="run", site="live") -> str:
    tail = f" {client}" if client else ""
    stamp = when.strftime("%Y-%m-%dT%H:%M:%S%z")
    return f"=== {stamp} macmini-run.sh {mode} {site}{tail} ==="


def summary(client: str, exit_code=0, booked=0, skipped=0, partial=0) -> str:
    fields = {
        "run_id": "20261130T000702Z-0a1b",
        "site": "live",
        "client": client,
        "mode": "run",
        "seen": 3,
        "eligible": 2,
        "booked": booked,
        "skipped": skipped,
        "partial": partial,
        "duration_s": 40,
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_aud": 0.0,
        "exit_code": exit_code,
    }
    return "RUN_SUMMARY " + json.dumps(fields)


NOTE_LINE = (
    'NOTE  {"note_id": "' + SECRET_NOTE_ID + '", "outcome": "booked", '
    '"po_number": "' + SECRET_PO + '", "pln": "' + SECRET_PLN + '", '
    '"task_id": "' + SECRET_TASK + '"}'
)


def skip_line(reason: str, outcome: str = "skipped") -> str:
    return (
        'NOTE  {"note_id": "' + SECRET_NOTE_ID + '", "outcome": "' + outcome + '", '
        '"reason": "'
        + reason
        + '", "field": "street", "po_number": "'
        + SECRET_PO
        + '"}'
    )


SKIP_LINE = skip_line("ADDRESS_MISMATCH")


def alert(kind: str) -> str:
    return (
        f'ALERT {kind} {{"note_id": "{SECRET_NOTE_ID}", "step": "W3", '
        f'"detail": "{SECRET_DETAIL} {SECRET_ADDRESS} (note_id={SECRET_NOTE_ID})"}}'
    )


def run(when: datetime, client: str, *, body=(), **summary_fields) -> list[str]:
    """One whole wrapper run as runs.log holds it (macmini-run.sh)."""
    return [
        header(when, None if client == "b1" else client),
        "wrapper: running production 0123456789ab",
        "INFO  logged in",
        *body,
        summary(client, **summary_fields),
    ]


def good_monday(
    b1_hours=(7, 8, 9, 10), summit_hours=(7, 8, 9, 10), variation_hours=(7, 8, 9, 10)
) -> list[str]:
    """Agent 3, Summit and B1 runs at these hours on Monday, each ended exit
    0, at the plists' minutes (Joey, 10 Dec 2026): Agent 3 at :05, Summit at
    :20, B1 at :40. B1's skip reason differs between runs, so no reason
    repeats in every run. The log ends with B1's 10:40 run, before the tests'
    usual 10:55 (every 10:xx slot due)."""
    lines: list[str] = []
    for hour in range(7, 18):
        if hour in variation_hours:
            lines += run(at(hour, 5), "summit_variation", booked=0, skipped=0)
        if hour in summit_hours:
            lines += run(at(hour, 20), "summit", booked=0, skipped=2)
        if hour in b1_hours:
            skip = skip_line("ADDRESS_MISMATCH" if hour == 7 else "NOT_B1")
            lines += run(
                at(hour, 40), "b1", body=[NOTE_LINE, skip], booked=1, skipped=1
            )
    return lines


def write_log(tmp_path: Path, lines: list[str]) -> Path:
    log = tmp_path / "runs.log"
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return log


def all_loaded(label: str) -> bool | None:
    return True


def status(st, tmp_path, lines, now, *, loaded=all_loaded, clients=None, plists=None):
    """Run main() on a generated runs.log; plists from the repo by default."""
    log = write_log(tmp_path, lines)
    argv = ["--log", str(log), "--plist-dir", str(plists or ROOT / "scripts")]
    kwargs = {"now": now, "job_loaded": loaded}
    if clients is not None:
        kwargs["clients"] = clients
    return st.main(argv, **kwargs)


def section(out: str, client: str) -> str:
    """The lines of one client's block in the output."""
    lines = out.splitlines()
    start = lines.index(client)
    block = []
    for line in lines[start + 1 :]:
        if not line.startswith("  "):
            break
        block.append(line)
    return "\n".join(block)


# --- the schedule comes from the plists, not from code -----------------------


def test_schedule_from_the_committed_plists(st):
    # Joey, 10 Dec 2026: Agent 3 at :05, Summit at :20, B1 at :40; and
    # 15 Dec 2026: Agent 3 once more at 17:50.
    b1 = st.slots_on(ROOT / "scripts" / f"{B1_LABEL}.plist", MONDAY)
    summit = st.slots_on(ROOT / "scripts" / f"{SUMMIT_LABEL}.plist", MONDAY)
    agent3 = st.slots_on(ROOT / "scripts" / f"{VARIATION_LABEL}.plist", MONDAY)
    assert b1 == [time(h, 40) for h in range(7, 18)]
    assert summit == [time(h, 20) for h in range(7, 18)]
    assert agent3 == [*(time(h, 5) for h in range(7, 18)), time(17, 50)]
    assert st.slots_on(ROOT / "scripts" / f"{B1_LABEL}.plist", SATURDAY) == []


# --- a good day ---------------------------------------------------------------


def test_good_day_is_ok_exit_0(st, tmp_path, capsys):
    code = status(st, tmp_path, good_monday(), at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 0
    assert out.splitlines()[-1].startswith("overall: OK")
    b1 = section(out, "b1")
    assert "last run:     2026-11-30 10:40, exit 0, booked 1, skipped 1" in b1
    assert "slots today:  4 of 4 due ran" in b1
    assert "missed:       none" in b1
    assert "alerts today: none" in b1
    assert "launchd job:  loaded" in b1
    summit = section(out, "summit")
    assert "last run:     2026-11-30 10:20, exit 0, booked 0, skipped 2" in summit
    assert "slots today:  4 of 4 due ran" in summit


def test_slot_not_yet_due_and_a_run_going_on_are_not_attention(st, tmp_path, capsys):
    # 10:45: the 10:40 run started and has no summary yet; its slot isn't due.
    lines = good_monday(b1_hours=(7, 8, 9))
    lines += [header(at(10, 40), None), "wrapper: running production 0123456789ab"]
    code = status(st, tmp_path, lines, at(10, 45, 0))
    out = capsys.readouterr().out
    assert code == 0, out
    assert "running since 2026-11-30 10:40" in section(out, "b1")
    assert "3 of 3 due ran" in section(out, "b1")


# --- what makes ATTENTION -----------------------------------------------------


def test_missed_slot_is_attention_exit_1(st, tmp_path, capsys):
    lines = good_monday(summit_hours=(7, 8, 10))
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    summit = section(out, "summit")
    assert "slots today:  3 of 4 due ran" in summit
    assert "missed:       09:20" in summit
    assert "missed:       none" in section(out, "b1")
    assert out.splitlines()[-1].startswith("overall: ATTENTION")
    assert "summit" in out.splitlines()[-1]


def test_alert_kinds_and_non_zero_exit_are_attention(st, tmp_path, capsys):
    lines = good_monday()
    lines += run(
        at(11, 40),
        "b1",
        body=[NOTE_LINE, alert("HOLD_LOST"), alert("PARTIAL_WRITE")],
        exit_code=1,
        booked=1,
        partial=1,
    )
    code = status(st, tmp_path, lines, at(11, 45, 0))
    out = capsys.readouterr().out
    assert code == 1
    b1 = section(out, "b1")
    assert "exit 1" in b1
    assert "partial 1" in b1
    assert "alerts today: HOLD_LOST x1, PARTIAL_WRITE x1" in b1
    assert "alerts today: none" in section(out, "summit")


def test_job_not_loaded_is_attention(st, tmp_path, capsys):
    def summit_unloaded(label: str) -> bool | None:
        return label != SUMMIT_LABEL

    code = status(st, tmp_path, good_monday(), at(10, 55, 0), loaded=summit_unloaded)
    out = capsys.readouterr().out
    assert code == 1
    assert "launchd job:  NOT loaded" in section(out, "summit")
    assert "launchd job:  loaded" in section(out, "b1")


def test_job_state_unknown_is_attention(st, tmp_path, capsys):
    code = status(st, tmp_path, good_monday(), at(10, 55, 0), loaded=lambda label: None)
    out = capsys.readouterr().out
    assert code == 1
    assert "launchd job:  unknown" in section(out, "b1")
    # Only a job launchd says is not loaded goes unscheduled: unknown counts.
    assert "slots today:  4 of 4 due ran" in section(out, "b1")


def test_a_job_not_loaded_has_no_slots_due_or_missed(st, tmp_path, capsys):
    # 7 Dec 2026: Agent 3, not loaded on purpose until go-live step V.5,
    # showed "missed 07:50, 08:50, 09:50" from the repo copy of its plist.
    # Summit's plist is in LaunchAgents but its job was unloaded at 08:00.
    plists = tmp_path / "LaunchAgents"
    plists.mkdir()
    for label in (B1_LABEL, SUMMIT_LABEL):
        shutil.copy(ROOT / "scripts" / f"{label}.plist", plists / f"{label}.plist")

    def b1_only(label: str) -> bool | None:
        return label == B1_LABEL

    lines = good_monday(summit_hours=(7,), variation_hours=())
    code = status(st, tmp_path, lines, at(10, 55, 0), loaded=b1_only, plists=plists)
    out = capsys.readouterr().out
    assert code == 1
    for client in ("summit", "summit_variation"):
        block = section(out, client)
        assert "launchd job:  NOT loaded" in block
        assert "slots today:  not scheduled (job not loaded)" in block
        assert "missed:       none" in block
        assert "status:       ATTENTION - job not loaded" in block
        assert "due ran" not in block
    assert "slots today:  4 of 4 due ran" in section(out, "b1")


def status_since(st, tmp_path, lines, now, since: str) -> int:
    log = write_log(tmp_path, lines)
    argv = ["--log", str(log), "--plist-dir", str(ROOT / "scripts"), "--since", since]
    return st.main(argv, now=now, job_loaded=all_loaded)


def test_since_leaves_out_slots_before_the_job_was_reloaded(st, tmp_path, capsys):
    # 7 Dec 2026: Summit unloaded, then loaded again just after its 09:xx
    # slot; its earlier slots showed as missed.
    lines = good_monday(summit_hours=(10,), variation_hours=(10,))
    code = status_since(st, tmp_path, lines, at(10, 55, 0), "09:21")
    out = capsys.readouterr().out
    assert code == 0, out
    summit = section(out, "summit")
    assert "slots today:  1 of 1 due ran (11 today: 07:20 to 17:20, " in summit
    assert "counted from 09:21 (--since)" in summit
    assert "missed:       none" in summit
    assert "slots today:  2 of 2 due ran" in section(out, "b1")  # 09:40, 10:40
    assert out.splitlines()[-1] == "overall: OK"


def test_since_counts_a_slot_at_that_minute(st, tmp_path, capsys):
    lines = good_monday(summit_hours=(10,), variation_hours=(10,))
    code = status_since(st, tmp_path, lines, at(10, 55, 0), "09:20")
    out = capsys.readouterr().out
    assert code == 1
    summit = section(out, "summit")
    assert "slots today:  1 of 2 due ran" in summit
    assert "missed:       09:20" in summit


@pytest.mark.parametrize("bad", ["9.30", "24:00", "09:60", "930", "", "09:30:00"])
def test_since_refuses_a_time_that_is_not_hh_mm(st, tmp_path, capsys, bad):
    with pytest.raises(SystemExit) as stopped:
        status_since(st, tmp_path, good_monday(), at(10, 45, 0), bad)
    assert stopped.value.code == 2


def test_wrapper_failures_set_the_last_run(st, tmp_path, capsys):
    lines = good_monday()
    # Summit 11:20: killed at the limit after an alert; B1 11:40: setup failed.
    lines += [
        header(at(11, 20), "summit"),
        "wrapper: running production 0123456789ab",
        alert("UNEXPECTED_SCREEN"),
        "wrapper: agent killed at the 1200s limit",
    ]
    lines += [
        header(at(11, 40), None),
        "wrapper: setup failed (git fetch), agent not run",
    ]
    code = status(st, tmp_path, lines, at(11, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    assert "2026-11-30 11:40, exit 2, setup failed (git fetch)" in section(out, "b1")
    summit = section(out, "summit")
    assert "2026-11-30 11:20, exit 1, killed at the time limit" in summit
    assert "alerts today: UNEXPECTED_SCREEN x1" in summit


def test_wrapper_warnings_today_are_attention(st, tmp_path, capsys):
    lines = good_monday() + ["wrapper: alert issue not opened"]
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    assert "wrapper:      alert issue not opened x1" in section(out, "b1")
    assert "wrapper:      none" in section(out, "summit")


def test_enabled_false_counts_as_a_run_and_is_ok(st, tmp_path, capsys):
    lines = good_monday(summit_hours=(7, 8, 9), b1_hours=(7, 8, 9))
    lines += [
        header(at(10, 20), "summit"),
        "wrapper: enabled = false on main, agent not run",
    ]
    skip = skip_line("NOT_B1")
    lines += run(at(10, 40), "b1", body=[NOTE_LINE, skip], booked=1, skipped=1)
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 0, out
    assert "2026-11-30 10:20, exit 0, not run (enabled = false on main)" in section(
        out, "summit"
    )


def test_missing_runs_log_is_attention(st, tmp_path, capsys):
    code = st.main(
        ["--log", str(tmp_path / "none.log"), "--plist-dir", str(ROOT / "scripts")],
        now=at(10, 55, 0),
        job_loaded=all_loaded,
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "runs.log not found" in out
    assert out.splitlines()[-1].startswith("overall: ATTENTION")


# --- attribution: the client in RUN_SUMMARY wins over line order --------------


def test_interleaved_runs_go_to_their_own_client(st, tmp_path, capsys):
    # A late Summit run's output lands after B1's header (both wrappers append).
    lines = good_monday(b1_hours=(7, 8, 9), summit_hours=(7, 8, 9))
    lines += [
        header(at(10, 20), "summit"),
        "wrapper: running production 0123456789ab",
        header(at(10, 40), None),
        "wrapper: running production 0123456789ab",
        alert("HOLD_LOST"),
        summary("summit", booked=3),
        summary("b1", skipped=4),
    ]
    status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    summit = section(out, "summit")
    assert "2026-11-30 10:20, exit 0, booked 3, skipped 0" in summit
    assert "alerts today: HOLD_LOST x1" in summit
    b1 = section(out, "b1")
    assert "2026-11-30 10:40, exit 0, booked 0, skipped 4" in b1
    assert "alerts today: none" in b1


def test_wrapper_lines_after_a_late_block_go_to_their_run(st, tmp_path, capsys):
    # As the wrapper appends: B1's whole output, its kill line and its
    # heartbeat warning land after Agent 3's header (B1 ran into :05).
    lines = good_monday(b1_hours=(7, 8, 9))
    lines += [
        header(at(10, 40), None),
        "wrapper: running production 0123456789ab",
        header(at(11, 5), "summit_variation"),
        "wrapper: running production 0123456789ab",
        alert("HOLD_LOST"),
        "wrapper: agent killed at the 1200s limit",
        "wrapper: heartbeat not sent",
        "INFO  logged in",
        summary("summit_variation"),
        "wrapper: healthchecks ping not sent",
    ]
    status(st, tmp_path, lines, at(11, 10, 0))
    out = capsys.readouterr().out
    b1 = section(out, "b1")
    assert "2026-11-30 10:40, exit 1, killed at the time limit" in b1
    assert "alerts today: HOLD_LOST x1" in b1
    assert "wrapper:      heartbeat not sent x1" in b1
    agent3 = section(out, "summit_variation")
    assert "2026-11-30 11:05, exit 0, booked 0, skipped 0" in agent3
    assert "alerts today: none" in agent3
    assert "wrapper:      healthchecks ping not sent x1" in agent3


def test_an_earlier_run_without_summary_stays_attention(st, tmp_path, capsys):
    # 08:40 died without a RUN_SUMMARY (the wrapper alerted); later runs are fine.
    lines = good_monday(b1_hours=(7,))
    lines += [header(at(8, 40), None), "wrapper: running production 0123456789ab"]
    for hour in (9, 10):
        lines += run(at(hour, 40), "b1", booked=1)
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    b1 = section(out, "b1")
    assert "runs today:   4, non-zero exits 0, without RUN_SUMMARY 1" in b1
    assert "status:       ATTENTION" in b1


def test_only_a_run_live_fills_a_slot(st, tmp_path, capsys):
    # A run by hand on the test site at 10:41; launchd's 10:40 never started.
    lines = good_monday(b1_hours=(7, 8, 9))
    lines += [header(at(10, 41), None, site="test"), summary("b1")]
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    assert "missed:       10:40" in section(out, "b1")


# --- clients come from one table ----------------------------------------------


def test_a_third_client_is_one_table_row_and_its_plist(st, tmp_path, capsys):
    plists = tmp_path / "LaunchAgents"
    plists.mkdir()
    for label in (B1_LABEL, SUMMIT_LABEL):
        shutil.copy(ROOT / "scripts" / f"{label}.plist", plists / f"{label}.plist")
    third = "au.com.prompteng.po-agent.client3"
    schedule = [{"Weekday": 1, "Hour": h, "Minute": 45} for h in range(7, 18)]
    with open(plists / f"{third}.plist", "wb") as f:
        plistlib.dump({"Label": third, "StartCalendarInterval": schedule}, f)
    clients = (*st.CLIENTS, st.Client("client3", "client3", third))
    lines = good_monday()
    for hour in (7, 8, 9):
        lines += run(at(hour, 45), "client3", booked=2)
    code = status(st, tmp_path, lines, at(10, 56, 0), clients=clients, plists=plists)
    out = capsys.readouterr().out
    assert code == 1  # 10:45 is due and didn't run
    c3 = section(out, "client3")
    assert "last run:     2026-11-30 09:45, exit 0, booked 2" in c3
    assert "slots today:  3 of 4 due ran" in c3
    assert "missed:       10:45" in c3
    assert "missed:       none" in section(out, "b1")


def test_the_live_table_is_b1_summit_and_agent3(st):
    # Agent 3 (task 10.11): one row plus its plist, as ops-runbook says.
    assert [(c.name, c.header_word, c.label) for c in st.CLIENTS] == [
        ("b1", None, B1_LABEL),
        ("summit", "summit", SUMMIT_LABEL),
        ("summit_variation", "summit_variation", VARIATION_LABEL),
    ]


def test_agent3_run_at_five_past_fills_its_own_slot(st, tmp_path, capsys):
    # Agent 3's 10:05 run is told from Summit's 10:20 by its header word.
    lines = good_monday(variation_hours=(7, 8, 9))
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    agent3 = section(out, "summit_variation")
    assert "last run:     2026-11-30 09:05, exit 0, booked 0, skipped 0" in agent3
    assert "missed:       10:05" in agent3
    assert "missed:       none" in section(out, "summit")
    assert out.splitlines()[-1] == "overall: ATTENTION (summit_variation)"


# --- NOTE outcomes: what RUN_SUMMARY doesn't count ---------------------------


def test_note_outcomes_today_are_counted_by_outcome_and_reason(st, tmp_path, capsys):
    # Summit's peek outcomes are "untouched": RUN_SUMMARY says skipped 0.
    lines = good_monday(summit_hours=())
    for hour, body in (
        (7, [NOTE_LINE, skip_line("NOTE_TAKEN", "untouched")]),
        (
            8,
            [
                skip_line("NOT_SUMMIT", "untouched"),
                skip_line("NOTE_TAKEN", "untouched"),
            ],
        ),
        (9, [NOTE_LINE]),
        (10, []),
    ):
        lines += run(at(hour, 20), "summit", body=body, booked=body.count(NOTE_LINE))
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 0, out
    assert (
        "notes today:  booked x4, skipped ADDRESS_MISMATCH x1, skipped NOT_B1 x3"
        in section(out, "b1")
    )
    summit = section(out, "summit")
    assert "skipped 0" in summit
    assert (
        "notes today:  booked x2, untouched NOTE_TAKEN x2, untouched NOT_SUMMIT x1"
        in summit
    )
    assert "repeated:     none" in summit


def test_a_skip_in_every_run_today_needs_a_person(st, tmp_path, capsys):
    # The same Notes skipped again each hour: nobody but a person will book them.
    lines: list[str] = []
    for hour in (7, 8, 9, 10):
        body = [SKIP_LINE, skip_line("NOT_B1")] if hour == 8 else [SKIP_LINE]
        lines += run(at(hour, 20), "summit")
        lines += run(at(hour, 40), "b1", body=body, skipped=len(body))
    code = status(st, tmp_path, lines, at(10, 55, 0))
    out = capsys.readouterr().out
    assert code == 1
    b1 = section(out, "b1")
    assert "repeated:     skipped ADDRESS_MISMATCH in all 4 runs today" in b1
    assert "needs a person" in b1
    assert "repeated:     none" in section(out, "summit")


def test_one_run_today_is_not_a_repeat(st, tmp_path, capsys):
    # B1's last run was on Friday; its 07:40 slot isn't due yet.
    lines = run(at(17, 40, day=MONDAY - timedelta(days=3)), "b1")
    lines += run(at(7, 5), "summit_variation", body=[SKIP_LINE], skipped=1)
    lines += run(at(7, 20), "summit")
    code = status(st, tmp_path, lines, at(7, 45, 0))
    out = capsys.readouterr().out
    assert code == 0, out
    assert "repeated:     none" in section(out, "summit_variation")


# --- never prints PO data (Must never 6; the repo is public) ------------------


def test_never_prints_note_ids_po_numbers_or_page_text(st, tmp_path, capsys):
    lines = good_monday()
    lines += [header(at(11, 20), "summit"), f"wrapper: {SECRET_DETAIL} {SECRET_PO}"]
    lines += run(
        at(11, 40),
        "b1",
        body=[
            NOTE_LINE,
            SKIP_LINE,
            skip_line(SECRET_ADDRESS),
            alert("ACCURACY_BREACH"),
            alert(SECRET_ADDRESS),
        ],
        exit_code=3,
    )
    lines += [f"=== {SECRET_ADDRESS} macmini-run.sh run live ==="]
    status(st, tmp_path, lines, at(11, 55, 0))
    out = capsys.readouterr().out
    assert "ACCURACY_BREACH x1" in out
    for secret in (
        SECRET_NOTE_ID,
        SECRET_PO,
        SECRET_PLN,
        SECRET_TASK,
        SECRET_ADDRESS,
        SECRET_DETAIL,
        "Fake",
        "note_id",
    ):
        assert secret not in out
