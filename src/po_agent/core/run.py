"""The run modes (SPEC.md -> In the MVP). 1.8 builds the spike, 3.3 the
decide-only Note loop; 4.5 adds run.

The Note Pool is read once per run: later steps work through that fixed list
of Note IDs, so a Note skipped and returned to the pool isn't taken again in
the same run. Output is counts, skip reasons and identifiers only
(core/output.py).

Decide-only, for each eligible Note, up to max_notes_per_run, newest first
by Note ID (B1: the older ones take turns, `controls.run_order`): search its
project, and skip it untaken when there is none; else find it
("Finding a Note again": reload, All Pools, the exact ID) -> its Assignee is
the pool, else NOTE_TAKEN and it is left alone -> take it -> step 2a ->
attachments -> download -> decide -> back to the pool -> one NOTE
line. The only writes are the two Assigns; the booker is never called
(Must never #7). Any error while the agent may hold a Note: the browser
closes, one return in a fresh browser context, then the run stops (exit 1); if
that return fails, the ALERT says the Note stays with the agent.
Before the list is read, the stale-Note stop (3.6, D6): a Pending Note
still with the agent stops the run (exit 1). The run cap is checked before
each Note is started (3.5); a KillSwitch from
`controls.before_write` takes the same return, then the run exits 0.

Run (4.5) is the same loop, but a PROCEED goes to the booker, `book()` W1-W5,
with `Controls` and the assignee check built for the browser context in
use -> NOTE "booked" with the task number. A skip goes back to the pool as
above. NoteTaken at the W1 check: that context is closed, NOTE "untouched"
NOTE_TAKEN, and the next Note runs in a fresh browser. From the Submit click
on (a PartialWrite, AccuracyBreach or GuardRefusal with step W2-W5; W2's
`before_write` errors come before the click and are not those types) the
Note is never returned to the pool, where it would look unbooked: its ALERT
names it, RUN_SUMMARY counts it as partial and the run stops; the stale-Note
stop holds every later run until Joey clears it (D6).

The peek (task 9.12; SPEC.md -> Client 2, The peek): a client with a client
file (Summit) decides every Note read-only before any take. Per Note: find
it again, read "Assignee:" (the original assignee, kept as read), then the
same reads and decision as above, with no take, no return, no Send Email
click and no write; the NOTE line is "untouched" with the skip reason, or
DECIDE_ONLY for a Note that would be booked. Its run cap counts Notes
opened (`max_peeks_per_run`) and bookings (`max_notes_per_run`).

The take (task 9.13; SPEC.md -> The take and the booking): in the run that
books, a peeked PROCEED is taken only now. The kill switch is re-read, the
Note found again, and its "Assignee:" must still read the original
assignee (else "untouched" NOTE_TAKEN, never taken); Agent 2 takes it as
B1's take does, and the window must still show Link to Project; then the
booker. A Note taken and stopped before Submit goes back, by the same stop
path as B1's, to its original assignee (`driver.return_to_assignee`; `---`
by the Assignee block's user Unlink: decisions, 27 Nov 2026); a name in
both of the Note window's lists or neither, or a return that fails, stays
with the agent, ALERT "Note not returned", which carries the stop's
reason (CREATOR_UNKNOWN at W1, task 9.14).

Hold re-check (decisions, 11 Nov 2026, hold re-check): right after login,
before the stale-Note read and before any Note, both modes re-read the
tasks the safe trace says were booked on this site today and on the
previous working day, newest first, at most HOLD_RECHECK_CAP, read only. A
task no longer held, or not found, prints ALERT HOLD_LOST with the booking's Note ID and
the run goes on; Cancelled is not an alert. Each booking writes a trace
event after W3 (held) and after W5 (booked) for the next runs, so a Note
that stopped at W4 or W5 is re-checked too. No trace, no bookings: nothing is read
or printed. In a B1 run that books, a task MySys released silently is held
again, once (Joey, 16 Dec 2026; mysys/hold_again.py); the ALERT still goes
out and says so, and a second hold that fails stops the run.
"""

import argparse
import shutil
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from playwright.sync_api import Locator, Page

from po_agent.core import controls, output
from po_agent.core.client import (
    TASK,
    VARIATION,
    Client,
    EligibleNote,
    Job,
    JobProceed,
    TwoNoteClient,
    WritePath,
)
from po_agent.core.client import newest_first as newest_first  # moved (10.3)
from po_agent.core.config import ClientProfile, Config, SummitProfile
from po_agent.core.errors import (
    AccuracyBreach,
    ConfigError,
    GuardRefusal,
    MorePages,
    PartialWrite,
    PoAgentError,
    TaskFormDiffers,
    UnexpectedScreen,
    WriteNotStarted,
    cause,
    identifier,
)
from po_agent.core.models import (
    COMPACTION_TEST,
    NotePoolFilters,
    NoteSnapshot,
    Proceed,
    Skip,
    SkipReason,
)
from po_agent.core.runlog import RunLog
from po_agent.core.secrets import SecretName, mysys_names
from po_agent.core.trace import Booking, Trace
from po_agent.mysys import booker, driver, hold_again, variation
from po_agent.mysys.guard import ActionGuard

# Run-output values only, not skip reasons (SPEC.md -> Code style).
DECIDE_ONLY = "DECIDE_ONLY"
NOTE_TAKEN = "NOTE_TAKEN"
# Agent 3: a job with older copies that could not be remembered (15 Dec 2026).
JOB_SENT_TWICE = "JOB_SENT_TWICE"
# Agent 3: another PO or request under the same client ref (15 Dec 2026).
TWO_JOBS_LISTED = "TWO_JOBS_LISTED"
# Agent 3: an older Note with the booked one's title or PO, but not its content.
OTHER_REQUEST = "OTHER_REQUEST"
OTHER_PDF = "OTHER_PDF"
# Agent 2, a Note that makes a Base Cut (Joey, 17 Dec 2026).
FORM_NOT_AS_EXPECTED = "FORM_NOT_AS_EXPECTED"
# The booker's steps from the Submit click on (4.2): with one of these types,
# the task may exist in MySys. W2's before_write errors (KillSwitch, a config
# error) also say W2 but are other types and come before the click.
SUBMITTED_STEPS = ("W2", "W3", "C1", "C2", "C3", "W4", "W5")
SUBMITTED_TYPES = (PartialWrite, AccuracyBreach, GuardRefusal)
# Past W2's click every booker error is one of SUBMITTED_TYPES (Ctrl+C
# included); any other error that names one of these steps is still a
# partial write.
AFTER_W2 = ("W3", "C1", "C2", "C3", "W4", "W5")
# The hold re-check: tasks read per run, newest first (about 15-20 s each).
HOLD_RECHECK_CAP = 10
HOLD_LOST_DETAIL = {
    "not_on_hold": "booked task not on hold",
    "not_found": "booked task not found",
}
# B1 (Joey, 16 Dec 2026): what became of a task not on hold.
HOLD_AGAIN_DETAIL: dict[hold_again.Outcome, str] = {
    "held_again": "held again",
    "log_not_read": "not held again: its Log not read in full",
    "not_silent": "not held again: its Log shows more than our own hold",
    "other_status": "not held again: its Status is not New Project",
    "not_read": "not held again: its project not read",
}
# Agent 3's V3 (Joey, 14 Dec 2026): a fixed detail per target task, never
# page text; the owner names are not printed.
OWNER_MISMATCH_DETAIL = {
    task: f"Variation stage owner not as expected: {task}; set it by hand"
    for task in ("Residential Analysis", "Site Classification & Footing Details")
}
OWNER_MISMATCH_ANY = "Variation stage owner not as expected; set it by hand"
# Agent 2's C3 (Joey, 17 Dec 2026).
BASE_CUT_OWNER_DETAIL = "Base Cut stage owner not as expected; set it by hand"


