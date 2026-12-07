"""Is the Mac Mini doing its job? A read-only status, per client:
`uv run --no-sync scripts/macmini_status.py` (docs/ops-runbook.md section 2a),
on the Mac Mini as `poagent`.

For each client in CLIENTS it prints:

- whether its launchd job is loaded (`launchctl print gui/<uid>/<label>`,
  which only reads; the runbook's own check);
- its last run in runs.log: time, exit code and the booked / skipped /
  partial counts from its RUN_SUMMARY, or what the wrapper said instead;
- today's slots from its launchd plist (~/Library/LaunchAgents, else the
  repo's scripts/ copy) against the runs found, and the slots missed; a job
  that is not loaded has no slots ("not scheduled"), and `--since HH:MM`
  leaves out today's slots before that time (after a job was loaded again:
  launchd doesn't say when a job was loaded);
- today's runs, non-zero exits, ALERT kinds and wrapper warnings;
- today's NOTE outcomes by outcome and reason (Summit's `untouched` peek
  outcomes are not in RUN_SUMMARY's counts), and any skip or untouched
  reason found in every agent run today: the same Notes coming back each
  hour, which only a person can clear ("needs a person");

then `overall: OK` (exit 0) or `overall: ATTENTION (<clients>)` (exit 1).

A run belongs to the client its wrapper header names (`=== <time>
macmini-run.sh <mode> <site> [<client>] ===`); a RUN_SUMMARY, and the ALERT
lines before it, to the client in the summary, so two runs whose lines
interleave are still told apart. NOTE lines go with the ALERT lines.

Read-only: it reads runs.log and the plists and runs `launchctl print`;
no MySys, no network, no gh, no writes. It prints only fixed words, times,
counts, ALERT kinds and NOTE outcome / reason words (never a Note ID, PO
number, pln, task ID, address, detail or any other text from the log:
CLAUDE.md Must never 6; the repo is public). Standard library only.

A new client is one row in CLIENTS plus its plist.
"""

import argparse
import json
import os
import plistlib
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path


@dataclass(frozen=True)
class Client:
    name: str  # as in RUN_SUMMARY's "client"
    header_word: str | None  # the wrapper header's third word; None: no third word
    label: str  # the launchd label; its plist is <label>.plist


CLIENTS = (
    Client("b1", None, "au.com.prompteng.po-agent"),
    Client("summit", "summit", "au.com.prompteng.po-agent.summit"),
    Client(
        "summit_variation",
        "summit_variation",
        "au.com.prompteng.po-agent.summit_variation",
    ),
)

RUNS_LOG = Path.home() / "Library" / "Logs" / "po-agent" / "runs.log"
LAUNCH_AGENTS = Path.home() / "Library" / "LaunchAgents"
REPO_PLISTS = Path(__file__).resolve().parent

# A run counts for a slot when its header is from 1 minute before to
# SLOT_WINDOW after it; a slot is due once SLOT_WINDOW has passed.
SLOT_WINDOW = timedelta(minutes=10)
# The wrapper's 20-minute limit plus its kill grace and gh/curl calls, and
# some setup time (fetch, uv sync, playwright install: minutes after a tag
# move): a header without an end this recent is a run still going on.
RUNNING_MAX = timedelta(minutes=30)

HEADER = re.compile(r"^=== (\S+) macmini-run\.sh (.*) ===$")
KIND = re.compile(r"^[A-Z][A-Z0-9_]{0,39}$")  # ALERT kinds, skip reasons
SETUP_FAILED = re.compile(r"^wrapper: setup failed \(([a-z ]{1,40})\), agent not run$")
KILLED = re.compile(r"^wrapper: agent killed at the \d+s limit$")
DISABLED = "wrapper: enabled = false on main, agent not run"
WARNINGS = {
    "wrapper: alert issue not opened": "alert issue not opened",
    "wrapper: heartbeat not sent": "heartbeat not sent",
    "wrapper: healthchecks ping not sent": "healthchecks ping not sent",
    "wrapper: healthchecks ping not configured": "healthchecks ping not configured",
}
MODES = ("run", "spike", "decide-only")
OUTCOMES = ("booked", "skipped", "untouched", "partial")
SITES = ("test", "live")


class ScheduleError(Exception):
    pass