class Account(NamedTuple):
    """The run's MySys account (task 9.5; SPEC.md -> The separate run): the
    agent's user name in MySys and its secret pair. B1: Agent 1, the site's
    pair. Summit: its client file's agent (Agent 2) and its own pair, so the
    stale-Note stop's My Notes is Agent 2's."""

    agent: str
    username: SecretName
    password: SecretName


def client_name(profile: ClientProfile | None) -> str:
    """The run's client: B1 has no client file."""
    return "b1" if profile is None else profile.client


def account(config: Config, profile: ClientProfile | None) -> Account:
    username, password = mysys_names(config.site, client_name(profile))
    agent = config.agent_user_name if profile is None else profile.agent_user_name
    return Account(agent, username, password)


def _read_eligible(
    guard: ActionGuard,
    panel: Locator,
    client: Client,
    filters: NotePoolFilters,
    summary: output.RunSummary,
    ignored: frozenset[str] = frozenset(),
) -> tuple[Job, ...]:
    """The run's one Note Pool read: the client's step 0 on every row, its
    jobs counted (a job of two Notes once, task 10.3) and printed. A second
    page is never read, so it stops the run before
    any Note is taken: MorePages, ALERT MORE_PAGES, exit 1 (7.2; decisions,
    5 Nov 2026). In run modes the stale-Note read, a superset, stops first.
    A client that filters by Source reads the Source column too (9.11).
    `ignored`: Note IDs the client never sees (Agent 3's older copies)."""
    if filters.source is None:  # B1: the read as before there were two clients
        listing = driver.read_note_pool(guard, panel)
    else:
        listing = driver.read_note_pool(guard, panel, with_source=True)
    found = client.jobs([row for row in listing.rows if row.note_id not in ignored])
    summary.seen = len(listing.rows)
    summary.eligible = len(found)
    output.info(
        "note pool read: {rows} rows, {eligible} eligible",
        rows=len(listing.rows),
        eligible=len(found),
    )
    if isinstance(client, TwoNoteClient):  # Agent 3: which rows were seen
        output.pool(output.Pool(note_ids=[row.note_id for row in listing.rows]))
        left = [row.note_id for row in listing.rows if row.note_id in ignored]
        if left:
            output.ignored(output.Pool(note_ids=left))
    if listing.pages > 1:
        raise MorePages("Note Pool has more pages: page 2 not read")
    return found


def spike(
    config: Config,
    client: Client,
    credentials: dict[SecretName, str],
    options: argparse.Namespace,
    summary: output.RunSummary,
    profile: ClientProfile | None = None,
) -> int:
    """Log in, filter and read the Note Pool once, print counts. Read-only.
    The client's filters are asked before the browser opens, so a client
    that refuses stops before any login (9.4 review). `profile`: the
    client's file, None for B1."""
    filters = client.filters()
    _, username, password = account(config, profile)
    guard = ActionGuard()
    with driver.open_browser(headed=options.headed, slow_mo=options.slow_mo) as page:
        driver.go_home(page, str(config.base_url))
        driver.login(guard, page, credentials[username], credentials[password])
        output.info("logged in")
        panel = driver.open_note_pool(guard, page)
        # The pointer off the header before any click below it: Summit's
        # Source select is opened by a click (decisions, 27 Nov 2026).
        driver.leave_menu(guard, page)
        driver.set_note_pool_filters(guard, panel, filters)
        output.info("note pool filters set")
        _read_eligible(guard, panel, client, filters, summary)
    return 0


@dataclass
class _Progress:
    """The job being worked on (task 10.9: per job, not per Note)."""

    note_id: str | None = None  # the job's Note: its NOTE line and ALERT name it
    original: str = ""  # its "Assignee:" as the peek read it
    # Each Note of the job that may be assigned to the agent, in take order,
    # with its "Assignee:" as read before the take: where a stop returns it.
    held: dict[str, str] = field(default_factory=dict)
    # The booker's own error once it is past the Submit click, kept where it
    # was raised: a later cleanup error must not hide it (4.5 review).
    submitted: BaseException | None = None
    # What the peek read of the job's two Notes, to tell an older copy by (V6):
    # the request's text and attachment names, the PO's PDF.
    request_body: str = ""
    request_names: tuple[str, ...] = ()
    pdf: bytes = b""


class _Browser:
    """The run's one browser at a time (Playwright's sync API holds one per
    thread). `fresh()` closes the one open and opens another."""

    def __init__(self, options: argparse.Namespace, downloads: Path) -> None:
        self.options = options
        self.downloads = downloads
        self._open: AbstractContextManager[Page] | None = None

    def open(self) -> Page:
        browser = driver.open_browser(
            headed=self.options.headed,
            slow_mo=self.options.slow_mo,
            downloads=self.downloads,
        )
        page = browser.__enter__()
        self._open = browser
        return page

    def close(self) -> None:
        browser, self._open = self._open, None
        if browser is None:
            return
        try:
            browser.__exit__(None, None, None)
        except Exception:  # noqa: BLE001 - e.g. Chromium already gone
            pass  # a failed close never hides the error that stopped the run

    def fresh(self) -> Page:
        self.close()
        return self.open()


def _close_context(page: Page) -> None:
    """Abandons whatever is open; a failed close never stops the run here."""
    try:
        page.context.close()
    except Exception:  # noqa: BLE001 - e.g. an already closed context
        pass


def _submitted(error: BaseException) -> bool:
    """The error came from the Submit click on: the task may exist."""
    step = getattr(error, "step", None)
    if isinstance(error, SUBMITTED_TYPES):
        return step in SUBMITTED_STEPS
    return step in AFTER_W2


def decide_only(
    config: Config,
    client: Client,
    credentials: dict[SecretName, str],
    options: argparse.Namespace,
    summary: output.RunSummary,
    downloads: Path,
    logs: Path | None,
    trace: Trace | None = None,
    profile: ClientProfile | None = None,
) -> int:
    """The decide-only run. `downloads` is the run's po-agent-dl-<run_id>
    folder (D2), removed at the end; `logs` is set only with --detailed-log.
    The error event goes to the run log here; cli.py writes its traceback.
    `trace` gets the run log's events (7.3). `profile`: the client's file,
    None for B1."""
    return _note_loop(
        config,
        client,
        credentials,
        options,
        summary,
        downloads,
        logs,
        None,
        trace,
        profile,
    )


def book_run(
    config: Config,
    client: Client,
    credentials: dict[SecretName, str],
    options: argparse.Namespace,
    summary: output.RunSummary,
    downloads: Path,
    logs: Path | None,
    config_dir: Path,
    trace: Trace | None = None,
    profile: ClientProfile | None = None,
) -> int:
    """The run that books (4.5): as decide-only, but a PROCEED is booked.
    `config_dir` is where `before_write` re-reads the kill switch."""
    return _note_loop(
        config,
        client,
        credentials,
        options,
        summary,
        downloads,
        logs,
        config_dir,
        trace,
        profile,
    )


def _note_loop(
    config: Config,
    client: Client,
    credentials: dict[SecretName, str],
    options: argparse.Namespace,
    summary: output.RunSummary,
    downloads: Path,
    logs: Path | None,
    config_dir: Path | None,
    trace: Trace | None,
    profile: ClientProfile | None,
) -> int:
    """`config_dir` None: decide-only, nothing booked. The client's filters
    and project rule are asked first, so a client that refuses stops before
    any login (the 9.4 review's guard). The
    run's account, caps, kill switch and hold re-check are its client's
    (`profile`, None for B1; task 9.5). A client file's client peeks
    (`_peek_note`, 9.12) and, in the run that books, takes a PROCEED only
    after it (9.13). The client's jobs are worked in its order (B1's and
    Summit's newest first; B1's older Notes take turns,
    `controls.run_order`). Until built, any write path but the W1-W5
    booker stops before any login, unless it is the Variation path of a
    client that decides a job of two Notes (Agent 3, task 10.9); a job not
    on its client's path, or a Note in two jobs, stops before any Note is
    opened (task 10.3; 10.9). Agent 3's run that books takes both Notes,
    then books its Variations (`_book_job`, task 10.10)."""
    filters = client.filters()
    client.project_rule()
    path = client.write_path()
    if not (path == TASK or (path == VARIATION and isinstance(client, TwoNoteClient))):
        raise ConfigError("Variation booker not built")
    ignored: frozenset[str] = frozenset()
    if isinstance(client, TwoNoteClient):
        # Not known which older copies to ignore: one could be booked again.
        known = trace.superseded() if trace is not None else None
        if known is None:
            raise ConfigError("trace not readable: older copies not known")
        ignored = known
    guard = ActionGuard()
    log = RunLog(summary.run_id, guard, logs, trace)
    run_as = account(config, profile)
    name = client_name(profile)
    agent = run_as.agent
    login = (
        str(config.base_url),
        credentials[run_as.username],
        credentials[run_as.password],
    )
    progress = _Progress()
    started = controls.now()
    browser = _Browser(options, downloads)
    try:
        try:
            page = browser.open()
            driver.go_home(page, login[0])
            driver.login(guard, page, login[1], login[2])
            output.info("logged in")
            if trace is not None:
                bookings = trace.recent_bookings(config.site, name)
                again = None  # alert only: decide-only, and any client but B1
                if config_dir is not None and profile is None:
                    again = _hold_again(guard, page, config, config_dir, agent)
                _hold_recheck(guard, page, client, login, log, bookings, again)
            if config.stale_read == "my_notes":
                # Live: the agent's My Notes, between two reloads, so the
                # Note Pool opens from a fresh page (decisions, 10 Nov 2026,
                # My Notes).
                driver.reload_home(guard, page, *login)
                controls.my_notes_stop(guard, page)
                driver.reload_home(guard, page, *login)
            panel = driver.open_note_pool(guard, page)
            driver.leave_menu(guard, page)
            if config.stale_read == "note_pool":
                controls.stale_note_stop(guard, panel, agent)
            driver.set_note_pool_filters(guard, panel, filters)
            output.info("note pool filters set")
            found = _read_eligible(guard, panel, client, filters, summary, ignored)
            ordered = controls.run_order(config, found, started, profile)
            try:
                # The opening guard actions (login, Note Pool, filters):
                # step 0, no Note, even when no Note follows (7.3 review).
                log.flush(note_id=None, step="0")
            except OSError:
                pass  # the run goes on
            _check_jobs(ordered, path)
            for done, job in enumerate(ordered):
                note = job.note
                if controls.cap_reached(
                    config, started, done, profile=profile, booked=summary.booked
                ):
                    if path == VARIATION:  # Agent 3's caps count jobs
                        output.info(
                            "run cap reached: {left} jobs left for the next run",
                            left=len(ordered) - done,
                        )
                    else:
                        output.info(
                            "run cap reached: {left} notes left for the next run",
                            left=len(ordered) - done,
                        )
                    break
                if job.two_jobs:  # never opened: a person says which is which
                    output.note(_untouched(client, note, TWO_JOBS_LISTED))
                    continue
                try:
                    with driver.note_downloads(page, downloads):
                        if job.request_note is not None:
                            if not isinstance(client, TwoNoteClient):
                                raise ConfigError("two-Note job not built")
                            line = _peek_job(
                                guard,
                                page,
                                config,
                                client,
                                login,
                                log,
                                job,
                                job.request_note,
                                progress,
                                config_dir,
                                profile,
                            )
                        elif profile is not None:
                            line = _peek_note(
                                guard,
                                page,
                                config,
                                client,
                                login,
                                log,
                                note,
                                progress,
                                config_dir,
                                profile,
                            )
                        else:
                            line = _one_note(
                                guard,
                                page,
                                config,
                                client,
                                login,
                                log,
                                note,
                                progress,
                                config_dir,
                                profile,
                            )
                except controls.NoteTaken:
                    # At the W1 check, nothing written: the Note stays with
                    # the person, and the next Note gets a fresh browser.
                    _close_context(page)
                    progress.held = {}
                    line = _untouched(client, note)
                    page = browser.fresh()
                except TaskFormDiffers as differs:
                    # Nothing submitted: the Note goes back and the run goes
                    # on (Joey, 17 Dec 2026). Not returned: a stop like any
                    # other, whose return is tried once more below.
                    page = browser.fresh()
                    if _return_held(
                        guard, page, agent, client, login, log, progress.held, profile
                    ):
                        raise
                    progress.held = {}
                    line = _form_skipped(client, note, differs, log)
                output.note(line)
                progress.note_id = None  # done: a later error isn't this Note's
                if line.outcome == "skipped":
                    summary.skipped += 1
                elif line.outcome == "booked":
                    summary.booked += 1
                    if job.solve_copies and config_dir is not None:
                        _solve_older_copies(
                            guard,
                            page,
                            config,
                            client,
                            login,
                            log,
                            job,
                            str(line.pln),
                            progress,
                            started,
                            downloads,
                            config_dir,
                            profile,
                        )
                        progress.note_id = None
        finally:
            browser.close()
    except BaseException as caught:
        # Past the Submit click, the booker's own error is the one reported,
        # whatever a cleanup raised after it.
        error = progress.submitted or caught
        submitted = progress.submitted is not None or _submitted(error)
        if submitted:
            summary.partial += 1
        # The return first: nothing else in here may stop it. Ctrl+C or a
        # system exit skips it, and the ALERT still names the Note. From the
        # Submit click on it is never returned. A job of two Notes returns
        # each Note the agent may hold (task 10.9).
        kept = list(progress.held)
        if kept and not submitted and isinstance(error, Exception):
            kept = _return_after_stop(
                guard, agent, client, options, login, log, progress.held, profile
            )
        returned = not kept
        # The ALERT names the one Note not returned, else the job's Note.
        stuck = kept[0] if len(kept) == 1 else progress.note_id
        try:
            log.event(
                "error",
                note_id=progress.note_id,
                step=getattr(error, "step", None),
                ok=False,
                type=type(error).__name__,
                reason=error.reason if isinstance(error, PoAgentError) else None,
            )
        except OSError:
            pass  # the ALERT and RUN_SUMMARY still go out
        if submitted:
            if not isinstance(error, PoAgentError):
                raise PartialWrite(
                    "run stopped after Submit",
                    note_id=progress.note_id,
                    step=getattr(error, "step", None),
                ) from error
            if error.note_id is None:
                error.note_id = identifier(progress.note_id)
            # The booker's, even when a cleanup raised after it; its own
            # cause (or `from None`) is kept for the traceback.
            raise error from error.__cause__
        if isinstance(error, controls.KillSwitch) and returned:
            output.info("kill switch on: run stopped")
            return 0
        # The original error stays in the traceback as the cause.
        if not returned and profile is None:  # B1's goes back to its pool
            raise UnexpectedScreen(
                "run stopped; Note not returned to the pool",
                note_id=stuck,
            ) from error
        if not returned:  # to its original assignee: a user, a pool or --- (Unlink)
            # The stop's reason (CREATOR_UNKNOWN at W1) tells why it stays.
            raise UnexpectedScreen(
                "run stopped; Note not returned",
                note_id=stuck,
                reason=error.reason if isinstance(error, PoAgentError) else None,
            ) from error
        if progress.note_id is None:
            raise
        if not isinstance(error, PoAgentError):
            raise UnexpectedScreen("run stopped", note_id=progress.note_id) from error
        if error.note_id is None:
            error.note_id = identifier(progress.note_id)
        raise
    finally:
        shutil.rmtree(downloads, ignore_errors=True)
    return 0