def slots_on(plist: Path, day: date) -> list[time]:
    """The job's start times on `day` from its StartCalendarInterval (Weekday
    0 and 7 are Sunday; no Weekday is every day). Only Weekday, Hour and
    Minute are understood; anything else raises ScheduleError."""
    try:
        with open(plist, "rb") as f:
            data = plistlib.load(f)
        intervals = data["StartCalendarInterval"]
    except (OSError, plistlib.InvalidFileException, KeyError, TypeError) as error:
        raise ScheduleError(str(type(error).__name__)) from error
    if isinstance(intervals, dict):
        intervals = [intervals]
    if not isinstance(intervals, list):
        raise ScheduleError("StartCalendarInterval")
    slots = set()
    for entry in intervals:
        if not isinstance(entry, dict) or set(entry) - {"Weekday", "Hour", "Minute"}:
            raise ScheduleError("entry")
        hour, minute = entry.get("Hour"), entry.get("Minute")
        weekday = entry.get("Weekday", day.isoweekday())
        if not (
            isinstance(hour, int)
            and isinstance(minute, int)
            and isinstance(weekday, int)
        ):
            raise ScheduleError("entry")
        if weekday % 7 == day.isoweekday() % 7:
            try:
                slots.add(time(hour, minute))
            except ValueError as error:
                raise ScheduleError("entry") from error
    return sorted(slots)


@dataclass
class Run:
    client: str
    started: datetime
    mode: str
    site: str
    summary: dict[str, object] | None = None
    end: str | None = None  # "setup failed (<step>)", "killed", "disabled"
    alerts: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # "booked", "<outcome> <reason>"
    warnings: list[str] = field(default_factory=list)

    def exit_code(self) -> int | None:
        if self.end == "killed":
            return 1
        if self.end is not None and self.end.startswith("setup failed"):
            return 2
        if self.summary is not None:
            code = self.summary.get("exit_code")
            if isinstance(code, int) and not isinstance(code, bool):
                return code
        if self.end == "disabled":
            return 0
        return None


def parse_runs(lines: Sequence[str], clients: Sequence[Client]) -> dict[str, list[Run]]:
    """Each client's runs, oldest first, from runs.log's lines."""
    by_word = {c.header_word: c.name for c in clients}
    runs: dict[str, list[Run]] = {c.name: [] for c in clients}
    current: Run | None = None  # the run of the latest header
    closed: Run | None = None  # the run that last got its summary or end
    after_summary = False  # the line before was a RUN_SUMMARY
    pending: list[str] = []  # ALERT kinds not yet given to a run
    pending_notes: list[str] = []  # NOTE outcomes not yet given to a run

    def flush(run: Run | None) -> None:
        if run is not None:
            run.alerts.extend(pending)
            run.notes.extend(pending_notes)
        del pending[:], pending_notes[:]

    def oldest_open() -> Run | None:
        """The oldest of each client's latest run that has neither a summary
        nor an end (a client's runs never overlap, so only its latest)."""
        open_runs = [
            r[-1]
            for r in runs.values()
            if r and r[-1].summary is None and r[-1].end is None
        ]
        return min(open_runs, key=lambda r: r.started, default=None)

    for raw in lines:
        line = raw.rstrip("\r\n")
        was_after_summary, after_summary = after_summary, False
        header = HEADER.match(line)
        if header:
            flush(current)
            current = None
            try:
                started = datetime.strptime(header.group(1), "%Y-%m-%dT%H:%M:%S%z")
            except ValueError:
                continue
            words = header.group(2).split()
            name = by_word.get(words[2] if len(words) == 3 else None)
            if len(words) not in (2, 3) or name is None:
                continue  # an unknown client's run (`?`) or a header we don't know
            mode = words[0] if words[0] in MODES else "?"
            site = words[1] if words[1] in SITES else "?"
            current = Run(name, started, mode, site)
            runs[name].append(current)
        elif line.startswith("ALERT "):
            kind = line.split(" ", 2)[1]
            pending.append(kind if KIND.match(kind) else "OTHER")
        elif line.startswith("NOTE "):
            pending_notes.append(note_outcome(line[len("NOTE ") :]))
        elif line.startswith("RUN_SUMMARY "):
            try:
                summary = json.loads(line[len("RUN_SUMMARY ") :])
            except ValueError:
                continue
            if not isinstance(summary, dict):
                continue
            name = summary.get("client", by_word.get(None))
            if not isinstance(name, str) or not runs.get(name):
                continue
            run = runs[name][-1]
            flush(run)
            if run.summary is None:
                run.summary = summary
            closed, after_summary = run, True
        elif line.startswith("wrapper: "):
            # Setup failed and enabled = false come just after their header;
            # the kill line just after the run's whole output (after its
            # summary, if it printed one), which may follow another client's
            # header; warnings come once the run ended.
            failed = SETUP_FAILED.match(line)
            killed = KILLED.match(line)
            if killed:
                target = closed if was_after_summary else (oldest_open() or current)
            elif line in WARNINGS:
                target = closed or current
            else:
                target = current
            flush(target)
            if target is None:
                continue
            if line in WARNINGS:
                target.warnings.append(WARNINGS[line])
                continue
            if failed:
                target.end = f"setup failed ({failed.group(1)})"
            elif killed:
                target.end = "killed"
            elif line == DISABLED:
                target.end = "disabled"
            else:
                continue
            closed = target
    flush(current)
    return runs