def _hold_again(
    guard: ActionGuard,
    page: Page,
    config: Config,
    config_dir: Path,
    agent: str,
) -> Callable[[Booking], hold_again.Outcome]:
    """`hold_again.hold_again` for this B1 run: the kill switch re-read right
    before the write."""

    def no_note(note_id: str, step: str) -> None:
        raise AssertionError("no Note is held at the hold re-check")

    gate = controls.Controls(config.site, config_dir, no_note)

    def again(booked: Booking) -> hold_again.Outcome:
        return hold_again.hold_again(
            guard, page, booked, agent, lambda: gate.before_hold_again(booked.note_id)
        )

    return again


def _try_again(
    again: Callable[[Booking], hold_again.Outcome], booked: Booking, log: RunLog
) -> tuple[str, BaseException | None]:
    """What became of the lost hold, for its ALERT, and the error that stops
    the run after it: the kill switch, a guard refusal, or UnexpectedScreen
    for a second hold that failed. Traced under the booking's Note."""
    error: BaseException | None = None
    became = "holding it again failed"
    outcome: hold_again.Outcome | None = None
    try:
        outcome = again(booked)
        became = HOLD_AGAIN_DETAIL[outcome]
    except controls.KillSwitch as stop:
        became, error = "not held again: kill switch on", stop
    except ConfigError as stop:
        became = "not held again: kill switch not read"
        stop.note_id, stop.step = booked.note_id, "hold_check"
        error = stop
    except GuardRefusal as stop:
        stop.note_id, stop.step = booked.note_id, "hold_check"
        error = stop
    except Exception as caught:  # noqa: BLE001 - raised after the ALERT
        ours = caught if isinstance(caught, PoAgentError) else PoAgentError("")
        error = UnexpectedScreen(
            "lost hold not made again",
            note_id=booked.note_id,
            step="hold_check",
            action=ours.action,
            field=ours.field,
            reason=cause(caught),
        )
        error.__cause__ = caught
    except BaseException as stop:  # noqa: BLE001 - Ctrl+C: after the ALERT too
        error = stop
    try:
        log.flush(note_id=booked.note_id, step="0")
        ok = outcome == "held_again"
        log.event("hold_again", note_id=booked.note_id, step="0", ok=ok)
    except OSError:
        pass  # the ALERT still goes out
    return became, error


def _hold_recheck(
    guard: ActionGuard,
    page: Page,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    bookings: Sequence[Booking],
    again: Callable[[Booking], hold_again.Outcome] | None = None,
) -> None:
    """Re-reads each recent booking's task, read only (driver.recheck_hold),
    then reloads so the Note Pool opens from a fresh page. The reads' guard
    actions are traced with no Note; each result is a hold_check event under
    the booking's Note. A read that fails raises, as any read does, before
    any Note is taken. `again` (B1's run that books) holds a silently
    released task again, once; the ALERT goes out whatever became of it, and
    a second hold that fails then stops the run, before any other write."""
    if not bookings:
        return
    checked = bookings[:HOLD_RECHECK_CAP]
    lost = 0
    for booked in checked:
        state = driver.recheck_hold(guard, page, *login, booked, client.project_rule())
        held = state not in HOLD_LOST_DETAIL
        try:
            log.flush(note_id=None, step="0")
            log.event("hold_check", note_id=booked.note_id, step="0", ok=held)
        except OSError:
            pass  # the ALERT still goes out
        if not held:
            lost += 1
            detail, failed = HOLD_LOST_DETAIL[state], None
            if state == "not_on_hold" and again is not None:
                became, failed = _try_again(again, booked, log)
                detail = f"{detail}; {became}"
            output.alert(
                "HOLD_LOST",
                output.Alert(note_id=booked.note_id, step="hold_check", detail=detail),
            )
            if failed is not None:
                raise failed
    output.info(
        "hold re-check: {checked} checked, {lost} not on hold",
        checked=len(checked),
        lost=lost,
    )
    if len(bookings) > len(checked):
        output.info(
            "hold re-check cap reached: {left} tasks not checked",
            left=len(bookings) - len(checked),
        )
    driver.reload_home(guard, page, *login)


def _untouched(
    client: Client, note: EligibleNote, reason: str = NOTE_TAKEN
) -> output.Note:
    return output.Note(
        note_id=note.note_id,
        outcome="untouched",
        reason=reason,
        po_number=client.po_number(note),
    )


def _one_note(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    note: EligibleNote,
    progress: _Progress,
    config_dir: Path | None,
    profile: ClientProfile | None = None,
) -> output.Note:
    """One Note, as the run's agent for the run's client (`profile`, None
    for B1). Its project is searched first: missing, the Note is skipped
    without being opened or taken (decisions, 15 Dec 2026, project check
    before the take). Any other answer goes on to the take, and `_decide`
    searches again."""
    agent = account(config, profile).agent
    note_id = progress.note_id = note.note_id
    progress.held = {}
    po_number = client.po_number(note)
    project = driver.find_project(
        guard, page, *login, note.internal_no, client.project_rule()
    )
    if isinstance(project, Skip) and project.reason is SkipReason.PROJECT_NOT_FOUND:
        reason = project.reason.value
        log.event("skip", note_id=note_id, step="decide", ok=True, reason=reason)
        return output.Note(
            note_id=note_id, outcome="skipped", reason=reason, po_number=po_number
        )
    window = driver.find_note_again(guard, page, *login, note_id)
    assignee = progress.original = driver.read_assignee(window)
    in_pool = assignee == config.pool_name
    log.event("assignee_check", note_id=note_id, step="2", ok=in_pool)
    if not in_pool:  # a person has it: never taken
        return _untouched(client, note)
    progress.held[note_id] = assignee
    driver.take_note(guard, window, agent, log, note_id)
    decision = _decide(guard, page, client, login, log, note, window)
    if isinstance(decision, Skip) and decision.reason is SkipReason.UNEXPECTED_SCREEN:
        raise UnexpectedScreen("project not as searched", note_id=note_id, step="8")
    if config_dir is not None and isinstance(decision, Proceed):
        return _book_note(
            guard,
            page,
            config,
            client,
            login,
            log,
            note,
            progress,
            decision,
            config_dir,
            profile,
        )
    # Found again and read before it goes back: the open window can be
    # minutes old, and a person may have taken the Note meanwhile.
    window = driver.find_note_again(guard, page, *login, note_id)
    still_ours = driver.read_assignee(window) == agent
    log.event("assignee_check", note_id=note_id, step="return", ok=still_ours)
    if not still_ours:  # a person has it now: left with them
        progress.held = {}
        return _untouched(client, note)
    driver.return_note(
        guard, window, agent, client.return_target(assignee), log, note_id
    )
    progress.held = {}
    if isinstance(decision, Proceed):
        reason, pln = DECIDE_ONLY, decision.pln
    else:
        reason, pln = decision.reason.value, None
    log.event("skip", note_id=note_id, step="decide", ok=True, reason=reason)
    return output.Note(
        note_id=note_id,
        outcome="skipped",
        reason=reason,
        po_number=po_number,
        pln=pln,
    )


def _peek_note(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    note: EligibleNote,
    progress: _Progress,
    config_dir: Path | None,
    profile: ClientProfile,
) -> output.Note:
    """SPEC's peek, steps 1-4: found again (All Pools, the exact ID) and
    opened, "Assignee:" read as the original assignee, then _decide's reads
    (link, attachments, download, body, project lookup) and the decision.
    Only read-only actions: an untouched Note, and every Note in
    decide-only (`config_dir` None), is never taken, so never returned. A
    Client Internal No. that differs stops the run, as B1's. In the run
    that books, a PROCEED goes on to the take (`_take_and_book`)."""
    note_id = progress.note_id = note.note_id
    progress.held = {}
    window = driver.find_note_again(guard, page, *login, note_id)
    original = progress.original = driver.read_assignee(window)
    decision = _decide(guard, page, client, login, log, note, window, original)
    if isinstance(decision, Skip) and decision.reason is SkipReason.UNEXPECTED_SCREEN:
        raise UnexpectedScreen("project not as searched", note_id=note_id, step="8")
    if config_dir is not None and isinstance(decision, Proceed):
        return _take_and_book(
            guard,
            page,
            config,
            client,
            login,
            log,
            note,
            progress,
            decision,
            config_dir,
            profile,
        )
    if isinstance(decision, Proceed):
        reason, pln = DECIDE_ONLY, decision.pln
    else:
        reason, pln = decision.reason.value, None
    log.event("skip", note_id=note_id, step="decide", ok=True, reason=reason)
    return output.Note(
        note_id=note_id,
        outcome="untouched",
        reason=reason,
        po_number=client.po_number(note),
        pln=pln,
    )


def _take_and_book(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    note: EligibleNote,
    progress: _Progress,
    proceed: Proceed,
    config_dir: Path,
    profile: ClientProfile,
) -> output.Note:
    """SPEC's take, once the peek decided PROCEED: the kill switch re-read
    (KillSwitch: nothing taken); found again, its "Assignee:" must still
    read the original assignee the peek read (`progress.original`), else a
    person has it: "untouched" NOTE_TAKEN, never taken; Agent 2 takes it
    (B1's take: Send Email unticked and read back, user = the agent, pool
    --Select Pool--, one Assign, read back); the window must still show
    Link to Project; then the booker. A stop from the take until the
    Submit click returns it to the original assignee (`_return_after_stop`)."""
    note_id = note.note_id
    agent = account(config, profile).agent
    check = controls.assignee_check(guard, page, login, agent, log)
    gate = controls.Controls(
        config.site, config_dir, check, client=client_name(profile)
    )
    gate.before_take(note_id)
    window = driver.find_note_again(guard, page, *login, note_id)
    same = driver.read_assignee(window) == progress.original
    log.event("assignee_check", note_id=note_id, step="2", ok=same)
    if not same:  # a person has it now: never taken
        return _untouched(client, note)
    progress.held[note_id] = progress.original
    driver.take_note(guard, window, agent, log, note_id)
    if not driver.is_unlinked(window, log, note_id):
        raise UnexpectedScreen(
            "Link to Project not shown after the take", note_id=note_id, step="2a"
        )
    return _book_note(
        guard,
        page,
        config,
        client,
        login,
        log,
        note,
        progress,
        proceed,
        config_dir,
        profile,
    )