def note_outcome(text: str) -> str:
    """A NOTE line's outcome and reason only, e.g. "skipped ADDRESS_MISMATCH";
    never its other fields (note_id, po_number, pln, task_id)."""
    try:
        note = json.loads(text)
    except ValueError:
        return "OTHER"
    if not isinstance(note, dict):
        return "OTHER"
    outcome = note.get("outcome")
    if outcome not in OUTCOMES:
        return "OTHER"
    reason = note.get("reason")
    if outcome == "booked" or reason is None:
        return str(outcome)
    if not (isinstance(reason, str) and KIND.match(reason)):
        reason = "OTHER"
    return f"{outcome} {reason}"


def launchd_loaded(label: str) -> bool | None:
    """True if the job is loaded in this user's GUI domain, False if launchd
    can't find it, None if that can't be told (no launchctl, other errors)."""
    getuid: Callable[[], int] | None = getattr(os, "getuid", None)
    if getuid is None or not Path("/bin/launchctl").exists():
        return None
    try:
        result = subprocess.run(
            ["/bin/launchctl", "print", f"gui/{getuid()}/{label}"],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    if result.returncode == 113:  # "Could not find service"
        return False
    return None


def _count(summary: dict[str, object], key: str) -> str:
    value = summary.get(key)
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return "?"


def _counts(items: list[str]) -> str:
    if not items:
        return "none"
    return ", ".join(f"{k} x{n}" for k, n in sorted(Counter(items).items()))


def _stamp(when: datetime) -> str:
    return when.strftime("%Y-%m-%d %H:%M")


def since_time(text: str) -> time:
    """`--since`'s value: exactly HH:MM, 00:00 to 23:59."""
    if not re.fullmatch(r"[0-9]{2}:[0-9]{2}", text):
        raise argparse.ArgumentTypeError("not HH:MM")
    try:
        return time(int(text[:2]), int(text[3:]))
    except ValueError as error:
        raise argparse.ArgumentTypeError("not HH:MM") from error


def client_report(
    client: Client,
    runs: list[Run],
    now: datetime,
    plist_dir: Path,
    job_loaded: Callable[[str], bool | None],
    since: time | None = None,
) -> tuple[list[str], list[str]]:
    """The client's lines and its reasons for ATTENTION (fixed phrases).
    A job launchd says is not loaded has no slots; `since`: today's slots
    before it are not counted."""
    lines: list[str] = []
    reasons: list[str] = []

    loaded = job_loaded(client.label)
    state = {True: "loaded", False: "NOT loaded", None: "unknown"}[loaded]
    lines.append(f"launchd job:  {state} ({client.label})")
    if loaded is not True:
        reasons.append("job not loaded" if loaded is False else "job state unknown")

    last = runs[-1] if runs else None
    if last is None:
        lines.append("last run:     none found")
        reasons.append("no run found")
    else:
        started = last.started.astimezone(now.tzinfo)
        code = last.exit_code()
        how = (
            ""
            if (last.mode, last.site) == ("run", "live")
            else f" ({last.mode} {last.site})"
        )
        if code is None and now - started < RUNNING_MAX:
            lines.append(f"last run:     running since {_stamp(started)}{how}")
        elif code is None:
            lines.append(f"last run:     {_stamp(started)}, no RUN_SUMMARY{how}")
            reasons.append("last run has no RUN_SUMMARY")
        else:
            if last.end == "killed":
                what = "killed at the time limit"
            elif last.end is not None and last.end.startswith("setup failed"):
                what = last.end
            elif last.summary is not None:
                what = ", ".join(
                    f"{key} {_count(last.summary, key)}"
                    for key in ("booked", "skipped", "partial")
                )
            else:
                what = "not run (enabled = false on main)"
            lines.append(f"last run:     {_stamp(started)}, exit {code}, {what}{how}")
            if code != 0:
                reasons.append(f"last run exit {code}")

    today = now.date()
    today_runs = [r for r in runs if r.started.astimezone(now.tzinfo).date() == today]
    plist = plist_dir / f"{client.label}.plist"
    source = ""
    if not plist.exists():
        plist = REPO_PLISTS / f"{client.label}.plist"
        source = ", schedule from the repo copy"
    if since is not None:
        source += f", counted from {since:%H:%M} (--since)"
    if loaded is False:
        # launchd starts nothing for a job it doesn't hold: no slot is due.
        lines.append("slots today:  not scheduled (job not loaded)")
        lines.append("missed:       none")
        return _today_lines(lines, reasons, today_runs, now)
    try:
        slots = slots_on(plist, today)
    except ScheduleError:
        lines.append("slots today:  unknown (plist not readable)")
        lines.append("missed:       unknown")
        reasons.append("schedule unknown")
    else:
        due, missed = 0, []
        for slot in slots:
            at = datetime.combine(today, slot, now.tzinfo)
            if now < at + SLOT_WINDOW or (since is not None and slot < since):
                continue
            due += 1
            if not any(
                at - timedelta(minutes=1) <= r.started < at + SLOT_WINDOW
                for r in today_runs
                if (r.mode, r.site) == ("run", "live")
            ):
                missed.append(slot.strftime("%H:%M"))
        span = (
            f"{len(slots)} today: {slots[0]:%H:%M} to {slots[-1]:%H:%M}"
            if slots
            else "none today"
        )
        lines.append(
            f"slots today:  {due - len(missed)} of {due} due ran ({span}{source})"
        )
        lines.append(f"missed:       {', '.join(missed) or 'none'}")
        if missed:
            reasons.append("missed " + ", ".join(missed))
    return _today_lines(lines, reasons, today_runs, now)


def _today_lines(
    lines: list[str], reasons: list[str], today_runs: list[Run], now: datetime
) -> tuple[list[str], list[str]]:
    """Today's runs, alerts, notes and wrapper warnings, then the status."""
    failed = sum(1 for r in today_runs if r.exit_code() not in (0, None))
    # Ended without a summary or a wrapper end line (a hard crash): the
    # wrapper alerted on its exit code, which runs.log doesn't hold.
    unended = sum(
        1
        for r in today_runs
        if r.exit_code() is None and now - r.started >= RUNNING_MAX
    )
    lines.append(
        f"runs today:   {len(today_runs)}, non-zero exits {failed}, "
        f"without RUN_SUMMARY {unended}"
    )
    if unended:
        reasons.append("run without RUN_SUMMARY today")
    if failed:
        reasons.append("non-zero exits today")
    alerts = [kind for r in today_runs for kind in r.alerts]
    lines.append(f"alerts today: {_counts(alerts)}")
    if alerts:
        reasons.append("alerts today")
    notes = [note for r in today_runs for note in r.notes]
    lines.append(f"notes today:  {_counts(notes)}")
    agent_runs = [r for r in today_runs if r.mode == "run" and r.summary is not None]
    repeated = []
    if len(agent_runs) >= 2:
        repeated = sorted(
            label
            for label in set(agent_runs[0].notes) - {"booked"}
            if all(label in r.notes for r in agent_runs[1:])
        )
    if repeated:
        lines.append(
            f"repeated:     {', '.join(repeated)} in all {len(agent_runs)} runs today"
            " - needs a person"
        )
        reasons.append("needs a person: " + ", ".join(repeated))
    else:
        lines.append("repeated:     none")
    warnings = [w for r in today_runs for w in r.warnings]
    lines.append(f"wrapper:      {_counts(warnings)}")
    if warnings:
        reasons.append("wrapper warnings today")

    reasons = list(dict.fromkeys(reasons))
    lines.append(
        "status:       " + ("ATTENTION - " + "; ".join(reasons) if reasons else "OK")
    )
    return lines, reasons


def main(
    argv: Sequence[str] | None = None,
    *,
    now: datetime | None = None,
    clients: Sequence[Client] = CLIENTS,
    job_loaded: Callable[[str], bool | None] = launchd_loaded,
) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only status of the Mac Mini's runs."
    )
    parser.add_argument("--log", type=Path, default=RUNS_LOG, help="runs.log to read")
    parser.add_argument(
        "--plist-dir", type=Path, default=LAUNCH_AGENTS, help="where the job plists are"
    )
    parser.add_argument(
        "--since",
        type=since_time,
        metavar="HH:MM",
        help="leave out today's slots before HH:MM (a job loaded again then)",
    )
    args = parser.parse_args(argv)
    now = now or datetime.now().astimezone()

    print(f"po-agent status at {now:%Y-%m-%d %H:%M %z}")
    try:
        log_lines = args.log.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        print("runs.log not found")
        log_lines = []
    except OSError:
        print("runs.log not readable")
        log_lines = []
    runs = parse_runs(log_lines, clients)

    attention = []
    for client in clients:
        lines, reasons = client_report(
            client, runs[client.name], now, args.plist_dir, job_loaded, args.since
        )
        print(client.name)
        for line in lines:
            print("  " + line)
        if reasons:
            attention.append(client.name)
    if attention or not log_lines:
        names = ", ".join(attention) or "runs.log"
        print(f"overall: ATTENTION ({names})")
        return 1
    print("overall: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