def _book_note(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    note: EligibleNote,
    progress: _Progress,
    proceed: Proceed,
    config_dir: Path,
    profile: ClientProfile | None,
) -> output.Note:
    """W1-W5 (C1-C3 too for a Base Cut Inspection) for a Note the agent
    holds, then the trace's booked event and the NOTE line "booked", its
    task_id every task made. The held and booked events are the compaction's
    only: the hold re-check reads no other task. From the Submit click on,
    the booker's own error is kept (`progress.submitted`): the Note is never
    returned."""
    note_id = note.note_id
    held: list[str] = []

    def record(write: Callable[..., None], task_no: str) -> None:
        """The trace's held or booked event, for the next runs' hold
        re-check. One that can't be written never stops the booking."""
        try:
            write(
                note_id=note_id,
                pln=proceed.pln,
                task_id=task_no,
                internal_no=note.internal_no,
                site=config.site,
                client=client_name(profile),
            )
        except OSError:
            pass

    def on_held(task_no: str) -> None:
        held.append(task_no)
        record(log.held, task_no)

    try:
        task_nos = _book(
            guard,
            page,
            config,
            client,
            login,
            proceed,
            config_dir,
            note_id=note_id,
            log=log,
            profile=profile,
            on_held=on_held,
        )
    except BaseException as error:
        if _submitted(error):
            progress.submitted = error
        raise
    progress.held = {}  # booked: linked and Solved, never returned
    for task_no in held:
        record(log.booked, task_no)  # flushes W5's guard actions first
    if proceed.address_differs:
        output.address_differs(
            output.AddressDiffers(note_id=note_id, fields=list(proceed.address_differs))
        )
    return output.Note(
        note_id=note_id,
        outcome="booked",
        po_number=client.po_number(note),
        pln=proceed.pln,
        task_id=task_nos,
    )


def _book(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    proceed: Proceed,
    config_dir: Path,
    *,
    note_id: str,
    log: RunLog | None = None,
    profile: ClientProfile | None = None,
    on_held: Callable[[str], None] | None = None,
) -> str:
    """W1-W5 for this browser context: the assignee check holds its page.
    `note_id` is the Note the run holds: a decision for another Note is
    WriteNotStarted before W1. Returns the new task's number, or two joined
    by "/". A Base Cut Inspection whose owner C3 leaves another than the
    client file's pool gets one ALERT OWNER_MISMATCH at once; it stops
    nothing."""

    def owner_mismatch() -> None:
        output.alert(
            "OWNER_MISMATCH",
            output.Alert(note_id=note_id, step="C3", detail=BASE_CUT_OWNER_DETAIL),
        )

    agent = account(config, profile).agent
    check = controls.assignee_check(guard, page, login, agent, log)
    gate = controls.Controls(
        config.site, config_dir, check, client=client_name(profile)
    )
    task_no = booker.book(
        proceed,
        note_id=note_id,
        guard=guard,
        page=page,
        login=login,
        controls=gate,
        agent=agent,
        project_rule=client.project_rule(),
        document_type=client.document_type(),
        stop_after="W5",
        log=log,
        on_held=on_held,
        base_cut_owner_pool=(
            profile.base_cut_owner_pool if isinstance(profile, SummitProfile) else None
        ),
        on_owner_mismatch=owner_mismatch,
    )
    if task_no is None:  # stop_after W5 always returns it
        raise PartialWrite("no task number after W5", note_id=note_id, step="W5")
    return task_no


def _decide(
    guard: ActionGuard,
    page: Page,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    note: EligibleNote,
    window: Locator,
    assignee: str = "",
) -> Skip | Proceed:
    """Steps 2a-11 on what the Note window and MySys show: the driver reads,
    the client decides. The client calls the project lookup only once the
    Note and PDF checks pass (that read reloads, so the window is gone after
    it). `assignee`: "Assignee:" as the peek read it ("" for B1)."""
    note_id = note.note_id
    linked = not driver.is_unlinked(window, log, note_id)
    names: tuple[str, ...] = ()
    pdf = None
    if not linked:
        names = driver.attachment_names(window)
        pdf = driver.download_pdf(guard, page, window)
    snapshot = NoteSnapshot(
        note_id=note_id,
        # The Note Pool cell's title: B1's step 0 read its rule there and
        # keeps ""; Summit's decision reads its company and PO.
        title=note.title,
        body=driver.note_body(window, client.body_rule(pdf.file_name)) if pdf else "",
        attachment_names=names,
        project_linked=linked,
        assignee=assignee,
    )
    return client.decide(
        snapshot,
        note,
        pdf.data if pdf else None,
        lambda task_names=(COMPACTION_TEST,): driver.project_lookup(
            guard,
            page,
            *login,
            note.internal_no,
            client.project_rule(),
            task_names=task_names,
        ),
    )


def _return_after_stop(
    guard: ActionGuard,
    agent: str,
    client: Client,
    options: argparse.Namespace,
    login: tuple[str, str, str],
    log: RunLog,
    held: dict[str, str],
    profile: ClientProfile | None,
) -> list[str]:
    """One return per Note the agent may hold (`held`: each Note and its
    "Assignee:" as read before the take), through the normal path in one
    fresh browser context ("Finding a Note again"): B1's to its pool; a
    client file's client's to the original assignee (task 9.13; Agent 3's
    two Notes to `---`, task 10.9). A Note a person has taken meanwhile is
    left with them. The Notes still with the agent afterwards, in `held`'s
    order (all of them when the browser fails to open or close); never
    raises."""
    try:
        with driver.open_browser(
            headed=options.headed, slow_mo=options.slow_mo
        ) as page:
            kept = _return_held(guard, page, agent, client, login, log, held, profile)
    except Exception:  # noqa: BLE001 - never raises: any failure is "not returned"
        return list(held)
    return kept


def _return_held(
    guard: ActionGuard,
    page: Page,
    agent: str,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    held: dict[str, str],
    profile: ClientProfile | None,
) -> list[str]:
    """`_return_after_stop`'s returns in the fresh page `page`: the Notes
    still with the agent afterwards."""
    kept = list(held)
    for note_id, original in held.items():
        try:
            target = client.return_target(original)
            window = driver.find_note_again(guard, page, *login, note_id)
            if driver.read_assignee(window) != agent:
                pass  # a person has it now: left with them
            elif profile is None:  # B1: its pool, as before two clients
                driver.return_note(guard, window, agent, target, log, note_id)
            else:
                driver.return_to_assignee(guard, window, agent, target, log, note_id)
        except Exception:  # noqa: BLE001 - this Note is "not returned"
            continue
        kept.remove(note_id)
    return kept


def _form_skipped(
    client: Client, note: EligibleNote, differs: TaskFormDiffers, log: RunLog
) -> output.Note:
    """The ALERT and the NOTE line of a Note skipped because its task form
    differed before Submit, once it is back with its original assignee."""
    try:
        log.event(
            "error",
            note_id=note.note_id,
            step=differs.step,
            ok=False,
            type=type(differs).__name__,
            reason=differs.reason,
        )
    except OSError:
        pass  # the ALERT still goes out
    output.alert(
        differs.alert_kind,
        output.Alert(note_id=note.note_id, step=differs.step, detail=str(differs)),
    )
    return output.Note(
        note_id=note.note_id,
        outcome="skipped",
        reason=FORM_NOT_AS_EXPECTED,
        po_number=client.po_number(note),
    )


def _check_jobs(jobs: Sequence[Job], path: WritePath) -> None:
    """Before any Note is opened (task 10.9): no Note in two jobs (10.5's
    pairing gives none), a job of two Notes only on the Variation path and
    a job of one only on the task path."""
    note_ids = [
        note.note_id
        for job in jobs
        for note in (job.note, job.request_note)
        if note is not None
    ]
    if len(set(note_ids)) != len(note_ids):
        raise ConfigError("a Note in two jobs")
    for job in jobs:
        if job.request_note is not None and path != VARIATION:
            raise ConfigError("two-Note job not built")
        if job.request_note is None and path == VARIATION:
            raise ConfigError("a job of one Note on the Variation path")


def _peek_job(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: TwoNoteClient,
    login: tuple[str, str, str],
    log: RunLog,
    job: Job,
    request: EligibleNote,
    progress: _Progress,
    config_dir: Path | None,
    profile: ClientProfile | None,
) -> output.Note:
    """SPEC.md -> Agent 3, The peek, for a job of two Notes, read-only:
    Note B (`request`) found again and opened, its "Assignee:" (`---`),
    Link to Project and email body (an unreadable body is read as empty:
    NO_REQUEST_BODY); then Note A (the job's Note) the same, its
    attachments and its one PDF downloaded (its email text is not used);
    then the project, its Tasks read settled on the client's target tasks;
    then the decision. Note B no longer listed, or either Note not `---`:
    the job is untouched, NOTE_TAKEN (Joey, 2 Dec 2026). Nothing is taken
    in decide-only (`config_dir` None); in the run that books a PROCEED
    goes on to the take (`_take_job`)."""
    note = job.note
    progress.note_id = note.note_id
    progress.held = {}
    window = driver.find_listed_note(guard, page, *login, request.note_id)
    free = (
        window is not None and driver.read_assignee(window).strip() == driver.UNASSIGNED
    )
    log.event("assignee_check", note_id=request.note_id, step="2", ok=free)
    if window is None or not free:  # gone, or a person has it
        return _untouched(client, note)
    request_linked = not driver.is_unlinked(window, log, request.note_id)
    body = ""
    if not request_linked:
        try:
            body = driver.note_body(window, client.body_rule(""))
        except UnexpectedScreen:
            body = ""  # unreadable: the decision skips it (Joey, 2 Dec 2026)
    progress.request_body = body
    progress.request_names = (
        driver.attachment_names(window) if job.older_requests else ()
    )
    window = driver.find_note_again(guard, page, *login, note.note_id)
    original = progress.original = driver.read_assignee(window)
    free = original.strip() == driver.UNASSIGNED
    log.event("assignee_check", note_id=note.note_id, step="2", ok=free)
    if not free:  # a person has it
        return _untouched(client, note)
    linked = not driver.is_unlinked(window, log, note.note_id)
    names: tuple[str, ...] = ()
    pdf = None
    if not (linked or request_linked):
        names = driver.attachment_names(window)
        pdf = driver.download_pdf(guard, page, window)
    progress.pdf = pdf.data if pdf else b""
    decision = client.decide_job(
        NoteSnapshot(
            note_id=note.note_id,
            title=note.title,
            body="",
            attachment_names=names,
            project_linked=linked,
            assignee=original,
        ),
        NoteSnapshot(
            note_id=request.note_id,
            title=request.title,
            body=body,
            attachment_names=(),
            project_linked=request_linked,
            assignee=driver.UNASSIGNED,
        ),
        job,
        pdf.data if pdf else None,
        lambda: driver.project_lookup(
            guard,
            page,
            *login,
            note.internal_no,
            client.project_rule(),
            variation_targets=client.target_tasks(),
        ),
    )
    if isinstance(decision, Skip) and decision.reason is SkipReason.UNEXPECTED_SCREEN:
        raise UnexpectedScreen(
            "project not as searched", note_id=note.note_id, step="8"
        )
    if isinstance(decision, Skip):
        reason, pln = decision.reason.value, None
    elif config_dir is not None:
        return _take_job(
            guard,
            page,
            config,
            client,
            login,
            log,
            job,
            request,
            progress,
            decision,
            config_dir,
            profile,
        )
    else:
        reason, pln = DECIDE_ONLY, decision.pln
    log.event("skip", note_id=note.note_id, step="decide", ok=True, reason=reason)
    return output.Note(
        note_id=note.note_id,
        outcome="untouched",
        reason=reason,
        po_number=client.po_number(note),
        pln=pln,
    )


def _take_job(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    job: Job,
    request: EligibleNote,
    progress: _Progress,
    proceed: JobProceed,
    config_dir: Path,
    profile: ClientProfile | None,
) -> output.Note:
    """SPEC.md -> Agent 3, The take: the kill switch re-read (KillSwitch:
    nothing taken); the job's older copies remembered in the trace, so no
    later run books them (not possible: the job is "untouched"
    JOB_SENT_TWICE); Note B, then Note A: found again, "Assignee:" still
    `---` as peeked, Agent 3 takes it (Summit's take: Send Email unticked
    and read back, one Assign, read back), Link to Project still shown.
    Either Note gone or changed: a Note already taken goes back and the
    job is "untouched" NOTE_TAKEN. Then the Variation writes (`_book_job`):
    a stop before the first Submit returns both Notes
    (`_return_after_stop`); from it on both stay with the agent."""
    note = job.note
    if (proceed.note_id, proceed.request_note_id) != (note.note_id, request.note_id):
        raise WriteNotStarted("decision not for this job", note_id=note.note_id)
    agent = account(config, profile).agent
    check = controls.assignee_check(guard, page, login, agent, log)
    gate = controls.Controls(
        config.site, config_dir, check, client=client_name(profile)
    )
    gate.before_take(note.note_id)
    if job.older_copies:
        if log.trace is None or not log.trace.supersede(job.older_copies):
            return _untouched(client, note, JOB_SENT_TWICE)
        output.info(
            "older copies ignored from now on: {count}", count=len(job.older_copies)
        )
    for each in (request, note):
        window = driver.find_listed_note(guard, page, *login, each.note_id)
        same = (
            window is not None
            and driver.read_assignee(window).strip() == driver.UNASSIGNED
        )
        log.event("assignee_check", note_id=each.note_id, step="2", ok=same)
        if window is None or not same:  # gone, or a person has it: not taken
            _give_back(guard, page, agent, client, login, log, progress)
            return _untouched(client, note)
        progress.held[each.note_id] = driver.UNASSIGNED
        driver.take_note(guard, window, agent, log, each.note_id)
        if not driver.is_unlinked(window, log, each.note_id):
            raise UnexpectedScreen(
                "Link to Project not shown after the take",
                note_id=each.note_id,
                step="2a",
            )
    return _book_job(
        guard, page, client, login, log, note, progress, proceed, gate, agent
    )


def _book_job(
    guard: ActionGuard,
    page: Page,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    note: EligibleNote,
    progress: _Progress,
    proceed: JobProceed,
    gate: controls.Controls,
    agent: str,
) -> output.Note:
    """V1-V5 (`mysys/variation.py`) for a job whose Notes the agent holds,
    then the NOTE line "booked" with the new Variations' numbers joined by
    "/". From the first Submit on, the booker's own error is kept
    (`progress.submitted`): neither Note is returned. No trace booked
    event: the hold re-check reads only Compaction Test bookings. Each
    Variation whose owner V3 did not read as expected gets one ALERT
    OWNER_MISMATCH, step V3, whether the job then finishes or stops; it
    stops nothing (Joey, 14 Dec 2026: the admin sets the owner, a person
    fixes a wrong one by hand)."""
    if not isinstance(client, TwoNoteClient):
        raise ConfigError("a Variation job needs a two-Note client")
    state = variation.VariationState()
    try:
        numbers = variation.book(
            proceed,
            guard=guard,
            page=page,
            login=login,
            controls=gate,
            agent=agent,
            request_assignee=client.request_assignee(),
            project_rule=client.project_rule(),
            state=state,
            log=log,
        )
    except BaseException as error:
        if state.submitted:
            progress.submitted = error
        raise
    finally:
        for task in state.owner_mismatches:
            output.alert(
                "OWNER_MISMATCH",
                output.Alert(
                    note_id=note.note_id,
                    step="V3",
                    detail=OWNER_MISMATCH_DETAIL.get(task, OWNER_MISMATCH_ANY),
                ),
            )
    progress.held = {}  # booked: Note A Solved, Note B with its user (case c: Solved)
    return output.Note(
        note_id=note.note_id,
        outcome="booked",
        po_number=client.po_number(note),
        pln=proceed.pln,
        task_id="/".join(numbers),
    )


def _free_copy(
    guard: ActionGuard,
    page: Page,
    login: tuple[str, str, str],
    log: RunLog,
    note_id: str,
) -> Locator | None:
    """An older copy's window, freshly found; None unless it is still listed,
    `---` and unlinked: else a person has it."""
    window = driver.find_listed_note(guard, page, *login, note_id)
    free = (
        window is not None and driver.read_assignee(window).strip() == driver.UNASSIGNED
    )
    log.event("assignee_check", note_id=note_id, step="V6", ok=free)
    if window is None or not free or not driver.is_unlinked(window, log, note_id):
        return None
    return window


def _same_content(
    guard: ActionGuard,
    page: Page,
    client: TwoNoteClient,
    window: Locator,
    downloads: Path,
    progress: _Progress,
    *,
    request: bool,
) -> bool:
    """Read only: the older request's text (spaces aside) and attachment names
    are the booked request's, or the older PO Note's one PDF says what the
    booked PDF says. Anything that can't be read is not the same."""
    try:
        if request:
            body = driver.note_body(window, client.body_rule(""))
            names = driver.attachment_names(window)
            return (
                body.split() == progress.request_body.split()
                and sorted(names) == sorted(progress.request_names)
                and all(names)
            )
        with driver.note_downloads(page, downloads):
            pdf = driver.download_pdf(guard, page, window)
        return pdf is not None and client.same_pdf(progress.pdf, pdf.data)
    except UnexpectedScreen:
        return False


def _solve_older_copies(
    guard: ActionGuard,
    page: Page,
    config: Config,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    job: Job,
    pln: str,
    progress: _Progress,
    started: datetime,
    downloads: Path,
    config_dir: Path,
    profile: ClientProfile | None,
) -> None:
    """V6, after a booked job's NOTE line: its older copies are taken, Linked
    to the job's `pln` and Solved, as V4 does Note A (Joey, 15 Dec 2026: "the
    duplicated note can be linked to project and solved").

    All are read first, and none is taken unless every one is free and has the
    booked Note's content: Solving hides a Note, and one that is different may
    need the others. A different one gets an "untouched" line, OTHER_REQUEST
    or OTHER_PDF, for a person. No copy is started after max_run_minutes: the
    wrapper's kill would leave it half done. What is left stays ignored and
    listed in every run.

    A stop before a copy's Link gives it back; from then on it stays with the
    agent (PARTIAL_WRITE, V6). The job is booked and printed either way, and
    no run books a copy: they are remembered in the trace (`_take_job`)."""
    if not isinstance(client, TwoNoteClient):
        raise ConfigError("older copies need a two-Note client")
    older_pos = [n for n in job.older_copies if n not in job.older_requests]
    copies = (*job.older_requests, *older_pos)
    duplicates = not controls.out_of_time(config, started)
    for note_id in copies if duplicates else ():
        progress.note_id = note_id
        request = note_id in job.older_requests
        window = _free_copy(guard, page, login, log, note_id)
        if window is None:
            duplicates = False
        elif not _same_content(
            guard, page, client, window, downloads, progress, request=request
        ):
            duplicates = False
            output.note(
                output.Note(
                    note_id=note_id,
                    outcome="untouched",
                    reason=OTHER_REQUEST if request else OTHER_PDF,
                )
            )
    if not duplicates:
        return
    agent = account(config, profile).agent
    check = controls.assignee_check(guard, page, login, agent, log)
    gate = controls.Controls(
        config.site, config_dir, check, client=client_name(profile)
    )
    for note_id in copies:
        if controls.out_of_time(config, started):
            return
        progress.note_id = note_id
        gate.before_take(note_id)
        window = _free_copy(guard, page, login, log, note_id)
        if window is None:  # a person took it since: the rest is theirs too
            return
        progress.held[note_id] = driver.UNASSIGNED
        driver.take_note(guard, window, agent, log, note_id)
        if not driver.is_unlinked(window, log, note_id):
            raise UnexpectedScreen(
                "Link to Project not shown after the take", note_id=note_id, step="V6"
            )
        try:
            variation.solve_note(
                note_id, pln, guard, page, login, gate, agent, log, "V6"
            )
        except SUBMITTED_TYPES as error:
            if error.step == "V6":  # from its Link on; a refusal before has none
                progress.submitted = error
            raise
        progress.held = {}
        output.copy_solved(output.Pool(note_ids=[note_id]))


def _give_back(
    guard: ActionGuard,
    page: Page,
    agent: str,
    client: Client,
    login: tuple[str, str, str],
    log: RunLog,
    progress: _Progress,
) -> None:
    """Each Note of the job the agent took goes back to its original
    assignee, found again first: one a person has taken meanwhile is left
    with them. A return that fails raises: the stop path then tries once
    more in a fresh browser context."""
    for note_id, original in list(progress.held.items()):
        window = driver.find_note_again(guard, page, *login, note_id)
        if driver.read_assignee(window) == agent:
            driver.return_to_assignee(
                guard, window, agent, client.return_target(original), log, note_id
            )
        del progress.held[note_id]
